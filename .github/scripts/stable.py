"""Maintain the Loupedeck fork from immutable upstream releases, never from master.

Run from a trusted loupedeck checkout. Construct the update in Git's index
without executing or checking out the candidate in the privileged job.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile

FORK = "johnnyboyc/greycard-loupedeck"
UPSTREAM = "jessolmstead/greycard"
BASE = "loupedeck"
BOT = "github-actions[bot]"
EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"
PIN = "packaging/loupedeck/release.json"
PROTECTED = [".github", "packaging/loupedeck", "CODE_SIGNING.md", "PRIVACY.md"]
REQUIRED = {"cargo audit", "cargo deny", "sign-off", "translation catalogs",
            "fuzz targets build", "third-party notices",
            *(f"fmt, clippy, test ({os_name})" for os_name in
              ("windows-2025", "ubuntu-24.04", "macos-15"))}


def require(test, reason):
    if not test:
        raise RuntimeError(reason)


def output(**values):
    for key, value in values.items():
        require(re.fullmatch(r"[a-zA-Z0-9.\-/]+", str(value)), "Invalid workflow output")
        print(f"{key}={value}")
        if os.getenv("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
                print(f"{key}={value}", file=out)


def summary(message):
    print(message)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            print(message, file=out)


def api(path, data=None, method=None, project=FORK, missing=False):
    require(project in (FORK, UPSTREAM) and (not path or path.startswith("/")), "Unexpected repository")
    require(project == FORK or (data is None and not method), "Upstream is read-only")
    headers = {"User-Agent": "greycard-loupedeck", "Accept": "application/vnd.github+json"}
    if os.getenv("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    url = f"https://api.github.com/repos/{project}{path}"
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    try:
        with urlopen(Request(url, data=body, headers=headers, method=method), timeout=60) as response:
            return json.loads(response.read() or b"{}")
    except HTTPError as error:
        if missing and error.code == 404:
            return None
        raise RuntimeError(f"GitHub {error.code} for {path}: {error.read(500)!r}") from error


def git(*args, data=None, extra=None):
    return subprocess.check_output(["git", *args], input=data, env=dict(os.environ, **(extra or {}))).decode().strip()


def version(s):
    require(re.fullmatch(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", s), "Unrecognised release version")
    return tuple(map(int, s.split(".")))


def stable(release):
    require(not release["draft"] and not release["prerelease"], "Expected a stable release")
    tag = release["tag_name"]
    require(tag.startswith("v"), "Unexpected upstream tag")
    version(tag[1:])
    return tag[1:]


def shipped(release):
    match = re.fullmatch(r"loupedeck-(\d+\.\d+\.\d+)(?:-r\d+)?", release["tag_name"])
    require(match and not release["draft"] and not release["prerelease"], "Unexpected fork release")
    return match[1]


def choose(current, latest, published):
    if version(current) > version(published):
        return "resume", current
    require(version(current) == version(published), "Installer is ahead of the source")
    if version(latest) > version(current):
        return "update", latest
    require(version(latest) == version(current), "Check a possible upstream rollback")
    return "current", current


def asset(release, name):
    matches = [a for a in release["assets"] if a["name"] == name]
    require(len(matches) == 1 and matches[0]["state"] == "uploaded", f"Missing asset {name}")
    digest = matches[0].get("digest") or ""
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", digest), f"Missing digest for {name}")
    return digest[7:]


def download(project, tag, name, expected, dest):
    url = f"https://github.com/{project}/releases/download/{tag}/{name}"
    with urlopen(url, timeout=180) as response, dest.open("wb") as out:
        while chunk := response.read(1024 * 1024):
            out.write(chunk)
    require(hashing(dest) == expected, f"Download mismatch for {name}")


def hashing(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def source_commit(v):
    version(v)
    url = f"https://github.com/{UPSTREAM}.git"
    git("fetch", "--no-tags", url, f"refs/tags/v{v}")
    commit = git("rev-parse", "FETCH_HEAD^{commit}")
    require(commit == api(f"/commits/v{v}", project=UPSTREAM)["sha"], "Upstream tag moved")
    require(re.search(r'^version = "' + re.escape(v) + '"$', git("show", f"{commit}:Cargo.toml"), re.M),
            "Tag and Cargo version disagree")
    return commit


def plan():
    pin = json.loads(Path(PIN).read_text())
    latest = stable(api("/releases/latest", project=UPSTREAM))
    release = api("/releases/latest")
    published = shipped(release)
    setup = "greycard-Loupedeck-Plus-" + release["tag_name"].removeprefix("loupedeck-") + "-x64-Setup.exe"
    asset(release, setup)
    asset(release, "SHA256SUMS")
    mode, v = choose(pin["version"], latest, published)
    root = f"https://github.com/{UPSTREAM}"
    summary(f"## [Stable v{latest}]({root}/releases/tag/v{latest}) · [Latest fork release]({release['html_url']})")
    summary(f"Fork source {pin['version']}, published {release['tag_name']}. Status **{mode}**.")
    if mode == "current":
        require(source_commit(v) == pin["upstream_commit"], "Stable tag no longer matches the pin")
    branch = api("", project=UPSTREAM)["default_branch"]
    tip = api("/commits/" + branch, project=UPSTREAM)["sha"]
    summary(f"[Development since the pinned tag]({root}/compare/v{pin['version']}...{tip}) · "
            f"[{branch} at {tip[:9]}]({root}/commit/{tip}). Only stable releases qualify.")
    if os.getenv("GITHUB_EVENT_NAME") in ("schedule", "workflow_dispatch"):
        runs = api("/actions/workflows/loupedeck-stable.yml/runs?event=schedule&status=success&per_page=1")["workflow_runs"]
        if runs:
            query = urlencode({"sha": tip, "since": runs[0]["created_at"], "per_page": 10})
            for commit in api("/commits?" + query, project=UPSTREAM):
                title = re.sub(r"[^\w .,()+/-]", "", commit["commit"]["message"].splitlines()[0])[:115]
                summary(f"- [{commit['sha'][:9]}]({root}/commit/{commit['sha']}) {title}")
    output(mode=mode, version=v)


def updated_pin(old, release, previous, commit):
    v = stable(release)
    prior = shipped(previous)
    require(prior == old["version"] and version(v) > version(prior), "Unexpected version transition")
    prefix = f"greycard-{v}-x86_64-windows"
    setup = asset(release, prefix + "-setup.exe")
    archive = asset(release, prefix + ".zip")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "official.zip"
        download(UPSTREAM, "v" + v, prefix + ".zip", archive, path)
        with ZipFile(path) as z:
            require(z.namelist().count("bin/greycard-ui.exe") == 1, "Unexpected editor layout")
            with z.open("bin/greycard-ui.exe") as f:
                gui = hashlib.file_digest(f, "sha256").hexdigest()
    prev_tag = previous["tag_name"]
    prev_name = "greycard-Loupedeck-Plus-" + prev_tag.removeprefix("loupedeck-") + "-x64-Setup.exe"
    known = old["compatible_gui_sha256"]
    if prev_tag == "loupedeck-0.14.1-r3":
        editor = "6e4116c3109f0c84bdddaecf1aa8bfb57a55a215759360803b5aea82ba06bd98"
        require(asset(previous, prev_name) == "fa2a603a3fad9ee831366142cf7516d21abca79f21c0379c4981db7544cf1639",
                "Previous setup changed")
    else:
        matches = re.findall(r"^Editor SHA-256 `([a-f0-9]{64})`\s*$", previous["body"], re.M)
        require(len(matches) == 1, "Verify the previous editor hash")
        editor = matches[0]
    if editor not in known[prior]:
        known[prior].append(editor)
    require(v not in known, "Version already present")
    known[v] = [gui]
    return {**old, "version": v, "upstream_commit": commit, "setup_sha256": setup,
            "zip_sha256": archive, "compatible_gui_sha256": known,
            "previous": {"tag": prev_tag, "setup_sha256": asset(previous, prev_name), "editor_sha256": editor}}


def proposal(base, old, pin):
    # Use the previous release explicitly. Patch releases and the development
    # branch may have diverged before the previous release was cut.
    merge = subprocess.run(["git", "merge-tree", "--write-tree", "--name-only", "--no-messages",
                            "--merge-base=" + old, base, pin["upstream_commit"]],
                           capture_output=True, env=dict(os.environ), check=False)
    require(merge.returncode in (0, 1), f"Cannot merge release: {merge.stderr!r}")
    tree, *files = merge.stdout.decode().splitlines()
    conflicts = [p for p in files if p and not any(p == d or p.startswith(d + "/") for d in PROTECTED)]
    with tempfile.TemporaryDirectory() as tmp:
        index = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git("read-tree", tree, extra=index)
        # Keep workflows and the release tooling under the fork owner's control.
        git("restore", "--staged", "--source=" + base, "--", *PROTECTED, extra=index)
        blob = git("hash-object", "-w", "--stdin", data=(json.dumps(pin, indent=2) + "\n").encode())
        git("update-index", "--add", "--cacheinfo", "100644", blob, PIN, extra=index)
        ready = git("write-tree", extra=index)
    changes = git("diff", "--name-only", base, ready, "--", *PROTECTED)
    require(changes == PIN, "Release infrastructure changed unexpectedly")
    return ready, conflicts


def pull(v):
    query = urlencode({"state": "all", "head": f"johnnyboyc:sync/greycard-{v}", "base": BASE})
    prs = api("/pulls?" + query)
    require(len(prs) <= 1, "Multiple release PRs need review")
    if not prs:
        return None
    p = api(f"/pulls/{prs[0]['number']}")
    require(p["user"]["login"] == BOT and p["head"]["repo"]["full_name"] == FORK
            and p["head"]["ref"] == f"sync/greycard-{v}" and p["base"]["ref"] == BASE,
            "Unexpected pull request owner or branch")
    return p


def prepare(v):
    base = os.environ["GITHUB_SHA"]
    require(git("rev-parse", "HEAD") == base == api("/branches/" + BASE)["commit"]["sha"], "Base moved")
    release = api("/releases/latest", project=UPSTREAM)
    require(stable(release) == v, "Stable version changed")
    old = json.loads(Path(PIN).read_text())
    commit = source_commit(v)
    pin = updated_pin(old, release, api("/releases/latest"), commit)
    tree, conflicts = proposal(base, old["upstream_commit"], pin)
    branch = "sync/greycard-" + v
    ref = api("/git/ref/heads/" + branch, missing=True)
    pr = pull(v)
    if ref:
        head = ref["object"]["sha"]
        existing = api("/git/commits/" + head)
        require(existing["tree"]["sha"] == tree and
                [p["sha"] for p in existing["parents"]] == [base, commit], "Existing branch differs, review it")
    else:
        require(not pr, "Release PR already exists with no branch")
        author = {f"GIT_{role}_{field}": value for role in ("AUTHOR", "COMMITTER")
                  for field, value in (("NAME", BOT), ("EMAIL", EMAIL))}
        message = f"Import official greycard v{v} for Loupedeck+\n\nSigned-off-by: {BOT} <{EMAIL}\n"
        head = git("commit-tree", tree, "-p", base, "-p", commit, data=message.encode(), extra=author)
        auth = base64.b64encode(("x-access-token:" + os.environ["GH_TOKEN"]).encode()).decode()
        git("push", f"https://github.com/{FORK}.git", f"{head}:refs/heads/{branch}",
            extra={"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
                   "GIT_CONFIG_VALUE_0": "AUTHORIZATION: basic " + auth})
    if pr is None:
        body = (f"## What it does\n\nIntegrates [greycard v{v}](https://github.com/{UPSTREAM}/releases/tag/v{v}) "
                f"at {commit} with the Loupedeck+ fork.\n\n## How it was tested\n\n"
                "The stable release workflow requires CI, sign-off and a Windows setup rehearsal before merging.")
        if conflicts:
            body += "\n\nManual conflict resolution required. This draft cannot be merged automatically.\n\n"
            body += "\n".join(f"- `{re.sub(r'[^a-zA-Z0-9_./-]', '', name)}`" for name in conflicts)
        pr = api("/pulls", {"head": branch, "base": BASE, "title": f"Update Loupedeck+ to greycard {v}",
                            "body": body, "draft": bool(conflicts)})
    summary(f"[Update PR #{pr['number']}]({pr['html_url']})")
    require(not conflicts and not pr["draft"] and pr["state"] == "open" and pr["head"]["sha"] == head,
            "Release requires manual review. No merge or publication.")
    # Token-created pushes do not launch push CI. Dispatch both real checks
    # against the exact branch, independently of PR event delivery.
    for workflow in ("ci.yml", "sign-off.yml"):
        api(f"/actions/workflows/{workflow}/dispatches", {"ref": branch})
    output(head=head, tree=tree, number=pr["number"])



def checks_passed(head):
    # Check every required job in the latest explicit run of each workflow.
    # The merge API independently enforces the live branch protection rule.
    names = set()
    for workflow in ("ci.yml", "sign-off.yml"):
        path = f"/actions/workflows/{workflow}/runs?event=workflow_dispatch&head_sha={head}&per_page=1"
        runs = api(path)["workflow_runs"]
        if not runs or runs[0]["status"] != "completed":
            return False
        run = runs[0]
        require(run["head_sha"] == head and run["conclusion"] == "success",
                f"Check the workflow run {run['html_url']}")
        jobs = api(f"/actions/runs/{run['id']}/jobs?per_page=100")["jobs"]
        names.update(j["name"] for j in jobs if j["conclusion"] == "success")
    require(REQUIRED <= names, f"Missing jobs {REQUIRED - names}")
    checks = api(f"/commits/{head}/check-runs?per_page=100")
    require(checks["total_count"] == len(checks["check_runs"]), "Inspect additional checks")
    for check in checks["check_runs"]:
        if check["status"] != "completed":
            return False
        require(check["conclusion"] == "success", f"Review {check['html_url']}")
    return True


def wait():
    for _ in range(175):
        if checks_passed(os.environ["CANDIDATE"]):
            return
        time.sleep(60)
    raise RuntimeError("Checks have not finished. Review the PR before retrying.")


def verified_merge(v, resume):
    pr = pull(v)
    require(pr and not pr["draft"], "Missing release PR")
    base = os.environ["GITHUB_SHA"]
    head = pr["head"]["sha"]
    require(api("/branches/" + BASE)["commit"]["sha"] == base, "Default branch moved")
    require(checks_passed(head), "Check results changed")
    if resume:
        require(pr["merged"] and pr["merge_commit_sha"] == base, "Cannot resume an unrelated commit")
        merged = base
    else:
        require(pr["state"] == "open" and str(pr["number"]) == os.environ["PR_NUMBER"]
                and head == os.environ["CANDIDATE"] and pr["base"]["sha"] == base,
                "The PR changed since the trial")
        require(pr["mergeable"] and pr["mergeable_state"] == "clean", "GitHub has not cleared this PR")
        preview = api("/git/commits/" + pr["merge_commit_sha"])
        require(preview["tree"]["sha"] == os.environ["TRIAL_TREE"], "Merge differs from trial")
        require(stable(api("/releases/latest", project=UPSTREAM)) == v, "Stable version changed")
        result = api(f"/pulls/{pr['number']}/merge", {"sha": head, "merge_method": "merge"}, "PUT")
        require(result["merged"], "GitHub declined the merge")
        merged = result["sha"]
    final = api("/git/commits/" + merged)
    tested = api("/git/commits/" + head)
    require(final["tree"]["sha"] == tested["tree"]["sha"] and [p["sha"] for p in final["parents"]] ==
            [tested["parents"][0]["sha"], head], "Review merge parents or tree")
    summary(f"[PR #{pr['number']}]({pr['html_url']}) merged as {merged}.")
    output(merged=merged, number=pr["number"])


def publish(v):
    commit = os.environ["MERGED"]
    policy = os.environ["POLICY"]
    require(policy in ("unsigned", "release-signing"), "Never publish a test signature")
    require(git("rev-parse", "HEAD") == commit == api("/branches/" + BASE)["commit"]["sha"], "Review release source")
    pin = json.loads(Path(PIN).read_text())
    require(v == pin["version"] and source_commit(v) == pin["upstream_commit"], "Check source pin")
    require(api("/releases/latest")["tag_name"] == pin["previous"]["tag"], "Another release was published")
    tag = "loupedeck-" + v
    name = f"greycard-Loupedeck-Plus-{v}-x64-Setup.exe"
    directory = Path("verified")
    setup, sums = directory / name, directory / "SHA256SUMS"
    digest = hashing(setup)
    editor = os.environ["EDITOR"]
    require(re.fullmatch("[0-9a-f]{64}", editor) and digest == os.environ["SETUP_HASH"],
            "Build output mismatch")
    line = f"{digest}  {name}"
    require(line in sums.read_text().splitlines(), "Bad installer checksum")
    sums.write_text(line + "\n", encoding="ascii", newline="\n")
    site = "https://github.com/" + FORK
    direct = f"{site}/releases/download/{tag}/{name}"
    note = ("The setup and modified editor are unsigned. Windows may show an unknown publisher."
            if policy == "unsigned" else "The setup and modified editor carry verified production signatures.")
    title = f"greycard {v} with Loupedeck+ for Windows x64"
    body = (f"[Download the Windows x64 setup]({direct})\n\n"
            f"Based on [greycard v{v}](https://github.com/{UPSTREAM}/releases/tag/v{v}). "
            f"[Integration pull request]({site}/pull/{os.environ['PR_NUMBER']})\n\n"
            "Close greycard and run the setup. Existing profiles are preserved. "
            "The Windows installer and shortcuts were tested automatically. Physical dials have not been retested.\n\n"
            f"{note}\n\nSetup SHA-256 `{digest}`\n\nEditor SHA-256 `{editor}`\n")
    ref = api("/git/ref/tags/" + tag, missing=True)
    require(not ref or ref["object"]["sha"] == commit, "Existing tag points elsewhere")
    existing = [r for r in api("/releases?per_page=100") if r["tag_name"] == tag]
    if existing:
        require(len(existing) == 1, "Duplicate release")
        release = existing[0]
        require(release["draft"] and release["target_commitish"] == commit and
                release["body"].replace("\r\n", "\n").strip() == body.strip(),
                "Existing release differs. Review it before proceeding.")
    else:
        require(not ref, "Review the existing tag")
        release = api("/releases", {"tag_name": tag, "target_commitish": commit,
                                    "name": title, "body": body, "draft": True})
    rid = release["id"]
    path = f"/releases/{rid}"
    for file in (setup, sums):
        if not any(x["name"] == file.name for x in release["assets"]):
            subprocess.run(["gh", "release", "upload", tag, str(file), "--repo", FORK], check=True)
    draft = api(path)
    require(draft["draft"] and not draft["prerelease"] and draft["target_commitish"] == commit
            and len(draft["assets"]) == 2, "Check staged files")
    with tempfile.TemporaryDirectory() as tmp:
        for file in (setup, sums):
            expected = hashing(file)
            require(asset(draft, file.name) == expected, "Upload mismatch")
            entry = next(x for x in draft["assets"] if x["name"] == file.name)
            copy = Path(tmp) / file.name
            with copy.open("wb") as f:
                subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                                f"/repos/{FORK}/releases/assets/{entry['id']}"], stdout=f, check=True)
            require(hashing(copy) == expected, "Draft download mismatch")
        require(api("/branches/" + BASE)["commit"]["sha"] == commit, "Branch changed before release")
        result = api(path, {"draft": False, "prerelease": False, "make_latest": "true"}, "PATCH")
    verify_public(result, commit, name)
    summary(f"[Release]({result['html_url']}) · [Windows setup]({direct}) · {note}")


def verify_public(release, commit, name):
    tag = release["tag_name"]
    require(api("/git/ref/tags/" + tag)["object"]["sha"] == commit and
            api("/releases/latest")["id"] == release["id"], "Review published tag")
    with tempfile.TemporaryDirectory() as tmp:
        for file in (name, "SHA256SUMS"):
            download(FORK, tag, file, asset(release, file), Path(tmp) / file)
        expected = f"{asset(release, name)}  {name}"
        require((Path(tmp) / "SHA256SUMS").read_text().strip() == expected, "Bad public checksum")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["plan", "prepare", "wait", "merge", "publish"])
    step = parser.parse_args().step
    if step == "plan":
        plan()
    else:
        require(os.environ["GITHUB_REPOSITORY"] == FORK and os.environ["GITHUB_REF"] == "refs/heads/" + BASE,
                "Run the controller from the fork default branch")
        v = os.environ["VERSION"]
        version(v)
        if step == "prepare":
            prepare(v)
        elif step == "wait":
            wait()
        elif step == "merge":
            verified_merge(v, os.environ["MODE"] == "resume")
        elif step == "publish":
            publish(v)

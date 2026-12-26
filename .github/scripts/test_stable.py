"""Offline regression tests. No network, credentials or changes to the checkout."""

import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import stable as s


def release(tag):
    return {"tag_name": tag, "draft": False, "prerelease": False, "assets": []}


def asset(name, sha="a" * 64):
    return {"name": name, "state": "uploaded", "digest": "sha256:" + sha}


class Releases(unittest.TestCase):
    def test_numeric_stable_only(self):
        self.assertEqual(s.choose("0.9.9", "0.10.0", "0.9.9"), ("update", "0.10.0"))
        self.assertEqual(s.choose("0.14.1", "0.14.1", "0.14.1"), ("current", "0.14.1"))
        self.assertEqual(s.shipped(release("loupedeck-0.14.1-r3")), "0.14.1")
        for bad in [dict(release("v1.0.0"), draft=True), dict(release("v1.0.0"), prerelease=True),
                    release("master"), release("v1.0.0-rc.1")]:
            with self.assertRaises(RuntimeError):
                s.stable(bad)
        with self.assertRaises(RuntimeError):
            s.choose("0.14.1", "0.14.0", "0.14.1")

    def test_finish_interrupted_release_before_advancing(self):
        self.assertEqual(s.choose("1.2.0", "1.3.0", "1.1.0"), ("resume", "1.2.0"))

    def test_asset_pins_and_upgrade(self):
        prev = release("loupedeck-1.0.0")
        prev["body"] = "Editor SHA-256 `" + "b" * 64 + "`\n"
        prev["assets"] = [asset("greycard-Loupedeck-Plus-1.0.0-x64-Setup.exe")]
        new = release("v1.1.0")
        new["assets"] = [asset("greycard-1.1.0-x86_64-windows-setup.exe"),
                         asset("greycard-1.1.0-x86_64-windows.zip")]
        old = {"version": "1.0.0", "compatible_gui_sha256": {"1.0.0": ["f" * 64]}}
        def fixture(*args):
            with ZipFile(args[-1], "w") as z:
                z.writestr("bin/greycard-ui.exe", b"editor")
        with patch.object(s, "download", side_effect=fixture):
            result = s.updated_pin(old, new, prev, "e" * 40)
        self.assertEqual(result["version"], "1.1.0")
        self.assertEqual(result["compatible_gui_sha256"]["1.0.0"], ["f" * 64, "b" * 64])
        self.assertEqual(result["compatible_gui_sha256"]["1.1.0"], [hashlib.sha256(b"editor").hexdigest()])
        self.assertEqual(result["previous"]["tag"], prev["tag_name"])
        new["assets"].pop()
        with self.assertRaises(RuntimeError):
            s.updated_pin(old, new, prev, "e" * 40)

    def test_import_preserves_workflows_and_detects_conflicts(self):
        here = Path.cwd()
        with tempfile.TemporaryDirectory() as d:
            try:
                os.chdir(d)
                s.git("init", "-q", "-b", "loupedeck")
                s.git("config", "user.name", "Test")
                s.git("config", "user.email", "test@example.invalid")
                s.git("config", "commit.gpgsign", "false")
                def record(message):
                    s.git("add", "-A")
                    s.git("commit", "-qm", message)
                    return s.git("rev-parse", "HEAD")
                Path("editor").write_text("old\n")
                Path(".github/workflows").mkdir(parents=True)
                workflow = Path(".github/workflows/test.yml")
                workflow.write_text("upstream\n")
                initial = record("old stable")
                workflow.write_text("changed\n")
                Path("new").write_text("updated\n")
                clean = record("new stable")
                Path("editor").write_text("incompatible change\n")
                clash = record("conflict")
                s.git("switch", "-qc", "fork", initial)
                workflow.write_text("protected\n")
                Path("editor").write_text("with controller\n")
                Path(s.PIN).parent.mkdir(parents=True)
                for name in [s.PIN, "CODE_SIGNING.md", "PRIVACY.md"]:
                    Path(name).write_text("original\n")
                base = record("fork")
                pin = {"upstream_commit": clean}
                tree, conflicts = s.proposal(base, initial, pin)
                self.assertEqual(conflicts, [])
                self.assertEqual(s.git("show", tree + ":new"), "updated")
                self.assertEqual(s.git("show", tree + ":editor"), "with controller")
                self.assertEqual(s.git("show", tree + ":" + workflow.as_posix()), "protected")
                self.assertEqual(json.loads(s.git("show", tree + ":" + s.PIN)), pin)
                _, conflicts = s.proposal(base, initial, {"upstream_commit": clash})
                self.assertEqual(conflicts, ["editor"])
                self.assertEqual(s.git("status", "--porcelain"), "")
            finally:
                os.chdir(here)


class Gate(unittest.TestCase):
    def test_failed_pending_or_missing_checks_prevent_merge(self):
        run = {"id": 1, "head_sha": "abc", "status": "completed", "conclusion": "success", "html_url": "CI"}
        # Model the fork's actual jobs independently of the release policy.
        names = ["cargo audit", "cargo deny", "sign-off", "translation catalogs",
                 "fuzz targets build", "third-party notices",
                 "fmt, clippy, test (windows-2025)", "fmt, clippy, test (ubuntu-24.04)"]
        jobs = [{"name": name, "conclusion": "success"} for name in names]
        def get(path):
            if "/runs?" in path:
                return {"workflow_runs": [run]}
            if "/jobs?" in path:
                return {"jobs": jobs}
            return {"check_runs": [], "total_count": 0}
        with patch.object(s, "api", side_effect=get):
            self.assertTrue(s.checks_passed("abc"))
            run["status"] = "queued"
            self.assertFalse(s.checks_passed("abc"))
            run.update(status="completed", conclusion="failure")
            with self.assertRaises(RuntimeError):
                s.checks_passed("abc")
            run["conclusion"] = "success"
            complete = jobs
            for missing in names:
                with self.subTest(missing=missing), self.assertRaises(RuntimeError):
                    jobs = [job for job in complete if job["name"] != missing]
                    s.checks_passed("abc")

    def test_changed_head_never_reaches_merge_api(self):
        pr = {"draft": False, "number": 1, "state": "open", "head": {"sha": "changed"}}
        env = {"GITHUB_SHA": "base", "CANDIDATE": "reviewed", "PR_NUMBER": "1"}
        with (patch.dict(os.environ, env), patch.object(s, "pull", return_value=pr),
              patch.object(s, "api", return_value={"commit": {"sha": "base"}}) as api,
              patch.object(s, "checks_passed", return_value=True)):
            with self.assertRaisesRegex(RuntimeError, "PR changed"):
                s.verified_merge("1.0.0", False)
            api.assert_called_once_with("/branches/loupedeck")

    def test_merge_only_exact_tested_tree_and_resume_without_merging_twice(self):
        pr = {"head": {"sha": "candidate"}, "base": {"sha": "start"},
              "state": "open", "mergeable": True, "mergeable_state": "clean",
              "draft": False, "merge_commit_sha": "preview", "number": 2,
              "html_url": "https://example.invalid"}
        env = {"GITHUB_SHA": "start", "PR_NUMBER": "2", "CANDIDATE": "candidate",
               "TRIAL_TREE": "reviewed"}
        preview = {"tree": {"sha": "different"}}
        merges = []
        def api(path, data=None, method=None, **kwargs):
            if path == "/pulls/2/merge":
                merges.append((method, data))
                return {"sha": "final", "merged": True}
            return {"/branches/loupedeck": {"commit": {"sha": os.environ["GITHUB_SHA"]}},
                    "/git/commits/preview": preview,
                    "/git/commits/final": {**preview, "parents": [{"sha": "start"}, {"sha": "candidate"}]},
                    "/git/commits/candidate": {**preview, "parents": [{"sha": "start"}, {"sha": "upstream"}]},
                    "/releases/latest": release("v1.2.0")}[path]
        with (patch.dict(os.environ, env), patch.object(s, "pull", return_value=pr),
              patch.object(s, "api", side_effect=api), patch.object(s, "summary"),
              patch.object(s, "output") as out, patch.object(s, "checks_passed", return_value=True)):
            with self.assertRaisesRegex(RuntimeError, "differs from trial"):
                s.verified_merge("1.2.0", False)
            self.assertFalse(merges)
            preview["tree"]["sha"] = "reviewed"
            s.verified_merge("1.2.0", False)
            pr.update(merged=True, merge_commit_sha="final", state="closed")
            os.environ["GITHUB_SHA"] = "final"
            s.verified_merge("1.2.0", True)
            self.assertEqual(merges, [("PUT", {"sha": "candidate", "merge_method": "merge"})])
            out.assert_called_with(merged="final", number=2)

    def test_unsigned_or_signed_production_only(self):
        with patch.dict(os.environ, {"MERGED": "whatever", "POLICY": "test-signing"}):
            with self.assertRaisesRegex(RuntimeError, "test signature"):
                s.publish("1.0.0")


if __name__ == "__main__":
    unittest.main()

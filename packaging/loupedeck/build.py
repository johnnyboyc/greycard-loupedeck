"""Build the single offline Windows setup. No access to the user's profile is needed."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

from profile import HERE, ROOT, package, require


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def acquire(folder, name, expected, version):
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / name
    if not dest.exists():
        url = f"https://github.com/jessolmstead/greycard/releases/download/v{version}/{name}"
        print("Downloading", url, flush=True)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            path = Path(tmp) / name
            with urlopen(url, timeout=120) as source, path.open("wb") as f:
                shutil.copyfileobj(source, f)
            require(digest(path) == expected, f"Rejecting download: {name}")
            path.rename(dest)
    require(digest(dest) == expected, f"Unexpected SHA-256: {dest}")
    return dest


def check_windows(setup, gui, version):
    command = r"""
$ErrorActionPreference='Stop'
$s=Get-AuthenticodeSignature -LiteralPath $env:LC_OFFICIAL
if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch '^CN=SIGNPATH FOUNDATION,') {
    throw 'Verify the upstream installer publisher before updating this check.'
}
$v = (Get-Item -LiteralPath $env:LC_GUI).VersionInfo
if ($v.FileVersion -cne $env:LC_VERSION -or $v.ProductVersion -cne $env:LC_VERSION -or
    $v.ProductName -cne 'greycard with Loupedeck+') {
    throw 'Build the fork editor from this revision. Its product name or version does not match.'
}
"""
    env = dict(os.environ, LC_OFFICIAL=str(setup), LC_GUI=str(gui), LC_VERSION=version)
    # A parent running PowerShell 7 can expose incompatible modules to Windows PowerShell.
    env.pop("PSMODULEPATH", None)
    shell = Path(os.environ["WINDIR"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command", command],
                   env=env, check=True)


def manifest(config, gui, official_zip, profile, guid):
    with ZipFile(official_zip) as z:
        bins = {name[4:]: hashlib.sha256(z.read(name)).hexdigest()
                for name in z.namelist() if re.fullmatch(r"bin/[A-Za-z0-9_.-]+", name)}
    official = bins.pop("greycard-ui.exe")
    require({"greycard.exe", "onnxruntime.dll", "webgpu_dawn.dll"} <= bins.keys(),
            "Unexpected Windows package layout")
    known = config["compatible_gui_sha256"]
    require(official == known[config["version"]][0], "Wrong official GUI pin")
    value = digest(gui)
    require(value != official, "Supply the fork's greycard-ui.exe")
    data = gui.read_bytes()
    for c in json.loads((HERE / "controls.json").read_text(encoding="utf-8")):
        for direction in ("increase", "decrease", "reset"):
            require(f"loupedeck-{c['property']}-{direction}".encode() in data,
                    "Patched commands missing from GUI")
    require(b"JPEG XS" not in data, "Upstream release excludes the JPEG XS decoder")
    result = {
        "Version": config["version"], "Gui": value, "Official": official,
        "Setup": config["setup_sha256"], "Profile": digest(profile), "ProfileId": guid
    }
    lines = ["using System.Collections.Generic;",
             '[assembly: System.Reflection.AssemblyVersion("' + config["version"] + '.0")]',
             '[assembly: System.Reflection.AssemblyProduct("greycard with Loupedeck+")]',
             '[assembly: System.Reflection.AssemblyCompany("greycard with Loupedeck+ contributors")]',
             '[assembly: System.Reflection.AssemblyInformationalVersion("' + config["version"] + '")]',
             '[assembly: System.Reflection.AssemblyFileVersion("' + config["version"] + '")]',
             '[assembly: System.Reflection.AssemblyTitle("greycard with Loupedeck+ Setup")]',
             "internal static class Pack {"]
    for key, text in result.items():
        lines.append(f'    public const string {key} = "{text}";')
    lines.append("    public static readonly Dictionary<string,string> Runtime = "
                 "new Dictionary<string,string> {")
    for name, sha in sorted(bins.items()):
        lines.append(f'        {{"{name}", "{sha}"}},')
    lines.append("    };")
    lines.append("    public static readonly Dictionary<string,string> Known = "
                 "new Dictionary<string,string> {")
    for version, hashes in known.items():
        require(re.fullmatch(r"\d+\.\d+\.\d+", version), "Invalid release version")
        for sha in hashes:
            require(re.fullmatch("[0-9a-f]{64}", sha), "Invalid legacy hash")
            lines.append(f'        {{"{sha}", "{version}"}},')
    lines.extend(["    };", "}"])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gui", type=Path, default=ROOT / "target/release/greycard-ui.exe")
    parser.add_argument("--downloads", type=Path, default=ROOT / "target/loupedeck/downloads")
    parser.add_argument("--out", type=Path, default=ROOT / "target/loupedeck/dist")
    parser.add_argument("--profile-only", action="store_true")
    parser.add_argument("--previous-gui", type=Path, help="Also test upgrading a copy of a known earlier GUI")
    parser.add_argument("--preview", type=Path, help="Save a wizard preview for visual checks")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    profile = out / "greycard-Loupedeck-Plus.lp5"
    guid = package(profile)
    print("Verified 45 commands, 17 adjustments, 71 actions and 4 layers.", flush=True)
    if args.profile_only:
        return
    config = json.loads((HERE / "release.json").read_text(encoding="utf-8"))
    version = config["version"]
    require(re.fullmatch(r"\d+\.\d+\.\d+", version), "Invalid version")
    cargo = (ROOT / "Cargo.toml").read_text(encoding="utf-8")
    require(re.search(r'^version = "([^"]+)"', cargo, re.M)[1] == version, "Update release.json")
    name = f"greycard-{version}-x86_64-windows"
    downloads = args.downloads.resolve()
    installer = acquire(downloads, name + "-setup.exe", config["setup_sha256"], version)
    official_zip = acquire(downloads, name + ".zip", config["zip_sha256"], version)
    gui = args.gui.resolve(strict=True)
    check_windows(installer, gui, version)
    info = manifest(config, gui, official_zip, profile, guid)
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    dest = out / f"greycard-Loupedeck-Plus-{version}-x64-Setup.exe"
    # Keep the simulated user profile short even under deep checkout paths.
    with tempfile.TemporaryDirectory(prefix="gc-") as tmp:
        work = Path(tmp)
        (work / "Pack.cs").write_text(info, encoding="ascii")
        with (work / "gui.gz").open("wb") as raw, gzip.GzipFile(
                filename="", mode="wb", fileobj=raw, compresslevel=6, mtime=0) as gz, gui.open("rb") as f:
            shutil.copyfileobj(f, gz)
        compiler = [str(csc), "/nologo", "/platform:x64", "/optimize+",
                        "/warnaserror+", "/codepage:65001",
                        "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
                        "/reference:System.IO.Compression.dll", "/reference:System.Runtime.Serialization.dll",
                        "/win32icon:" + str(ROOT / "assets/icon/greycard.ico"),
                        "/win32manifest:" + str(HERE / "setup.manifest"),
                        "/resource:gui.gz,gui", f"/resource:{installer},installer",
                        f"/resource:{profile},profile"]
        sources = ["Pack.cs", str(HERE / "Setup.cs"), str(HERE / "Wizard.cs")]
        # Exercise the real file swap using a disposable folder and the exact
        # official binaries. Only the test executable can substitute a fixture.
        (work / "official").mkdir()
        with ZipFile(official_zip) as z:
            for name in z.namelist():
                if re.fullmatch(r"bin/[A-Za-z0-9_.-]+", name):
                    (work / "official" / name[4:]).write_bytes(z.read(name))
        if args.previous_gui:
            shutil.copyfile(args.previous_gui, work / "previous.exe")
        subprocess.run(compiler + ["/target:exe", "/main:Fixture", "/out:Fixture.exe"]
                       + sources + [str(HERE / "SetupTests.cs")], cwd=work, check=True)
        subprocess.run([str(work / "Fixture.exe")], cwd=work, timeout=180, check=True)
        if args.preview:
            shutil.copyfile(work / "preview.png", args.preview)
        subprocess.run(compiler + ["/target:winexe", "/out:Setup.exe"] + sources, cwd=work, check=True)
        exe = work / "Setup.exe"
        subprocess.run([str(exe), "--self-test"], cwd=work, timeout=180, check=True)
        with tempfile.TemporaryDirectory(dir=out) as staging:
            staged = Path(staging) / dest.name
            shutil.copyfile(exe, staged)
            require(digest(staged) == digest(exe), "Setup copy failed verification")
            staged.replace(dest)
    sums = "".join(f"{digest(f)}  {f.name}\n" for f in (dest, profile))
    (out / "SHA256SUMS").write_text(sums, encoding="ascii", newline="\n")
    print(sums, end="")


if __name__ == "__main__":
    main()

"""Check the public signing contract without secrets or signing requests."""

import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NS = "{http://signpath.io/artifact-configuration/v1}"
PRODUCT = "greycard with Loupedeck+"


def check(element, name, attrs, count):
    if element.tag != NS + name or element.attrib != attrs or len(element) != count:
        raise ValueError(f"Unexpected {name} configuration")


def check_config(path, filename):
    root = ET.parse(path).getroot()
    check(root, "artifact-configuration", {}, 2)
    check(root[0], "parameters", {}, 1)
    check(root[0][0], "parameter", {"name": "version", "required": "true"}, 0)
    check(root[1], "zip-file", {}, 1)
    check(root[1][0], "pe-file", {"path": filename, "product-name": PRODUCT,
                                 "product-version": "${version}"}, 1)
    check(root[1][0][0], "authenticode-sign", {}, 0)


if __name__ == "__main__":
    check_config(HERE / "loupedeck-editor.xml", "greycard-ui.exe")
    check_config(HERE / "loupedeck-setup.xml", "greycard-Loupedeck-Plus-${version}-x64-Setup.exe")
    config = json.loads((HERE.parent / "release.json").read_text(encoding="utf-8"))
    version = config["version"]
    cargo = (ROOT / "Cargo.toml").read_text(encoding="utf-8")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or not re.search(
            '^version = "' + re.escape(version) + '"$', cargo, re.M):
        raise ValueError("Version mismatch")
    if not re.fullmatch(r"[0-9a-f]{40}", config["upstream_commit"]):
        raise ValueError("Invalid source pin")
    print(f"Checked two single-file configurations for {PRODUCT} {version}.")

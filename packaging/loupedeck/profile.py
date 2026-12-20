"""Package only the four public files of the Loupedeck+ export."""

import json
import re
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FILES = ("ApplicationInfo.json", "ProfileInfo.json",
         "metadata/AdvancedInfo.json", "metadata/LoupedeckPackage.yaml")
SLOTS = (33, 46, 40, 44, 35, 34, 45, 37, 36, 38, 39, 41, 42, 33, 41)


def require(test, message):
    if not test:
        raise ValueError(message)


def key(value, expected):
    # Check both the readable label and the Windows virtual key actually sent.
    parts = expected.split("+")
    fn = int(parts[-1][1:])
    mask = (2 if "Ctrl" in parts else 0) | (4 if "Shift" in parts else 0)
    label = expected.replace("Ctrl+", "ControlOrCommand+")
    require(value == (f"{label}___134809609___{expected}___win-{111 + fn}"
                      f"#¤%&+?{mask}#¤%&+?134809609#¤%&+?0"), f"Key mismatch: {expected}")


def check_profile(data):
    app = json.loads(data[FILES[0]])
    p = json.loads(data[FILES[1]])
    require(p["name"] == app["defaultProfileName"]
            and p["deviceType"] == app["deviceType"] == "Loupedeck15"
            and p["applicationName"] == app["name"] == app["processOrBundleName"] == "greycard-ui"
            and re.fullmatch("[A-F0-9]{32}", p["name"]), "Wrong profile target")
    require(("name: " + p["name"]) in data[FILES[3]].decode().splitlines(), "Wrong package ID")
    require(not json.loads(data[FILES[2]])["additionalPluginNames"], "Unexpected plugin")
    controls = json.loads((HERE / "controls.json").read_text(encoding="utf-8"))
    actions = {a["name"]: a for a in p["profileActions"]}
    dials = {"$@Generic___@MacroAdjustment___" + a["name"]: a for a in p["macroAdjustments"]}
    layers = p["layout"]["layoutModes"][0]["workspaces"]
    require((len(controls), len(actions), len(dials), len(layers)) == (15, 71, 17, 4),
            "Unexpected controller layout")
    for w in layers:
        for name in w["pressActions"]:
            if name:
                require(actions[name]["templateActionName"] == "$@Generic___@KeyboardKey",
                        "Only keyboard button actions are expected")
        for name in w["rotateActions"]:
            if name:
                for command in dials[name]["actionEditorCommands"]:
                    require(command["templateName"] == "$@Generic___@KeyboardKey",
                            "Only keyboard dial actions are expected")
    for i in range(2):
        for field in ("pressActions", "rotateActions"):
            require(layers[i][field] == layers[i+2][field], "Unexpected Custom layer")

    keys = (ROOT / "crates/greycard-ui/src/keys.rs").read_text(encoding="utf-8")
    defaults = re.findall(r'"(loupedeck-[a-z-]+)",\s*&\["([^"]+)"\]', keys)
    expected = {}
    for i, (c, slot) in enumerate(zip(controls, SLOTS)):
        for suffix, field in [("increase", "clockwise"), ("decrease", "counterclockwise"),
                              ("reset", "press")]:
            expected["loupedeck-" + c["property"] + "-" + suffix] = c[field]
        for layer in ([1] if i >= 13 else [0] if slot in (33, 41) else [0, 1]):
            w = layers[layer]
            a = dials[w["rotateActions"][slot]]
            require(a["displayName"] == c["parameter"], "Wrong dial position")
            commands = {v["name"]: v["actionParameters"]["keyboardKey"]
                        for v in a["actionEditorCommands"]}
            for direction, field in [("actionsLeft", "counterclockwise"),
                                     ("actionsRight", "clockwise")]:
                command, = a[direction]
                key(commands[command], c[field])
            press = actions[w["pressActions"][slot]]
            key(press["actionParameters"]["parameters"]["keyboardKey"], c["press"])
    require(len(defaults) == len(set(expected.values())) == 45 and dict(defaults) == expected,
            "Profile, mapping and Rust shortcuts disagree")
    require(expected["loupedeck-exposure-decrease"] == "Shift+F16"
            and "Ctrl+Shift+F1" not in expected.values(), "Directory Opus conflict")
    return p["name"]


def package(destination):
    data = {name: (HERE / "profile" / name).read_text(encoding="utf-8")
            .rstrip().replace("\n", "\r\n").encode("utf-8") for name in FILES}
    guid = check_profile(data)
    with ZipFile(destination, "w") as archive:
        for name, content in data.items():
            entry = ZipInfo(name, (2026, 12, 3, 7, 52, 28))
            entry.create_system = 0
            archive.writestr(entry, content, compress_type=ZIP_DEFLATED)
    with ZipFile(destination) as archive:
        require(archive.testzip() is None and len(archive.namelist()) == len(FILES),
                "Invalid lp5 archive")
        check_profile({name: archive.read(name) for name in FILES})
    return guid

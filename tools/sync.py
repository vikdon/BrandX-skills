"""Synchronize the compatibility manifest and portable skill folders."""
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]


def compatibility_manifest(manifest):
    common = {k: v for k, v in manifest.items() if k not in ("$schema", "extensions")}
    settings = dict(manifest["extensions"]["com.openai"])
    return {**common, "interface": settings.pop("interface"), "skills": "./skills",
            "extensions": {"com.openai": settings}}


def main():
    source = json.loads((ROOT / "plugin.json").read_bytes())
    overlay = ROOT / ".codex-plugin" / "plugin.json"
    overlay.parent.mkdir(exist_ok=True)
    data = json.dumps(compatibility_manifest(source), ensure_ascii=False, indent=2)
    overlay.write_bytes((data + "\n").encode())
    for skill in sorted((ROOT / "skills").glob("brandx-*")):
        for name in ("preflight.py", "sdk.zip"):
            shutil.copyfile(ROOT / "runtime" / name, skill / "scripts" / name)
        (skill / "assets").mkdir(exist_ok=True)
        shutil.copyfile(ROOT / "assets/brandx.png", skill / "assets/brandx.png")


if __name__ == "__main__":
    main()

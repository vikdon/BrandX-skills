"""Build standalone skills and an Agent Plugins bundle from the same files."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_STORED

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
VERSION = json.loads((ROOT / "plugin.json").read_bytes())["version"]


def pack(name, entries):
    target = OUT / f"{name}-{VERSION}.zip"
    with ZipFile(target, "w") as archive:
        for rel, path in sorted(entries.items()):
            info = ZipInfo(f"{name}/{rel}", (2026, 12, 23, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            data = path.read_bytes()
            if path.suffix not in (".zip", ".png"):
                data = data.replace(b"\r\n", b"\n")
            archive.writestr(info, data, ZIP_STORED)
    with ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError(f"Corrupt archive {target}")
    print(target.name)
    return f"{hashlib.sha256(target.read_bytes()).hexdigest()}  {target.name}\n"


def main():
    OUT.mkdir(exist_ok=True)
    records = []
    common = {name: ROOT / name for name in ("LICENSE", "requirements.txt", "NOTICE.md")}
    plugin = {**common, "plugin.json": ROOT / "plugin.json"}
    plugin[".codex-plugin/plugin.json"] = ROOT / ".codex-plugin/plugin.json"
    plugin["assets/brandx.png"] = ROOT / "assets/brandx.png"
    for skill in sorted((ROOT / "skills").glob("brandx-*")):
        files = {path.relative_to(skill).as_posix(): path for path in skill.rglob("*")
                 if path.is_file() and path.suffix in {".md", ".yaml", ".py", ".zip", ".json"}}
        for name in ("sdk.zip", "preflight.py"):
            if files["scripts/" + name].read_bytes() != (ROOT / "runtime" / name).read_bytes():
                raise ValueError("Run tools/sync.py first")
        if f'version: "{VERSION}"' not in files["SKILL.md"].read_text(encoding="utf-8"):
            raise ValueError("Unexpected skill version")
        records.append(pack(skill.name, {**common, **files}))
        plugin.update({f"skills/{skill.name}/{key}": val for key, val in files.items()})
    records.append(pack("brandx-skills", plugin))
    (OUT / "SHA256SUMS.txt").write_bytes("".join(records).encode())


if __name__ == "__main__":
    main()

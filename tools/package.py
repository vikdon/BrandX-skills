"""Build the directory plugin and individual skills from a fixed release inventory."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_STORED

from sync import compatibility_manifest

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
SKILLS = {
    "campaign": "campaign", "creator": "create", "designer": "design",
    "governance": "review", "image": "image", "localization": "localize",
    "media-qa": "probe", "reader": "read", "validator": "validate", "video": "video",
}
ICON = "assets/brandx.png"


def read_file(root, rel):
    path = root / rel
    if not path.is_file() or path.is_symlink() or path.resolve() != path.absolute():
        raise ValueError(f"Missing file or symlink in release path: {rel}")
    data = path.read_bytes()
    if path.suffix not in (".zip", ".png"):
        data = data.replace(b"\r\n", b"\n")
    return data


def inventory(root):
    names = ("LICENSE", "requirements.txt", "NOTICE.md")
    common = {p: read_file(root, p) for p in names}
    plugin = {**common, **{p: read_file(root, p) for p in
                          ("plugin.json", ".codex-plugin/plugin.json", ICON)}}
    if (plugin[ICON][:8] != b"\x89PNG\r\n\x1a\n"
            or plugin[ICON][16:24] != bytes.fromhex("0000020000000200")
            or plugin[ICON][25:26] != b"\x06" or len(plugin[ICON]) > 5 * 1024 * 1024):
        raise ValueError("Expected the 512 x 512 RGBA BrandX mark")
    manifest = json.loads(plugin["plugin.json"])
    overlay = json.loads(plugin[".codex-plugin/plugin.json"])
    if overlay != compatibility_manifest(manifest):
        raise ValueError("Stale compatibility manifest. Run tools/sync.py.")
    version = manifest["version"]
    if manifest["name"] != "brandx-skills" or (root / ".app.json").exists():
        raise ValueError("Expected the standalone brandx-skills plugin")
    for doc in (manifest, overlay):
        if any(section.get("apps") is not None for section in
               (doc, doc["extensions"]["com.openai"])):
            raise ValueError("App bindings cannot be included in this release")
    for field in ("logo", "composerIcon"):
        if overlay["interface"][field] != "./" + ICON:
            raise ValueError(f"Unexpected {field} icon path")
    dirs = {s.parent.name for s in (root / "skills").glob("*/SKILL.md")}
    if dirs != {"brandx-" + key for key in SKILLS}:
        raise ValueError("Skill directories differ from the release inventory")
    bundles = {}
    for key, command in SKILLS.items():
        name = "brandx-" + key
        skill = root / "skills" / name
        paths = ["SKILL.md", "agents/openai.yaml", ICON, "scripts/sdk.zip",
                 "scripts/preflight.py", f"scripts/{command}.py"]
        if key == "media-qa":
            paths.extend(["FRAME-AUDIT.md", "avenor-r02.json", "scripts/frames.py"])
        files = {path: read_file(skill, path) for path in paths}
        if files[ICON] != plugin[ICON]:
            raise ValueError(f"Stale icon in {name}. Run tools/sync.py.")
        yaml = files["agents/openai.yaml"].decode().splitlines()
        for field in ("icon_small", "icon_large"):
            if yaml.count(f'  {field}: "./{ICON}"') != 1:
                raise ValueError(f"Missing or incorrect {field} in {name}")
        for file in ("sdk.zip", "preflight.py"):
            if files["scripts/" + file] != read_file(root, "runtime/" + file):
                raise ValueError(f"Stale runtime in {name}. Run tools/sync.py.")
        if f'version: "{version}"' not in files["SKILL.md"].decode():
            raise ValueError(f"Unexpected skill version in {name}")
        bundles[name] = {f"{name}/{path}": data for path, data in {**common, **files}.items()}
        plugin.update({f"skills/{name}/{path}": data for path, data in files.items()})
    bundles[manifest["name"]] = plugin
    return version, bundles


def build(root, out):
    version, bundles = inventory(root)
    out.mkdir(exist_ok=True)
    records = []
    for name, entries in bundles.items():
        target = out / f"{name}-{version}.zip"
        with ZipFile(target, "w") as archive:
            for path, data in sorted(entries.items()):
                info = ZipInfo(path, (2026, 12, 23, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data, ZIP_STORED)
        with ZipFile(target) as archive:
            if archive.namelist() != sorted(entries) or any(
                    archive.read(k) != v for k, v in entries.items()):
                raise ValueError(f"Release verification failed for {target.name}")
        records.append(f"{hashlib.sha256(target.read_bytes()).hexdigest()}  {target.name}\n")
    (out / "SHA256SUMS.txt").write_bytes("".join(records).encode())
    return [f"{name}-{version}.zip" for name in bundles]


if __name__ == "__main__":
    print(*build(ROOT, OUT), sep="\n")

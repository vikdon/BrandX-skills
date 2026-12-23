"""Build individual, reproducible skill bundles from the release tree."""
import hashlib
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_STORED

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
VERSION = "1.0.0"


def main():
    OUT.mkdir(exist_ok=True)
    records = []
    for folder in sorted((ROOT / "skills").glob("brandx-*")):
        name = folder.name
        script, = (folder / "scripts").glob("*.py")
        files = [folder / "SKILL.md", folder / "agents/openai.yaml", script,
                 ROOT / "LICENSE", ROOT / "requirements.txt"]
        target = OUT / f"{name}-{VERSION}.zip"
        with ZipFile(target, "w") as archive:
            for path in files:
                rel = path.relative_to(folder) if path.is_relative_to(folder) else Path(path.name)
                entry = ZipInfo(f"{name}/{rel.as_posix()}", (2026, 12, 23, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                data = path.read_bytes().replace(b"\r\n", b"\n")
                archive.writestr(entry, data, ZIP_STORED)
        with ZipFile(target) as archive:
            if archive.testzip() is not None:
                raise ValueError(f"Corrupt archive {target}")
        records.append(f"{hashlib.sha256(target.read_bytes()).hexdigest()}  {target.name}\n")
        print(target.name)
    (OUT / "SHA256SUMS.txt").write_bytes("".join(records).encode())


if __name__ == "__main__":
    main()

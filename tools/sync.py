"""Materialize independent skill folders. Git stores identical blobs once."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
for skill in sorted((root / "skills").glob("brandx-*")):
    for name in ("preflight.py", "sdk.zip"):
        shutil.copyfile(root / "runtime" / name, skill / "scripts" / name)

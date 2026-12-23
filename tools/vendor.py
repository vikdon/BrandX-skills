"""Maintainers only. Rebuild the portable source archive from pinned distributions."""
from importlib.metadata import distribution
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
pins = {
    'vikdon-brandx': '1.0.0', 'attrs': '26.1.0', 'jsonschema': '4.26.0',
    'jsonschema-specifications': '2025.9.1', 'referencing': '0.37.0',
    'typing-extensions': '4.16.0',
}
files = {'rpds.py': (root/'runtime/rpds.py').read_bytes()}
for package, version in pins.items():
    dist = distribution(package)
    if dist.version != version:
        raise ValueError(f'Expected {package}=={version}')
    for entry in dist.files:
        name = entry.as_posix()
        if 'tests' in entry.parts or name.startswith(('.', '/')) or '..' in entry.parts:
            continue
        if '/licenses/' in name or name.endswith('.dist-info/METADATA') or (
            '.dist-info/' not in name and (name.endswith('.py') or '/schemas/' in name)
        ):
            if '__pycache__' not in name:
                files[name] = entry.locate().read_bytes()
with ZipFile(root/'runtime/sdk.zip', 'w') as archive:
    for name, data in sorted(files.items()):
        archive.writestr(ZipInfo(name, (2026,12,23,0,0,0)), data, ZIP_DEFLATED, 9)

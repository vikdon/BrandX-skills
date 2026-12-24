"""Build a core kit from explicit inputs and verify it before saving."""
import argparse
import json
from pathlib import Path
import re
import sys

try:
    from preflight import Kit
except Exception:
    # Without this, an incomplete copy would look like an unmet expectation.
    print(json.dumps({"stage": "preflight", "error": "IncompleteInstallation",
                      "detail": "preflight.py is missing or damaged. Restore the complete release.",
                      "kit_validation": "not-run"}), file=sys.stderr)
    raise SystemExit(3)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    for field in ("id", "name", "author", "modified"):
        p.add_argument("--" + field, required=True)
    p.add_argument("--revision", default="1")
    p.add_argument("--primary", help="Opaque sRGB #RRGGBB")
    p.add_argument("--heading", help="Heading typeface family name")
    p.add_argument("--logo", type=Path, help="Local static SVG")
    for field in ("holder", "license", "source", "restrictions"):
        p.add_argument("--" + field)
    a = p.parse_args()
    if a.output.suffix.lower() != ".brandx":
        p.error("Choose a new .brandx output path")
    core = Kit.create(a.id, a.name, a.author, a.modified, a.revision).core
    parts, tokens = {}, {}
    path = "tokens/brand.tokens.json"
    if a.primary is not None:
        if not re.fullmatch(r"#[a-fA-F0-9]{6}", a.primary):
            p.error("Expected #RRGGBB")
        rgb = [int(a.primary[i:i+2], 16) / 255 for i in (1, 3, 5)]
        tokens["primary"] = {"$type": "color", "$value": {
            "colorSpace": "srgb", "components": rgb, "hex": a.primary.upper()}}
        core["colors"] = [{"role": "primary", "token": path + "#primary"}]
    if a.heading:
        tokens["heading"] = {"$type": "fontFamily", "$value": a.heading}
        core["fonts"] = [{"role": "heading", "family": path + "#heading"}]
    if tokens:
        parts[path] = json.dumps(tokens).encode()
    if a.logo:
        if a.logo.suffix.lower() != ".svg" or not all((a.source, a.holder, a.license)):
            p.error("An SVG requires --source, --holder and --license")
        rights = {"holder": a.holder, "license": a.license}
        if a.restrictions:
            rights["restrictions"] = a.restrictions
        parts["assets/primary.svg"] = a.logo.read_bytes()
        core["assets"] = [{"id": "mark", "path": "assets/primary.svg",
                           "source": a.source, "rights": rights}]
        core["logos"] = [{"role": "primary", "asset": "mark"}]
    elif any((a.source, a.holder, a.license, a.restrictions)):
        p.error("Supply --logo with the artwork records")
    parts["core.json"] = json.dumps(core, indent=2).encode()
    data = Kit.from_parts(parts).to_bytes()
    verified = Kit.from_bytes(data)
    with a.output.open("xb") as file:
        file.write(data)
    print(json.dumps({"created": str(a.output), "brand": verified.brand,
                      "bytes": len(data), "validated": True}))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

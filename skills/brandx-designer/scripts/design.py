"""Resolve a design handoff and optionally copy one original logo."""
import argparse
import json
from pathlib import Path
from preflight import Kit


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kit")
    p.add_argument("--role", default="primary")
    p.add_argument("--export", type=Path, help="New local logo path with the original suffix")
    a = p.parse_args()
    kit = Kit.load(a.kit)
    core = kit.core
    roles = {x["role"]: x["asset"] for x in core.get("logos", [])}
    asset = next((x for x in kit.assets if x["id"] == roles.get(a.role)), None)
    if a.export:
        if not asset or kit.opaque:
            p.error("Missing logo role or uninterpreted module. Review the kit first.")
        suffix = Path(asset["path"]).suffix.lower()
        if not suffix or a.export.suffix.lower() != suffix:
            p.error("Use the original file extension")
        data = kit.logo(a.role)
        with a.export.open("xb") as stream:
            stream.write(data)
    report = {"brand": kit.brand, "logo_roles": roles, "selected_asset": asset,
              "export": str(a.export) if a.export else None, "opaque": kit.opaque,
              "colors": {c["role"]: kit.color(c["role"]) for c in core.get("colors", [])},
              "fonts": {f["role"]: kit.font(f["role"]) for f in core.get("fonts", [])},
              "modules_to_review": [row["id"] for row in kit.extensions]}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        import sys
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

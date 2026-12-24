"""Inspect a validated kit without extracting any archive paths."""
import argparse
import json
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit")
    parser.add_argument("--module", help="Read one supported extension by ID")
    parser.add_argument("--tokens", action="store_true", help="Include resolved token records")
    args = parser.parse_args()
    kit = Kit.load(args.kit)
    result = {"brand": kit.brand, "metadata": kit.metadata, "extensions": kit.extensions,
              "opaque": kit.opaque}
    if args.module:
        available = sorted({x["id"] for x in kit.extensions} - set(kit.opaque))
        if args.module in kit.opaque:
            parser.error(f"This SDK cannot read the module {args.module!r}. Do not interpret it.")
        if args.module not in available:
            parser.error(f"This kit has no module {args.module!r}. Available: " + (", ".join(available) or "none"))
        result["module"] = kit.extension(args.module)
    else:
        core = kit.core
        result.update(assets=kit.assets, logos=core.get("logos", []),
                      colors={x["role"]: kit.color(x["role"]) for x in core.get("colors", [])},
                      fonts={x["role"]: kit.font(x["role"]) for x in core.get("fonts", [])})
    if args.tokens:
        result["tokens"] = kit.tokens
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

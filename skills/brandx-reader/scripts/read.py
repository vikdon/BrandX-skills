"""Inspect a validated kit without extracting any archive paths."""
import argparse
import json
from preflight import Kit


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
        import sys
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

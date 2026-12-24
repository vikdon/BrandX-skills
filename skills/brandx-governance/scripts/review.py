"""Collect rule evidence and rights without granting any permissions."""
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
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kit")
    p.add_argument("--module", action="append", help="Limit evidence to a module. Repeatable.")
    a = p.parse_args()
    kit = Kit.load(a.kit)
    modules = [x["id"] for x in kit.extensions]
    selected = a.module or modules
    missing = sorted(set(selected) - set(modules))
    rules = {m: kit.rules(m) for m in selected if m in modules and m not in kit.opaque}
    extra = {m: sorted(set(kit.extension(m)) - {"id", "version", "rules"}) for m in rules}
    print(json.dumps({"brand": kit.brand, "assets": kit.assets, "rules": rules,
                      "module_fields": extra, "opaque": kit.opaque, "missing": missing,
                      "unexamined": sorted(set(modules) - set(selected)),
                      "decision": "review-required"}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

"""Validate BRANDX structure and optionally check explicit identity expectations."""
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
    p.add_argument("--brand-id")
    p.add_argument("--revision")
    p.add_argument("--logo-role")
    p.add_argument("--require-module", action="append", default=[])
    p.add_argument("--strict", action="store_true", help="Fail on opaque modules")
    a = p.parse_args()
    kit = Kit.load(a.kit)
    failures = []
    for field, expectation in (("id", a.brand_id), ("revision", a.revision)):
        if expectation is not None and kit.brand[field] != expectation:
            failures.append("Mismatch in brand." + field)
    if a.logo_role and not any(x["role"] == a.logo_role for x in kit.core.get("logos", [])):
        failures.append("Missing logo role " + a.logo_role)
    for module in a.require_module:
        if module not in {x["id"] for x in kit.extensions} or module in kit.opaque:
            failures.append("Missing or unsupported module " + module)
    if a.strict and kit.opaque:
        failures.append("Opaque extensions present")
    print(json.dumps({"structure": "valid", "brand": kit.brand, "opaque": kit.opaque,
                      "expectation_failures": failures, "approval": "not-assessed"}))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

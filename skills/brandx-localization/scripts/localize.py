"""Select exactly one local market record and collect market review evidence."""
import argparse
import json
import subprocess
import sys

try:
    from preflight import Kit
except Exception:
    # Without this, an incomplete copy would look like an unmet expectation.
    print(json.dumps({"stage": "preflight", "error": "IncompleteInstallation",
                      "detail": "preflight.py is missing or damaged. Restore the complete release.",
                      "kit_validation": "not-run"}), file=sys.stderr)
    raise SystemExit(3)


def unique(pairs):
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError("Duplicate market field")
        record[key] = value
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit")
    parser.add_argument("--market", required=True)
    parser.add_argument("--locale")
    parser.add_argument("--asset", default="market-matrix")
    args = parser.parse_args()
    kit = Kit.load(args.kit)
    active = {x["id"] for x in kit.extensions} - set(kit.opaque)
    modules = {"verbal-identity", "legal", "brand-governance", "brand-compliance", "typography"}
    result = {"brand": kit.brand, "market": args.market, "asset": args.asset,
              "rules": {m: kit.rules(m) for m in sorted(active & modules)},
              "gaps": sorted(modules - active), "opaque": kit.opaque, "decision": "hold"}
    if args.asset not in {a["id"] for a in kit.assets}:
        result["reason"] = "missing-matrix"
    else:
        raw = kit.asset(args.asset)
        if len(raw) > 2097152:
            raise ValueError("Matrix exceeds 2 MiB")
        matrix = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        if not isinstance(matrix, dict) or not isinstance(matrix.get("markets"), list):
            raise ValueError("Expected a JSON object with a markets array")
        matches = [row for row in matrix["markets"] if isinstance(row, dict)
                   and row.get("market") == args.market
                   and (args.locale is None or row.get("locale") == args.locale)]
        if len(matches) == 1 and matches[0].get("locale"):
            result.update(record=matches[0], release_state=matrix.get("releaseState"),
                          decision="review-required")
        else:
            result["reason"] = "missing-or-ambiguous-market"
    print(json.dumps(result))
    if result["decision"] == "hold":
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError,
            subprocess.SubprocessError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

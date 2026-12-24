"""Select exactly one local market record and collect market review evidence."""
import argparse
import hashlib
import json
import re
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


MODULES = {"verbal-identity", "legal", "brand-governance", "brand-compliance", "typography"}
# Optional fields with which the data of a kit can name the brand and revision it was made for.
IDENTITY = {"brandId": "id", "kitBrandId": "id", "kitRevision": "revision"}
LIMIT = 2097152


def unique(pairs):
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError("Duplicate market field")
        record[key] = value
    return record


def nodes(value):
    if isinstance(value, dict):
        yield value
        value = list(value.values())
    if isinstance(value, list):
        for child in value:
            yield from nodes(child)


def documents(kit):
    for row in kit.assets:
        if row["path"].endswith(".json") and len(kit.asset(row["id"])) <= LIMIT:
            yield row["id"], json.loads(kit.asset(row["id"]).decode("utf-8"))


def conflicts(kit, args, digest, matrix):
    """List every reference that does not fit the expected or the actual brand, revision and data."""
    found = []
    for label, expected, actual in (("brand id", args.brand_id, kit.brand["id"]),
                                    ("revision", args.revision, kit.brand["revision"]),
                                    ("data sha256", args.data_sha256, digest)):
        if expected is not None and expected != actual:
            found.append({"where": "task", "field": label, "expected": expected, "found": actual})
    if isinstance(matrix.get("marque"), str) and matrix["marque"] != kit.brand["name"]:
        found.append({"where": args.asset, "field": "marque", "expected": kit.brand["name"], "found": matrix["marque"]})
    # Nested records can describe other brands on purpose. Only the top level of a document
    # and records that point to the selected data speak about this kit.
    path = next(row["path"] for row in kit.assets if row["id"] == args.asset)
    for name, document in documents(kit):
        for node in nodes(document):
            if node is not document and not {path, args.asset} & {v for v in node.values() if isinstance(v, str)}:
                continue
            for field, key in IDENTITY.items():
                if isinstance(node.get(field), str) and node[field] != kit.brand[key]:
                    found.append({"where": name, "field": field, "expected": kit.brand[key], "found": node[field]})
    return found


def market_lists(kit):
    """Describe lists that look like market data. Nothing is guessed from them."""
    found = []
    for name, document in documents(kit):
        for key, rows in (document.items() if isinstance(document, dict) else ()):
            if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
                continue
            if not any("locale" in r for r in rows):
                continue
            missing = [f for f in ("market", "locale") if not all(isinstance(r.get(f), str) and r[f] for r in rows)]
            found.append({"asset": name, "list": key, "locales": [r.get("locale") for r in rows], "missing": missing,
                          "supported": key == "markets" and not missing})
    return found


def rule_scope(rules, rows, record):
    """Sort rules by the markets that their text names. Conditions are free text, so a person confirms them."""
    names = {}
    for row in rows:
        dealer = row.get("dealer") if isinstance(row.get("dealer"), dict) else {}
        for word in (row.get("market"), row.get("locale"), dealer.get("city")):
            if isinstance(word, str) and word:
                names.setdefault(word, set()).add(row.get("market"))
    pattern = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, sorted(names, key=len, reverse=True))) + r")(?![\w-])")

    def named(*texts):
        return {m for text in texts for word in pattern.findall(text or "") for m in names[word]}

    result = {"general": [], "selected_market": [], "other_market": [], "undetermined": []}
    for module, entries in rules.items():
        for rule in entries:
            key = f"{module}#{rule['id']}"
            condition = named(rule.get("scope"), rule.get("when"))
            text = named(rule["statement"], (rule.get("check") or {}).get("instructions"))
            if record["market"] in condition:
                result["selected_market"].append(key)
            elif condition:
                result["other_market"].append({"rule": key, "names": sorted(condition)})
            elif text - {record["market"]}:
                result["undetermined"].append({"rule": key, "names": sorted(text)})
            else:
                result["selected_market" if text else "general"].append(key)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit")
    parser.add_argument("--market", required=True)
    parser.add_argument("--locale")
    parser.add_argument("--asset", default="market-matrix")
    parser.add_argument("--brand-id", help="Brand ID named in the task")
    parser.add_argument("--revision", help="Exact revision named in the task. 03 and 3 differ")
    parser.add_argument("--data-sha256", help="SHA-256 of the approved market data, from the task")
    args = parser.parse_args()
    kit = Kit.load(args.kit)
    active = {x["id"] for x in kit.extensions} - set(kit.opaque)
    result = {"brand": kit.brand, "market": args.market, "asset": args.asset,
              "rules": {m: kit.rules(m) for m in sorted(active & MODULES)},
              "gaps": sorted(MODULES - active), "opaque": kit.opaque, "decision": "hold"}

    def unsupported(reason):
        result.update(reason=reason, market_data=market_lists(kit),
                      detail="This command reads a markets array whose rows have market and locale fields. Other "
                             "formats need a manual review of the listed data. Do not infer missing fields.")

    if args.asset not in {a["id"] for a in kit.assets}:
        unsupported("missing-matrix")
    else:
        raw = kit.asset(args.asset)
        if len(raw) > LIMIT:
            raise ValueError("Matrix exceeds 2 MiB")
        matrix = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        rows = matrix.get("markets") if isinstance(matrix, dict) else None
        rows = [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
        if not any(isinstance(row.get("market"), str) for row in rows):
            unsupported("unsupported-format")
        else:
            digest = hashlib.sha256(raw).hexdigest()
            matches = [row for row in rows if row.get("market") == args.market
                       and (args.locale is None or row.get("locale") == args.locale)]
            result["data_sha256"] = digest
            result["conflicts"] = conflicts(kit, args, digest, matrix)
            result["unconfirmed"] = [name for name, value in (("brand id", args.brand_id), ("revision", args.revision),
                                                              ("data sha256", args.data_sha256)) if value is None]
            if result["conflicts"]:
                result["reason"] = "identity-conflict"
            elif len(matches) == 1 and matches[0].get("locale"):
                result.update(record=matches[0], release_state=matrix.get("releaseState"),
                              rule_scope=rule_scope(result["rules"], rows, matches[0]), decision="review-required")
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

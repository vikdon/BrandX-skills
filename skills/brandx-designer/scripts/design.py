"""Resolve a design handoff and optionally copy one original logo with its notice."""
import argparse
import hashlib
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

# Licenses that allow copies only together with their copyright and license text.
KEEP_TEXT = re.compile(r"\b(?:MIT|ISC|BSD|Apache|OFL|MPL|GPL|LGPL|AGPL)\b", re.IGNORECASE)


def nodes(value):
    if isinstance(value, dict):
        yield value
        value = list(value.values())
    if isinstance(value, list):
        for child in value:
            yield from nodes(child)


def notices(kit, rights, digest):
    """Find the notices that the rights of an asset refer to. Never return one for other artwork."""
    text = rights["license"] + "\n" + rights.get("restrictions", "")
    paths = {row["path"]: row["id"] for row in kit.assets}
    found = []
    for path in sorted({p.rstrip(".") for p in re.findall(r"assets/[A-Za-z0-9._/-]+", text)}):
        if path not in paths or not path.endswith(".json"):
            raise ValueError(f"The rights refer to {path}, which this kit cannot provide. Nothing was exported.")
        rows = [row for row in nodes(json.loads(kit.asset(paths[path])))
                if isinstance(row.get("notice"), str) and row["notice"].strip()
                and row.get("sha256", digest) == digest]
        if not rows:
            raise ValueError(f"{path} has no notice for this artwork. Nothing was exported.")
        found.extend((path, row) for row in rows)
    return found


def accompany(kit, asset, name, digest):
    """Write down what has to travel with the artwork, and whether anything is missing."""
    rights, brand = asset["rights"], kit.brand
    found = notices(kit, rights, digest)
    lines = [f"Notice for {name}", "Keep this file together with the artwork.", "",
             f"Brand: {brand['name']} ({brand['id']}), revision {brand['revision']}",
             f"Asset: {asset['id']}", f"SHA-256: {digest}", f"Source: {asset['source']}",
             f"Rights holder: {rights['holder']}", f"License: {rights['license']}"]
    if rights.get("restrictions"):
        lines.append(f"Restrictions: {rights['restrictions']}")
    for path, row in found:
        lines += ["", f"Notice from {path}"]
        lines += [f"{key.capitalize()}: {row[key]}" for key in ("credit", "terms") if isinstance(row.get(key), str)]
        lines += ["", row["notice"].strip()]
    missing = None
    if not found and KEEP_TEXT.search(rights["license"]):
        missing = "The license requires its text to stay with every copy. This kit does not contain it."
        lines += ["", "Incomplete: " + missing]
    return "\n".join(lines) + "\n", missing


def save(files):
    """Create all files or none. Existing files stay as they are."""
    created = []
    try:
        for path, data in files:
            with path.open("xb") as stream:
                created.append(path)
                stream.write(data)
    except OSError:
        for path in created:
            path.unlink()
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kit")
    p.add_argument("--role", help="Logo role. Default: primary")
    p.add_argument("--export", type=Path, help="New local logo path with the original suffix. "
                                               "A second file with .NOTICE.txt is created next to it")
    a = p.parse_args()
    kit = Kit.load(a.kit)
    core = kit.core
    role = a.role or "primary"
    roles = {x["role"]: x["asset"] for x in core.get("logos", [])}
    asset = next((x for x in kit.assets if x["id"] == roles.get(role)), None)
    if not asset and (a.role or a.export):
        p.error(f"This kit has no logo role {role!r}. Available: " + (", ".join(sorted(roles)) or "none"))
    exported = None
    if a.export:
        if kit.opaque:
            p.error("Uninterpreted module. Review the kit first.")
        suffix = Path(asset["path"]).suffix.lower()
        if not suffix or a.export.suffix.lower() != suffix:
            p.error("Use the original file extension")
        data = kit.logo(role)
        digest = hashlib.sha256(data).hexdigest()
        text, missing = accompany(kit, asset, a.export.name, digest)
        notice = a.export.with_name(a.export.name + ".NOTICE.txt")
        save([(notice, text.encode()), (a.export, data)])
        exported = {"notice": str(notice), "sha256": digest, "handoff": "incomplete" if missing else "review-required"}
        if missing:
            exported["missing"] = missing
    report = {"brand": kit.brand, "logo_roles": roles, "selected_asset": asset,
              "export": str(a.export) if a.export else None, "export_record": exported, "opaque": kit.opaque,
              "colors": {c["role"]: kit.color(c["role"]) for c in core.get("colors", [])},
              "fonts": {f["role"]: kit.font(f["role"]) for f in core.get("fonts", [])},
              "modules_to_review": [row["id"] for row in kit.extensions]}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

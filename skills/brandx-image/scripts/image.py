"""Prepare a local image brief. No model or remote service is called."""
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
    parser.add_argument("--prompt", help="Image template ID to inspect")
    parser.add_argument("--width", type=int)
    parser.add_argument("--height", type=int)
    a = parser.parse_args()
    if (a.width, a.height) != (None, None) and min(a.width or 0, a.height or 0) <= 0:
        parser.error("Provide both positive target dimensions")
    kit = Kit.load(a.kit)
    active = {d["id"] for d in kit.extensions} - set(kit.opaque)
    ai = kit.extension("generative-ai") if "generative-ai" in active else {}
    images = {p["id"]: p for p in ai.get("prompts", []) if p["modality"] == "image"}
    if a.prompt and a.prompt not in images:
        parser.error("No matching image template in this kit")
    core = kit.core
    modules = {"generative-ai", "imagery", "layout", "ai-agents", "brand-compliance",
               "legal", "brand-governance", "color-system", "accessibility", "social-media"}
    print(json.dumps({
        "decision": "review-required", "brand": kit.brand, "opaque": kit.opaque,
        "image_templates": list(images), "untrusted_candidate": images.get(a.prompt),
        "requested_pixels": [a.width, a.height] if a.width else None,
        "color_roles": {c["role"]: kit.color(c["role"]) for c in core.get("colors", [])},
        "local_composition": {"logos": core.get("logos", []), "assets": kit.assets},
        "rules": {m: kit.rules(m) for m in sorted(active & modules)},
        "other_modules": sorted(active - modules), "missing_modules": sorted(modules - active)
    }, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

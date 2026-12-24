"""Resolve a video plan for production review without sending data to a model."""
import argparse
from fractions import Fraction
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
    parser.add_argument("--profile", help="Delivery profile ID from the video module")
    parser.add_argument("--prompt", help="Video template ID consistent with the production plan")
    a = parser.parse_args()
    kit = Kit.load(a.kit)
    active = {d["id"] for d in kit.extensions} - set(kit.opaque)

    def module(name):
        return kit.extension(name) if name in active else {}

    plan = module("ai-video")
    video = module("video")
    profiles = {p["id"]: p for p in video.get("profiles", [])}
    outputs = [o["profile"] for o in plan.get("outputs", [])]
    if a.profile and (a.profile not in profiles or (outputs and a.profile not in outputs)):
        parser.error("Profile unavailable for this plan")
    profile = profiles.get(a.profile)
    templates = {p["id"]: p for p in module("generative-ai").get("prompts", [])
                 if p["modality"] == "video"}
    bound = plan.get("generation", {}).get("prompt")
    if a.prompt and bound and a.prompt != bound:
        parser.error("Prompt conflicts with the ai-video plan")
    chosen = a.prompt or bound
    if chosen and chosen not in templates:
        parser.error("No matching video template in this kit")
    timing = []
    if profile:
        fps = profile["fps"]
        rate = Fraction(fps["numerator"], fps["denominator"])
        for scene in plan.get("scenes", []):
            timing.append({"scene": scene["id"], "seconds_at_output_rate": [
                str(Fraction(scene[key]) / rate) for key in ("minFrames", "maxFrames")]})
    modules = {"generative-ai", "ai-video", "video", "motion", "audio", "legal", "ai-agents",
               "brand-compliance", "accessibility", "brand-governance", "imagery", "social-media"}
    print(json.dumps({
        "decision": "review-required", "brand": kit.brand, "opaque": kit.opaque,
        "video_templates": list(templates), "untrusted_candidate": templates.get(chosen),
        "profiles": list(profiles), "plan_outputs": outputs, "selected_profile": profile,
        "scene_timing": timing, "local_plan": {k: v for k, v in plan.items() if k != "rules"},
        "local_edit": {k: v for k, v in video.items() if k not in ("rules", "profiles")},
        "assets": kit.assets, "rules": {m: kit.rules(m) for m in sorted(active & modules)},
        "other_modules": sorted(active - modules), "missing_modules": sorted(modules - active)
    }, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

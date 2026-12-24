"""Build a channel-by-channel evidence matrix for a single brand and revision."""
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

CHANNELS = {
    "social": ["social-media", "layout", "imagery"],
    "video": ["video", "motion", "audio"],
    "web": ["digital-ui-ux", "layout", "typography"],
    "commerce": ["e-commerce", "imagery", "verbal-identity"],
    "print": ["print-packaging", "layout", "typography"],
    "retail": ["environmental-branding", "layout", "imagery"],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit")
    parser.add_argument("--channel", choices=CHANNELS, action="append", required=True)
    parser.add_argument("--ai", action="store_true")
    args = parser.parse_args()
    kit = Kit.load(args.kit)
    active = {x["id"] for x in kit.extensions} - set(kit.opaque)
    common = ["legal", "brand-governance", "brand-compliance", "accessibility"]
    if args.ai:
        common.extend(["generative-ai", "ai-agents"])
    rows = {}
    evidence = {}
    for channel in args.channel:
        modules = common + CHANNELS[channel]
        if channel == "video" and args.ai:
            modules.append("ai-video")
        rows[channel] = {"modules": modules, "gaps": sorted(set(modules) - active)}
        for name in modules:
            if name in active:
                evidence[name] = kit.rules(name)
    print(json.dumps({"brand": kit.brand, "channels": rows, "rules": evidence,
                      "opaque": kit.opaque, "decision": "review-required"}))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError,
            subprocess.SubprocessError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

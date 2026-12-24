"""Compare a local MP4 or MOV track to a BRANDX video delivery profile."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit")
    parser.add_argument("media", type=Path)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--frames", type=int)
    parser.add_argument("--audit", action="store_true", help="Decode every frame and check timing")
    parser.add_argument("--plan", type=Path, help="Local JSON contrast regions and audio limits")
    parser.add_argument("--html", type=Path, help="New offline HTML report with every frame")
    args = parser.parse_args()
    if args.html and args.html.suffix.lower() != ".html":
        parser.error("Use a new .html file")
    if (args.audit or args.plan or args.html) and not shutil.which("ffmpeg"):
        parser.error("Frame audit requires ffmpeg. Metadata-only mode remains available.")
    kit = Kit.load(args.kit)
    if "video" not in {x["id"] for x in kit.extensions} - set(kit.opaque):
        parser.error("Missing supported video module")
    profiles = kit.extension("video").get("profiles", [])
    profile = next((p for p in profiles if p["id"] == args.profile), None)
    if not profile or (args.frames is not None and args.frames <= 0):
        parser.error("Unknown profile or invalid frame target")
    path = args.media.resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in (".mp4", ".mov"):
        parser.error("Supply a local MP4 or MOV")
    if not shutil.which("ffprobe"):
        parser.error("ffprobe unavailable. No media checks completed.")
    cmd = ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov",
           "-show_entries", "stream=codec_type,width,height,avg_frame_rate,nb_frames,duration,color_primaries,color_transfer,color_space:stream_tags=language",
           "-of", "json", str(path)]
    probe = subprocess.run(cmd, capture_output=True, timeout=30, check=True)
    streams = json.loads(probe.stdout)["streams"]
    tracks = [s for s in streams if s["codec_type"] == "video"]
    if len(tracks) != 1:
        parser.error("Expected one video stream")
    video = tracks[0]
    fps = profile["fps"]
    expected = Fraction(fps["numerator"], fps["denominator"])
    checks = {k: video.get(k) == profile[k] for k in ("width", "height")}
    checks["average_fps"] = Fraction(video["avg_frame_rate"]) == expected
    if profile.get("primaries"):
        checks["primaries"] = video.get("color_primaries") == profile["primaries"]
    if args.frames:
        checks["declared_frames"] = video.get("nb_frames") == str(args.frames)
    if profile.get("captions") == "required":
        checks["embedded_subtitle_track"] = any(s["codec_type"] == "subtitle" for s in streams)
    result = {"brand": kit.brand, "profile": profile, "streams": streams, "checks": checks,
                      "opaque": kit.opaque, "decision": "review-required",
                      "unverified": ["visuals", "caption content and sidecars", "audio levels",
                                     "constant frame rate", "rights", "approvals"]}
    if args.audit or args.plan or args.html:
        try:
            from frames import audit
        except ImportError:
            print(json.dumps({"stage": "preflight", "error": "IncompleteInstallation",
                              "detail": "frames.py is missing. Restore the complete release.",
                              "media_checks": "not-completed"}), file=sys.stderr)
            raise SystemExit(3)
        audit(args, result, path, video, expected)
    print(json.dumps(result))
    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, RecursionError,
            subprocess.SubprocessError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        raise SystemExit(2)

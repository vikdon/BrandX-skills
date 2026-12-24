"""Compare a local MP4 or MOV track to a BRANDX video delivery profile."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re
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


# Names in the kit and in the output of ffprobe.
PRIMARIES = {"display-p3": "smpte432"}
DYNAMIC_RANGE = {"smpte2084": "hdr-pq", "arib-std-b67": "hdr-hlg", **dict.fromkeys(
    ("bt709", "bt470m", "bt470bg", "gamma22", "gamma28", "smpte170m", "smpte240m", "iec61966-2-1", "iec61966-2-4",
     "bt1361e", "bt2020-10", "bt2020-12"), "sdr")}
# MOV and MP4 store three-letter language codes, locales use two letters. Some languages have two codes.
LANGUAGES = {two: codes.split("/") for two, codes in (entry.split("=") for entry in (
    "ar=ara bg=bul bn=ben bs=bos ca=cat cs=cze/ces cy=wel/cym da=dan de=ger/deu el=gre/ell en=eng es=spa et=est "
    "eu=baq/eus fa=per/fas fi=fin fr=fre/fra ga=gle gl=glg he=heb hi=hin hr=hrv hu=hun hy=arm/hye id=ind is=ice/isl "
    "it=ita ja=jpn ka=geo/kat kk=kaz ko=kor lb=ltz lt=lit lv=lav mk=mac/mkd ms=may/msa mt=mlt nb=nob/nor nl=dut/nld "
    "nn=nno/nor no=nor/nob pl=pol pt=por ro=rum/ron ru=rus sk=slo/slk sl=slv sq=alb/sqi sr=srp sv=swe ta=tam th=tha "
    "tl=tgl/fil tr=tur uk=ukr ur=urd vi=vie zh=chi/zho").split())}


def speaks(stream, locale):
    language = locale.replace("_", "-").split("-")[0].lower()
    tag = (stream.get("tags") or {}).get("language", "").replace("_", "-").split("-")[0].lower()
    return tag in {language, *LANGUAGES.get(language, ())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit")
    parser.add_argument("media", type=Path)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--frames", type=int)
    parser.add_argument("--locale", help="Target locale of the captions, for example fr-FR")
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
    if args.locale is not None and not re.fullmatch(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})*", args.locale):
        parser.error("Use a locale such as fr-FR")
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
        checks["primaries"] = video.get("color_primaries") == PRIMARIES.get(profile["primaries"], profile["primaries"])
    unverified = []
    if profile.get("dynamicRange"):
        found = DYNAMIC_RANGE.get(video.get("color_transfer"))
        # Players show a file without a transfer function as SDR, so it can never pass as HDR.
        if found or profile["dynamicRange"] != "sdr":
            checks["dynamic_range"] = found == profile["dynamicRange"]
        else:
            unverified.append("dynamic range, because the file names no known transfer function")
    if args.frames:
        checks["declared_frames"] = video.get("nb_frames") == str(args.frames)
    subtitles = [s for s in streams if s["codec_type"] == "subtitle" and s.get("nb_frames") != "0"]
    if profile.get("captions") == "required":
        checks["embedded_subtitle_track"] = bool(subtitles)
    if args.locale and (subtitles or profile.get("captions") == "required"):
        checks["subtitle_language"] = any(speaks(s, args.locale) for s in subtitles)
        if "-" in args.locale.replace("_", "-"):
            unverified.append("regional variant of the captions, because the file names only a language")
    elif subtitles:
        unverified.append("caption language, because no --locale was given")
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
    result["unverified"].extend(unverified)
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

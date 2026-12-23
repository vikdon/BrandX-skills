"""Offline SDK bootstrap. Optional capabilities are separate from kit validity."""
import argparse
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

SDK = Path(__file__).resolve().with_name("sdk.zip")
DIGEST = "7b0469f3bfadc5313625f48abfaf36a051812b50bf52342779dfe723d2b0d3a4"
TOOLS = ("ffmpeg", "ffprobe", "fc-match")


def load():
    if sys.version_info < (3, 10):
        raise RuntimeError("Python 3.10+ required")
    if hashlib.sha256(SDK.read_bytes()).hexdigest() != DIGEST:
        raise RuntimeError("SDK checksum mismatch. Restore the complete release.")
    sys.path.insert(0, str(SDK))
    import brandx
    if brandx.__version__ != "1.0.0" or not brandx.__file__.startswith(str(SDK)):
        raise RuntimeError("Unexpected SDK origin. Use a fresh Python process.")
    kit = brandx.Kit
    sample = kit.create("probe", "Probe", "BRANDX", "2026-12-23")
    if kit.from_parts({"core.json": sample.part("core.json")}).brand["id"] != "probe":
        raise RuntimeError("SDK self-test failed")
    return kit


def credits(value):
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("Invalid credit amount")
    if not amount.is_finite() or amount < 0:
        raise argparse.ArgumentTypeError("Expected finite nonnegative credits")
    return amount


def check():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font", action="append", default=[])
    parser.add_argument("--require-tool", choices=TOOLS, action="append", default=[])
    parser.add_argument("--provider", choices=["available", "blocked", "unknown"], default="unknown")
    parser.add_argument("--balance", type=credits)
    parser.add_argument("--cost", type=credits)
    a = parser.parse_args(sys.argv[2:])
    tools = {name: bool(shutil.which(name)) for name in TOOLS}
    missing = sorted(set(k for k in a.require_tool if not tools[k]))
    fonts = {}
    for family in a.font:
        fonts[family] = "unknown"
        if tools["fc-match"]:
            try:
                match = subprocess.run(["fc-match", "-f", "%{family}", "--", family],
                                       capture_output=True, timeout=4, check=True, text=True)
                fonts[family] = ("matched" if family.casefold() in
                                 [v.strip().casefold() for v in match.stdout.split(",")] else "substitution")
            except (OSError, UnicodeError, subprocess.SubprocessError):
                pass
    credit = "unknown"
    if a.balance is not None and a.cost is not None:
        credit = "sufficient" if a.balance >= a.cost else "insufficient"
    blocked = a.provider == "blocked" or credit == "insufficient"
    print(json.dumps({"skills": "1.0.3", "python": sys.version.split()[0], "sdk": "1.0.0",
                      "source": "bundled", "sdk_sha256": DIGEST, "skill": SDK.parent.parent.name, "self_test": "passed", "kit_validation": "not-run",
                      "tools_on_path": tools, "missing_required": missing, "fonts": fonts,
                      "provider_reported": a.provider, "credits_reported": credit,
                      "generation": "blocked" if blocked else "review-required",
                      "approval": "not-assessed"}))
    raise SystemExit(3 if missing or blocked else 0)


try:
    Kit = load()
except Exception as error:
    print(json.dumps({"stage": "preflight", "error": type(error).__name__, "detail": str(error),
                      "kit_validation": "not-run"}), file=sys.stderr)
    raise SystemExit(3)

if sys.argv[1:2] == ["--preflight"]:
    check()

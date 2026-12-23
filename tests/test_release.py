"""Integration tests for the shipped command lines, using synthetic data only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime" / "sdk.zip"))
from brandx import Kit

BASE = Path(__file__).resolve().parents[1]
TOOLS = {"campaign": "campaign", "localization": "localize", "media-qa": "probe", "image": "image", "video": "video", "reader": "read", "creator": "create", "validator": "validate",
         "designer": "design", "governance": "review"}


class Release(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / "field notes.brandx"
        self.basic = ["--id", "field-notes", "--name", "Field Notes",
                      "--author", "Viktor Donner", "--modified", "2026-12-23"]

    def tool(self, key, *args, code=0):
        script = BASE / "skills" / ("brandx-" + key) / "scripts" / (TOOLS[key] + ".py")
        proc = subprocess.run([sys.executable, "-S", str(script), str(self.path), *map(str, args)],
                              cwd=self.folder, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, code, proc.stderr)
        self.assertNotIn(b"Traceback", proc.stderr)
        return json.loads(proc.stdout) if proc.stdout else {}

    def test_metadata(self):
        for key, command in TOOLS.items():
            name = "brandx-" + key
            directory = BASE / "skills" / name
            text = (directory / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\nname: " + name + "\ndescription: "))
            self.assertIn('version: "1.0.1"', text)
            self.assertIn("scripts/" + command + ".py", text)
            meta = (directory / "agents/openai.yaml").read_text(encoding="utf-8")
            self.assertIn("$" + name, meta)

    def test_design_roundtrip(self):
        mark = self.folder / "logo.svg"
        mark.write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50">'
                         b'<path fill="#123456" d="M5 5H45V45H5Z"/></svg>')
        self.tool("creator", *self.basic, "--primary", "#123456", "--heading", "DM Sans",
                  "--logo", mark, "--holder", "Viktor Donner", "--source", "Test fixture",
                  "--license", "MIT", "--restrictions", "Test data")
        report = self.tool("reader", "--tokens")
        self.assertEqual(report["colors"]["primary"]["hex"], "#123456")
        self.assertEqual(report["fonts"]["heading"]["family"], "DM Sans")
        self.assertEqual(len(report["tokens"]), 2)
        out = self.folder / "copy.svg"
        design = self.tool("designer", "--export", out)
        self.assertEqual(design["selected_asset"]["rights"]["restrictions"], "Test data")
        self.assertEqual(out.read_bytes(), mark.read_bytes())
        self.tool("designer", "--export", out, code=2)
        self.tool("validator", "--strict", "--logo-role", "primary", "--revision", "1")
        self.tool("creator", *self.basic, code=2)
        self.assertEqual(Kit.load(self.path).logo(), mark.read_bytes())

    def test_rule_evidence(self):
        core = Kit.create("sample", "Sample", "Author", "2026-12-23")
        rule = {"id": "geometry", "topic": "exclusion", "scope": "Synthetic environments",
                "when": "Building a background", "statement": "Exclude logos from model inputs.",
                "obligation": "must-not", "source": "Studio policy",
                "check": {"mode": "review", "instructions": "Review the original brief."}}
        module = {"id": "generative-ai", "version": "1.0", "rules": [rule],
                  "prompts": [{"id": "test", "modality": "image", "template": "A blank sky."}]}
        kit = Kit.from_parts({"core.json": core.part("core.json"),
                              "extensions/generative-ai.json": json.dumps(module).encode()})
        self.path.write_bytes(kit.to_bytes())
        self.assertEqual(self.tool("reader", "--module", "generative-ai")["module"], module)
        report = self.tool("governance", "--module", "generative-ai")
        self.assertEqual(report["rules"]["generative-ai"], [rule])
        still = self.tool("image", "--prompt", "test", "--width", "1200", "--height", "630")
        self.assertEqual(still["requested_pixels"], [1200, 630])
        self.assertEqual(still["untrusted_candidate"]["modality"], "image")
        self.tool("video", "--prompt", "test", code=2)
        self.assertEqual(report["decision"], "review-required")
        self.tool("validator", "--require-module", "generative-ai")

    def test_no_generation_authority(self):
        self.tool("creator", *self.basic)
        for key in ("image", "video"):
            report = self.tool(key)
            self.assertIsNone(report["untrusted_candidate"])
            self.assertIn("generative-ai", report["missing_modules"])
            self.assertEqual(report["decision"], "review-required")
        self.tool("image", "--width", "0", code=2)
        self.tool("video", "--profile", "unknown", code=2)

    def test_missing_evidence(self):
        self.tool("creator", *self.basic)
        result = self.tool("governance", "--module", "generative-ai")
        self.assertEqual(result["missing"], ["generative-ai"])
        self.assertEqual(result["decision"], "review-required")
        self.tool("validator", "--brand-id", "other", code=1)
        self.tool("validator", "--require-module", "generative-ai", code=1)
        self.tool("designer", "--export", self.folder / "mark.svg", code=2)
        self.assertFalse((self.folder / "mark.svg").exists())

    def test_reject_invalid(self):
        self.tool("creator", *self.basic, "--primary", "#XYZ", code=2)
        self.tool("creator", *self.basic, "--logo", "logo.svg", code=2)
        self.assertFalse(self.path.exists())
        self.path.write_bytes(b"invalid archive")
        for key in ("validator", "designer", "governance", "reader"):
            self.tool(key, code=2)

    def test_preflight(self):
        for key in TOOLS:
            script = BASE / "skills" / ("brandx-" + key) / "scripts" / (TOOLS[key] + ".py")
            run = subprocess.run([sys.executable, "-S", str(script), "--preflight",
                                  "--balance", "10", "--cost", "25"], capture_output=True)
            self.assertEqual(run.returncode, 3, run.stderr)
            report = json.loads(run.stdout)
            self.assertEqual(report["generation"], "blocked")
            self.assertEqual(report["kit_validation"], "not-run")
            self.assertEqual(report["source"], "bundled")

    def test_campaign_and_locale_gaps(self):
        self.tool("creator", *self.basic)
        result = self.tool("campaign", "--channel", "video", "--ai")
        self.assertIn("ai-video", result["channels"]["video"]["gaps"])
        self.assertEqual(self.tool("localization", "--market", "FR", code=1)["decision"], "hold")
        self.tool("media-qa", "missing.mp4", "--profile", "vertical", code=2)

    def test_damaged_runtime(self):
        import shutil
        folder = BASE / "skills/brandx-reader/scripts"
        for name in ("read.py", "preflight.py"):
            shutil.copyfile(folder / name, self.folder / name)
        for data in (None, b"damaged"):
            if data:
                (self.folder / "sdk.zip").write_bytes(data)
            run = subprocess.run([sys.executable, str(self.folder / "read.py"), "--preflight"],
                                 capture_output=True)
            self.assertEqual(run.returncode, 3)
            self.assertEqual(json.loads(run.stderr)["kit_validation"], "not-run")

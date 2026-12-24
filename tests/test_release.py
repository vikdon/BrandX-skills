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
            self.assertIn('version: "1.0.4"', text)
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

    def artwork(self, license, reference=None):
        """Save a kit with one logo, optionally with a reference document for its notice."""
        import hashlib
        mark = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50">'
                b'<path fill="#123456" d="M5 5H45V45H5Z"/></svg>')
        core = Kit.create("sample", "Sample", "Author", "2026-12-23").core
        rights = {"holder": "Test holder", "license": license}
        core["assets"] = [{"id": "logo", "path": "assets/logo.svg", "source": "Test source", "rights": rights}]
        core["logos"] = [{"role": "primary", "asset": "logo"}]
        parts = {"assets/logo.svg": mark}
        if reference is not None:
            core["assets"].append({"id": "reference", "path": "assets/reference.json", "source": "Test",
                                   "rights": {"holder": "Author", "license": "CC0-1.0"}})
            digest = hashlib.sha256(mark).hexdigest()
            parts["assets/reference.json"] = json.dumps(reference(digest)).encode()
        self.path.write_bytes(Kit.from_parts({**parts, "core.json": json.dumps(core).encode()}).to_bytes())
        return mark

    def test_notice_travels_with_logo(self):
        out, notice = self.folder / "mark.svg", self.folder / "mark.svg.NOTICE.txt"
        text = "MIT License\n\nPermission is hereby granted"
        named = "MIT. See the notice in assets/reference.json."
        mark = self.artwork(named, lambda digest: {"logo": {"notice": text, "sha256": digest, "credit": "Someone"}})
        record = self.tool("designer", "--export", out)["export_record"]
        self.assertEqual(record["handoff"], "review-required")
        self.assertEqual(out.read_bytes(), mark)
        written = notice.read_text(encoding="utf-8")
        for expected in (text, record["sha256"], "Sample (sample), revision 1", "Test holder", "Test source", "Someone"):
            self.assertIn(expected, written)
        # A file that exists already stays as it is, and nothing is created next to it.
        notice.unlink()
        self.tool("designer", "--export", out, code=2)
        self.assertFalse(notice.exists())
        out.unlink()
        for reference in (None, lambda digest: {"logo": {"notice": text, "sha256": "0" * 64}},
                          lambda digest: {"logo": {"sha256": digest}}):
            self.artwork(named, reference)
            self.tool("designer", "--export", out, code=2)
            self.assertFalse(out.exists() or notice.exists())

    def test_notice_without_license_text(self):
        for license, handoff in (("MIT", "incomplete"), ("CC0-1.0", "review-required")):
            out = self.folder / (handoff + ".svg")
            self.artwork(license)
            self.assertEqual(self.tool("designer", "--export", out)["export_record"]["handoff"], handoff)
            written = out.with_name(out.name + ".NOTICE.txt").read_text(encoding="utf-8")
            self.assertNotIn("Permission is hereby granted", written)
            self.assertEqual("Incomplete:" in written, handoff == "incomplete")

    def test_unknown_names(self):
        self.artwork("CC0-1.0")
        self.tool("designer", "--role", "primry", code=2)
        self.tool("reader", "--module", "motion", code=2)
        self.assertEqual(self.tool("designer", "--role", "primary")["selected_asset"]["id"], "logo")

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

    def market_kit(self, document, brand="sample", revision="3", references=None):
        core = Kit.create(brand, "Sample", "Author", "2026-12-23", revision).core
        parts, core["assets"] = {}, []
        for name, value in {"market-matrix": document, **(references or {})}.items():
            core["assets"].append({"id": name, "path": f"assets/{name}.json", "source": "Test",
                                   "rights": {"holder": "Author", "license": "CC0-1.0"}})
            parts[f"assets/{name}.json"] = json.dumps(value).encode()
        rule = {"topic": "restriction", "when": "always", "obligation": "must", "source": "Studio policy",
                "check": {"mode": "review", "instructions": "Read the record."}}
        rules = [{**rule, "id": "global", "scope": "All markets", "statement": "Never invent a claim."},
                 {**rule, "id": "gb", "scope": "GB exterior boards", "statement": "Internal boards only."},
                 {**rule, "id": "city", "scope": "Retail", "statement": "Respect the Bristol dates."}]
        parts["extensions/legal.json"] = json.dumps({"id": "legal", "version": "1.0", "rules": rules}).encode()
        parts["core.json"] = json.dumps(core).encode()
        self.path.write_bytes(Kit.from_parts(parts).to_bytes())

    def test_market_identity(self):
        matrix = {"markets": [{"market": "FR", "locale": "fr-FR", "dealer": {"city": "Lyon"}},
                              {"market": "GB", "locale": "en-GB", "dealer": {"city": "Bristol"}}]}
        link = {"routing": {"kitBrandId": "sample", "kitRevision": "3", "examples": [{"brandId": "other"}]},
                "handoff": {"inputs": {"brandId": "sample", "table": "assets/market-matrix.json"}}}
        self.market_kit(matrix, references=link)
        report = self.tool("localization", "--market", "FR", "--brand-id", "sample", "--revision", "3")
        self.assertEqual(report["record"]["locale"], "fr-FR")
        self.assertEqual((report["conflicts"], report["unconfirmed"]), ([], ["data sha256"]))
        self.tool("localization", "--market", "FR", "--data-sha256", report["data_sha256"])
        for args in (("--brand-id", "other"), ("--revision", "03"), ("--data-sha256", "0" * 64)):
            held = self.tool("localization", "--market", "FR", *args, code=1)
            self.assertEqual(held["reason"], "identity-conflict")
            self.assertNotIn("record", held)
        for changes in ({"brand": "neutral"}, {"revision": "4"}):
            self.market_kit(matrix, references=link, **changes)
            self.assertEqual(self.tool("localization", "--market", "FR", code=1)["reason"], "identity-conflict")
        self.market_kit({**matrix, "marque": "Other Motors"})
        self.assertEqual(self.tool("localization", "--market", "FR", code=1)["reason"], "identity-conflict")

    def test_market_rules(self):
        self.market_kit({"markets": [{"market": "FR", "locale": "fr-FR", "dealer": {"city": "Lyon"}},
                                     {"market": "GB", "locale": "en-GB", "dealer": {"city": "Bristol"}}]})
        report = self.tool("localization", "--market", "FR")
        self.assertEqual(len(report["rules"]["legal"]), 3)
        self.assertEqual(report["rule_scope"], {
            "general": ["legal#global"], "selected_market": [],
            "other_market": [{"rule": "legal#gb", "names": ["GB"]}],
            "undetermined": [{"rule": "legal#city", "names": ["GB"]}]})
        scope = self.tool("localization", "--market", "GB")["rule_scope"]
        self.assertEqual(scope["selected_market"], ["legal#gb", "legal#city"])
        self.assertEqual(scope["other_market"], [])

    def test_unsupported_market_data(self):
        for document, name in (({"markets": [{"locale": "fr-FR"}, {"locale": "ar-AE"}]}, "markets"),
                               ({"windows": [{"locale": "fr-FR", "currency": "EUR"}]}, "windows")):
            self.market_kit(document)
            report = self.tool("localization", "--market", "FR", code=1)
            self.assertEqual(report["reason"], "unsupported-format")
            self.assertEqual([(row["list"], row["missing"], row["supported"]) for row in report["market_data"]],
                             [(name, ["market"], False)])
            self.assertIn("manual review", report["detail"])

    def test_incomplete_installation(self):
        import shutil
        for key, command in TOOLS.items():
            shutil.copyfile(BASE / "skills" / ("brandx-" + key) / "scripts" / (command + ".py"),
                            self.folder / (command + ".py"))
            run = subprocess.run([sys.executable, "-S", command + ".py", "missing.brandx"],
                                 cwd=self.folder, capture_output=True)
            self.assertEqual(run.returncode, 3, key)
            report = json.loads(run.stderr)
            self.assertEqual((report["error"], report["kit_validation"]), ("IncompleteInstallation", "not-run"))
            self.assertNotIn(str(self.folder), run.stderr.decode())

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

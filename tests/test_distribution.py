"""Regression tests for the directory listing, icon references and release ZIPs."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from package import build, inventory, SKILLS


class Distribution(unittest.TestCase):
    def test_listing(self):
        manifest = json.loads((ROOT / "plugin.json").read_bytes())
        overlay = json.loads((ROOT / ".codex-plugin/plugin.json").read_bytes())
        self.assertEqual(manifest["$schema"], "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json")
        self.assertEqual(manifest["name"], "brandx-skills")
        self.assertEqual(manifest["version"], "1.0.3")
        self.assertFalse((ROOT / ".app.json").exists())
        for doc in (manifest, overlay):
            self.assertIsNone(doc.get("apps"))
            self.assertIsNone(doc["extensions"]["com.openai"].get("apps"))
        settings = manifest["extensions"]["com.openai"]
        ui = settings["interface"]
        self.assertEqual(ui, overlay["interface"])
        for key in ("name", "version", "author", "repository", "license"):
            self.assertEqual(manifest[key], overlay[key])
        self.assertEqual(ui["developerName"], "Viktor Donner")
        self.assertEqual(ui["displayName"], "BrandX")
        self.assertEqual(ui["category"], "Productivity")
        self.assertTrue(1 <= len(ui["shortDescription"]) <= 30)
        self.assertTrue(1 <= len(ui["longDescription"]) <= 4000)
        self.assertEqual(len(ui["defaultPrompt"]), 3)
        self.assertEqual(len({" ".join(p.split()) for p in ui["defaultPrompt"]}), 3)
        for prompt in ui["defaultPrompt"]:
            self.assertTrue(1 <= len(prompt.strip()) <= 128)
            self.assertNotRegex(prompt, r"[@\r\n]")
        for key, path in (("websiteURL", "chatgpt"), ("supportURL", "support"),
                          ("privacyPolicyURL", "privacy"), ("termsOfServiceURL", "terms")):
            self.assertEqual(ui[key], f"https://brandx.vikdon.com/{path}/")
        self.assertIs(settings["review"]["commerce"], False)
        self.assertEqual(settings["publication"]["countries"], [])
        self.assertIn("1.0.3", settings["publication"]["release_notes"])
        prompts = settings["review"]["prompts"]
        self.assertTrue(1 <= len(prompts) <= 20)
        self.assertTrue(all(0 < len(s.strip()) <= 4000 for s in prompts))

    def test_all_skill_icons(self):
        mark = (ROOT / "assets/brandx.png").read_bytes()
        self.assertEqual(mark[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(mark[16:24], bytes.fromhex("0000020000000200"))
        self.assertEqual(mark[25], 6)  # RGBA
        self.assertLessEqual(len(mark), 5 * 1024 * 1024)
        self.assertEqual(len(SKILLS), 10)
        for key in SKILLS:
            skill = ROOT / "skills" / ("brandx-" + key)
            lines = (skill / "agents/openai.yaml").read_text(encoding="utf-8").splitlines()
            for field in ("icon_small", "icon_large"):
                self.assertEqual(lines.count(f'  {field}: "./assets/brandx.png"'), 1)
            self.assertEqual((skill / "assets/brandx.png").read_bytes(), mark)

    def test_archive_layout_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            files = build(ROOT, out)
            self.assertEqual(len(files), 11)
            sums = (out / "SHA256SUMS.txt").read_text().splitlines()
            self.assertEqual(sums, [f"{sha256((out / f).read_bytes()).hexdigest()}  {f}" for f in files])
            with ZipFile(out / "brandx-skills-1.0.3.zip") as plugin:
                entries = plugin.namelist()
                self.assertIn("plugin.json", entries)
                self.assertIn(".codex-plugin/plugin.json", entries)
                self.assertEqual(len(entries), len(set(entries)))
                self.assertFalse(any(f.startswith(("tests/", "tools/", "runtime/", ".github/"))
                                     or ".app.json" in f or ".." in Path(f).parts for f in entries))
                mark = plugin.read("assets/brandx.png")
                for key in SKILLS:
                    skill = "brandx-" + key
                    with ZipFile(out / f"{skill}-1.0.3.zip") as standalone:
                        self.assertEqual(standalone.read(f"{skill}/assets/brandx.png"), mark)
                        for f in standalone.namelist():
                            self.assertTrue(f.startswith(skill + "/"))
                            if f.split("/", 1)[1] not in ("NOTICE.md", "LICENSE", "requirements.txt"):
                                self.assertEqual(standalone.read(f), plugin.read("skills/" + f))

    def test_broken_icon_stops_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "source"
            for name in ("plugin.json", "LICENSE", "requirements.txt", "NOTICE.md",
                         "assets", "runtime", "skills", ".codex-plugin"):
                if (ROOT / name).is_dir():
                    shutil.copytree(ROOT / name, clone / name)
                else:
                    clone.mkdir(exist_ok=True)
                    shutil.copyfile(ROOT / name, clone / name)
            icon = clone / "skills/brandx-reader/assets/brandx.png"
            icon.write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "Stale icon"):
                inventory(clone)
            icon.unlink()
            with self.assertRaisesRegex(ValueError, "Missing file"):
                inventory(clone)

# Changelog

## 1.0.4 — 2026-12-24

- Designer: write a notice file next to an exported logo, with source, rights, SHA-256 and the license text that has to stay with it. Stop if a referenced notice is missing or belongs to other artwork.
- Designer and reader: name the available logo roles or modules when the requested one does not exist.
- Localization: compare brand, revision and data with the task and with the references in the kit. Hold the adaptation if they differ.
- Localization: mark rules that name another market and describe market data in unsupported formats.
- Media QA: compare Display P3 correctly, check the dynamic range and compare the language of the subtitle track with `--locale`.
- Media QA: measure the contrast of each line of text separately.
- All skills: report an incomplete installation with exit code 3 instead of a traceback.

## 1.0.3 — 2026-12-23

- Rename the plugin to BrandX and retain the existing `brandx-skills` package ID and all ten skill IDs.
- Add the plugin website, support, privacy and terms URLs, publisher contact, review prompts and release notes.
- Declare no purchases and no country restrictions in the publication metadata.
- Package the original transparent mark with each skill and reference it at both icon sizes.
- Synchronize manifests, verify each archive and reject missing or inconsistent icon files.
- Keep the bundled BRANDX Python SDK at 1.0.0 and preserve the existing media checks.

## 1.0.2 — 2026-12-23

- Decode video frame by frame and report timing, repeated frames, near-black candidates and audio levels.
- Check fixed text regions against explicit contrast thresholds and export standalone HTML with frame thumbnails.
- Add a hash-bound Avenor R02 example and synthetic regression tests.
- Report the active skill and SDK digest, handle fractional credit estimates and guide agents away from stale copies.
- Clarify local compositing, lighting, market isolation, voice rights and approval evidence across all ten workflows.
- Use the original BRANDX mark in the plugin listing and composer.

## 1.0.1 — 2026-12-23

- Bundle the Python SDK, local schemas and portable dependencies for offline validation.
- Check every command before use and separate provider readiness from validation.
- Add cross-channel campaign planning, exact market selection and rendered video checks.
- Ship standalone skills and a complete ChatGPT plugin with SHA-256 checksums.

## 1.0.0 — 2026-12-23

Initial stable release by Viktor Donner.

- Inspect core identity, original assets, resolved design tokens and extension records.
- Build a new core kit with optional primary SVG, color and heading family.
- Prepare design handoffs, validate delivery requirements and collect rule evidence.
- Prepare separate still-image prompts and video shot plans with modality and profile checks.
- Build standalone skill archives with SHA-256 checksums.

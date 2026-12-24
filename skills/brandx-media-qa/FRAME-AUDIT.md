# Frame review

Use Python 3.10+ and local FFmpeg and ffprobe binaries with MOV, JPEG and ebur128 support. Keep the report and inputs private. The offline SDK needs no additional Python packages. Only use trusted local review plans. Video and reports are never sent to a service.

From this skill folder, select the profile declared in the kit and the target count in the brief.

```sh
python -S scripts/probe.py --preflight --require-tool ffprobe --require-tool ffmpeg
python -S scripts/probe.py kit.brandx master.mp4 --profile vertical --frames 375 --audit --html review.html
```

Add `--locale fr-FR` to compare the language of the subtitle track with the target locale. Add `--plan plan.json` for text and audio thresholds. Either --plan or --html implies --audit. Choose a new HTML filename. Basic mode without these flags still reads metadata only. The HTML embeds a thumbnail per frame and requires no network. Use short clips and allow temporary storage. The report includes the media hash, expectations and results. JSON on stdout includes per-frame presentation timestamps and measurements. Check exit status even if a report was written.

## Define the review plan

```json
{
  "max_lufs": -16,
  "max_dbtp": -1.5,
  "regions": [
    {"name":"Invitation","box":[170,710,910,940],"start":267,"end":375,
     "reference":350,"ink":"172031","minimum":4.5}
  ]
}
```

These example limits and coordinates refer to one edit. Use the actual kit, profile, edit and approved artwork. Bind a plan to a specific export with an optional lowercase sha256 field. The supplied avenor-r02.json is bound to the reviewed R02 master. For a different cut, create a fresh plan from the actual layers. Never reuse R02 geometry without checking it.

- Use zero-based [start, end) spans starting with the first visible frame, including fades. Identify an opaque reference in the same interval. Box coordinates are [left, top, right, bottom) in unrotated decoded pixels. Keep each box tightly around one fixed text layer with some background. If a box contains several lines, each line is measured separately and the results name its pixel rows, for example `Dealer rows 1050-1082`. Accents and dots can appear as their own rows. Avoid other objects in the same ink. Use one unique name per region. Sample each distinct burned-in subtitle separately.
- A mask selects reference pixels within 17 channel levels of the six-digit ink color. The script compares median linearized sRGB relative luminance inside the mask with a local ring 6–12 pixels away. The region fails if any of its lines is below the minimum. Ratios below minimum flag the frame once even when several labels fail. Inspect masks against the original. This estimate assumes SDR, static glyph positions and a consistent layout. It cannot certify moving text, gradients, HDR, font identity, hidden copy or every edge pixel. Unmapped frames have no measured contrast.
- Frame timing uses ffprobe timestamps with a two-microsecond tolerance against the profile rate. The decoder preserves frame order and checks counts. Repeated RGB frames and sampled near-black frames are review cues. A static end card can repeat intentionally. Verify rotated media, actual cuts, transitions, safe areas, shadows, lighting and overlays separately.
- Audio measurements use the first audio stream and FFmpeg ebur128 summary precision. Apply thresholds only where appropriate. Check pronunciation, synchronization, cue permissions, captions and transcript separately. A missing measurement fails a configured audio limit. Without limits the values are informational.
- Exit 0 means the configured automated checks passed. Exit 1 indicates discrepancies, 2 indicates invalid input or tool failure, and 3 indicates a preflight blocker. A completed audit cannot grant release approval. Keep evidence for model inputs, rights, kit revision and sign-off under one render ID.

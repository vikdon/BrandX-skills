"""Local decoded-frame QA. The caller supplies review regions and policy limits."""
import base64
from fractions import Fraction
import hashlib
from html import escape
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import tempfile

LINEAR = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
          for v in (i / 255 for i in range(256))]


def luminance(buf, i):
    return .2126 * LINEAR[buf[i]] + .7152 * LINEAR[buf[i+1]] + .0722 * LINEAR[buf[i+2]]


def contrast(buf, points):
    a, b = [median(luminance(buf, i) for i in group) for group in points]
    return (max(a, b) + .05) / (min(a, b) + .05)


def grow(pixels, width, rect, steps):
    """Extend a set of pixels inside the box, one pixel per step."""
    x, y, right, bottom = rect
    result = pixels.copy()
    edge = pixels
    for _ in range(steps):
        edge = {p+d for p in edge for d in (-1, 1, width, -width)
                if x <= (p+d) % width < right and y <= (p+d)//width < bottom} - result
        result.update(edge)
    return result


def text_lines(ink, width):
    """Split the ink of a region into lines of text, so that a weak line cannot hide behind the others.

    A line ends where the ink almost disappears between two denser parts. Splitting too often is
    harmless, because every part is measured. Specks join the part above them.
    """
    counts = {}
    for p in ink:
        counts[p//width] = counts.get(p//width, 0) + 1
    top = min(counts)
    rows = [counts.get(row, 0) for row in range(top, max(counts) + 1)]
    below = rows[:]
    for i in range(len(rows) - 2, -1, -1):
        below[i] = max(below[i], below[i+1])
    cuts, dense, i = [0], 0, 0
    while i < len(rows):
        if rows[i] < .25 * min(dense, below[i]):
            low = i
            while rows[low] < .25 * min(dense, below[low]):
                low += 1
            cuts.append(min(range(i, low), key=rows.__getitem__))
            dense, i = 0, low
        else:
            dense = max(dense, rows[i])
            i += 1
    parts = []
    for start, end in zip(cuts, [*cuts[1:], len(rows)]):
        amount = sum(rows[start:end])
        if parts and amount < 20:
            parts[-1][1] = end
        else:
            parts.append([start, end])
    return [{p for p in ink if start <= p//width - top < end} for start, end in parts]


def mask(buf, width, rect, color):
    """Return text and background pixels for each line of text in the box."""
    x, y, right, bottom = rect
    ink = bytes.fromhex(color.lstrip('#'))
    if len(ink) != 3:
        raise ValueError("Expected RRGGBB")
    r, g, b = ink
    fg = set()
    for row in range(y, bottom):
        for i in range(row * width + x, row * width + right):
            j = i * 3
            if abs(buf[j]-r) < 18 and abs(buf[j+1]-g) < 18 and abs(buf[j+2]-b) < 18:
                fg.add(i)
    if len(fg) < 10:
        raise ValueError("Insufficient text or background pixels in reference frame")
    near = grow(fg, width, rect, 5)
    result = []
    for line in text_lines(fg, width):
        ring = grow(line, width, rect, 12) - near
        if len(ring) < 10:
            raise ValueError("Insufficient text or background pixels in reference frame")
        rows = [p//width for p in line]
        result.append((min(rows), max(rows) + 1, [sorted(3*i for i in group) for group in (line, ring)]))
    return result


def run(cmd):
    try:
        return subprocess.run(cmd, check=True, capture_output=True, timeout=300)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or b'').decode('utf-8', errors='replace').strip()
        raise ValueError(f"{cmd[0]} failed ({exc.returncode}): {detail[-2000:]}") from None


def sync_options():
    """Preserve decoded frame order on modern and legacy FFmpeg builds."""
    help_result = run(['ffmpeg', '-hide_banner', '-h', 'full'])
    options = help_result.stdout + b'\n' + help_result.stderr
    if re.search(rb'(?m)^\s*-fps_mode\b', options):
        return ['-fps_mode', 'passthrough']
    if re.search(rb'(?m)^\s*-vsync\b', options):
        return ['-vsync', '0']
    raise ValueError("FFmpeg does not advertise fps_mode or vsync in its full help")


def regions(plan, count, w, h):
    items = plan.get('regions', [])
    if not isinstance(items, list):
        raise ValueError("Expected regions array")
    names = set()
    for item in items:
        name = item['name']
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("Use unique nonempty region names")
        names.add(name)
        x, y, right, bottom = item['box']
        a, b, ref = item['start'], item['end'], item['reference']
        if not (all(type(v) is int for v in (x, y, right, bottom, a, b, ref))
                and 0 <= x < right <= w and 0 <= y < bottom <= h
                and 0 <= a <= ref < b <= count and 1 <= item['minimum'] <= 21
                and isinstance(item['ink'], str)):
            raise ValueError("Invalid region bounds, reference, ink or threshold")
    return items


def report(path, result, folder):
    with path.open('x', encoding='utf-8') as out:
        out.write("""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BRANDX | Frame review</title><style>
body{margin:4%;font:16px/1.5 system-ui;background:#111720;color:#eef3f8}
h1{font-size:clamp(24px,4vw,48px)}h1 span,a{color:#ff915d}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}
article,details{padding:16px;background:#1e2835;border-radius:12px}
img{display:block;width:100%;height:265px;object-fit:contain;margin:12px 0}
pre{white-space:pre-wrap;overflow-wrap:anywhere} .flag{outline:2px solid #ff601f}
small{color:#c1d1e4}details{margin:20px 0}</style>
<h1><span>BRANDX</span> / Frame review</h1>""")
        out.write(escape(result['brand']['name']) + ' · ' + escape(result['profile']['id']))
        out.write('<p>Review required · No publication approval. Frame numbers start at zero.</p>')
        out.write('<p>Contrast uses median relative luminance inside fixed glyph masks and a surrounding ring, separately for each line of text. '
                  'Only listed regions and intervals were measured. Repeats and dark frames require context.</p>')
        audit = result['audit']
        out.write(f"<p>{audit['decoded']} frames · {len(audit['low_contrast'])} below contrast limits · "
                  f"{audit['repeats']} adjacent repeats</p>")
        out.write(' '.join(f'<a href="#f{i}">#{i}</a>' for i in audit['low_contrast']))
        summary = {**result, 'audit': {k:v for k,v in audit.items() if k != 'frames'}}
        out.write('<details open><summary>Measurements, settings and limits</summary><pre>' +
                  escape(json.dumps(summary, indent=2, ensure_ascii=False)) + '</pre></details><main>')
        for row in audit['frames']:
            n = row['index']
            data = base64.b64encode((folder / f'{n:06}.jpg').read_bytes()).decode()
            style = 'flag' if row['flags'] else ''
            out.write(f'<article id="f{n}" class="{style}"><b>#{n:03}</b> · {row["pts"]:.4f} s'
                      f'<img loading="lazy" alt="Frame {n}" src="data:image/jpeg;base64,{data}">')
            out.write(escape(', '.join(row['flags']) or 'No automated flags'))
            out.write('<br><small>' + escape(' · '.join(f'{k} {v:.2f}:1' for k,v in row['contrast'].items())
                                                or 'Contrast unmeasured') + '</small></article>')
        out.write('</main></html>')


def audit(args, result, path, video, fps):
    w, h = video['width'], video['height']
    if w*h > 16777216:
        raise ValueError("Frame exceeds the 16 MP audit limit")
    src = ['-v', 'error', '-protocol_whitelist', 'file', '-f', 'mov']
    info = json.loads(run(['ffprobe', *src, '-select_streams', 'v:0', '-show_entries',
                           'frame=best_effort_timestamp_time', '-of', 'json', str(path)]).stdout)
    pts = [Fraction(f['best_effort_timestamp_time']) for f in info['frames']]
    if not pts:
        raise ValueError("Missing video timestamps")
    plan = json.loads(args.plan.read_text(encoding='utf-8-sig')) if args.plan else {}
    if not isinstance(plan, dict):
        raise ValueError("Expected a JSON object")
    sha = hashlib.sha256()
    with path.open('rb') as file:
        for chunk in iter(lambda: file.read(1048576), b''):
            sha.update(chunk)
    if plan.get("sha256", sha.hexdigest()) != sha.hexdigest():
        raise ValueError("This review plan targets a different export")
    if args.plan and not any(k in plan for k in ("regions","max_lufs","max_dbtp")):
        raise ValueError("Empty review plan")
    if args.html and args.html.exists():
        raise ValueError("Choose a new report filename")
    items = regions(plan, len(pts), w, h)
    cmd = ['ffmpeg', '-nostdin', '-xerror', *src, '-noautorotate', '-i', str(path)]
    sync = sync_options()
    rgb = [*sync, '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-']
    points = {}
    for ref in sorted({i['reference'] for i in items}):
        buf = run([*cmd, '-vf', f'select=eq(n\\,{ref})', '-frames:v', '1', *rgb]).stdout
        if len(buf) != w*h*3:
            raise ValueError("Missing reference")
        for item in items:
            if item['reference'] == ref:
                lines = mask(buf, w, item['box'], item['ink'])
                points[item['name']] = [
                    (item['name'] if len(lines) == 1 else f"{item['name']} rows {top}-{end}", pixels)
                    for top, end, pixels in lines]
    checks = result['checks']
    rows, low, seen = [], [], set()
    previous = None
    repeats = 0
    with subprocess.Popen([*cmd, *rgb], stdout=subprocess.PIPE) as proc:
        try:
            for n, t in enumerate(pts):
                buf = proc.stdout.read(w*h*3)
                if len(buf) != w*h*3:
                    raise ValueError("Incomplete decode")
                digest = hashlib.sha256(buf).digest()
                flags, values = [], {}
                if digest == previous:
                    repeats += 1
                    flags.append('repeat')
                previous = digest
                seen.add(digest)
                if n and abs(t-pts[n-1]-1/fps) > Fraction(2, 1000000):
                    flags.append('cadence')
                if max(buf[::101]) <= 12:
                    flags.append('near-black sample')
                for item in items:
                    if item['start'] <= n < item['end']:
                        for key, pixels in points[item['name']]:
                            score = contrast(buf, pixels)
                            values[key] = round(score, 4)
                            if score < item['minimum']:
                                flags.append('low contrast: ' + key)
                if any(f.startswith('low contrast:') for f in flags):
                    low.append(n)
                rows.append(dict(index=n, pts=float(t), flags=flags, contrast=values))
            if proc.stdout.read(1) or proc.wait(timeout=30):
                raise ValueError("Frame count or decoder error")
        finally:
            if proc.poll() is None:
                proc.kill()
    checks['cadence'] = len(rows)>1 and not any('cadence' in r['flags'] for r in rows)
    if args.frames:
        checks['decoded_frames'] = len(rows) == args.frames
    if items:
        checks['configured_contrast'] = not low
    audio = {}
    if any(s['codec_type']=='audio' for s in result['streams']):
        log = run([*cmd, '-v', 'info', '-map', '0:a:0', '-af', 'ebur128=peak=true',
                   '-f', 'null', '-']).stderr.decode(errors='replace').split('Summary:')[-1]
        for key, pattern in [('lufs', r'I:\s+(-?[\d.]+) LUFS'), ('dbtp', r'Peak:\s+(-?[\d.]+) dB')]:
            match = re.search(pattern, log)
            if match:
                audio[key] = float(match[1])
    for key in ('lufs', 'dbtp'):
        if 'max_'+key in plan:
            checks['max_'+key] = key in audio and audio[key] <= plan['max_'+key]
    result['audit'] = dict(decoded=len(rows), unique_rgb=len(seen), repeats=repeats,
                           low_contrast=low, frames=rows, audio_first_stream=audio,
                           plan=plan, sha256=sha.hexdigest())
    result['unverified'] = ['unmapped or moving text', 'creative continuity', 'caption meaning',
                            'rights and approvals', 'display rotation and player overlays']
    if args.html:
        with tempfile.TemporaryDirectory() as temp:
            run([*cmd, '-vf', 'scale=216:-2', *sync, '-start_number', '0',
                 '-q:v', '5', str(Path(temp)/'%06d.jpg')])
            report(args.html, result, Path(temp))

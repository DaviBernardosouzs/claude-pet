"""Converte assets/src/*.svg (animacao por quadros em CSS) em assets/anim/*.json.

Cada JSON: {"w","h","ox","oy","duration_ms","frames":[[[x,y,w,h,"#rrggbb"],...]],"timeline":[[start_ms,frame],...]}
"""
import json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_VARS = {"--cm-color": "#DD775B", "--cm-ink": "#000000"}

def color(v):
    m = re.match(r"var\((--[\w-]+),\s*(#[0-9A-Fa-f]{6})\)", v)
    return m.group(2) if m else v

def parse(svg: str):
    vb = [float(n) for n in re.search(r'viewBox="([^"]+)"', svg).group(1).split()]
    frames = {}
    for idx, body in re.findall(r'<g class="cm-frame cm-frame-(\d+)"[^>]*>(.*?)</g>', svg, re.S):
        rects = []
        for tag in re.findall(r"<rect([^>]*)/?>", body):
            a = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
            rects.append([float(a["x"]), float(a["y"]), float(a["width"]), float(a["height"]), color(a.get("fill", "#000000"))])
        frames[int(idx)] = rects
    dur = float(re.search(r"calc\(([\d.]+)s \*", svg).group(1)) * 1000
    kfs = {}
    for m in re.finditer(r"@keyframes cm-[\w-]+-(\d+) \{(.*?)\n", svg):
        pts = [(float(p), float(o)) for p, o in re.findall(r"([\d.]+)% \{ opacity: ([\d.]+); \}", m.group(2))]
        kfs[int(m.group(1))] = pts
    return vb, frames, dur, kfs

def opacity_at(pts, p):
    cur = 0.0
    for pp, o in pts:
        if pp <= p + 1e-9:
            cur = o
    return cur

def timeline(frames, kfs, dur):
    marks = sorted({0.0} | {pp for pts in kfs.values() for pp, _ in pts if pp < 100})
    out = []
    for p in marks:
        vis = [i for i in frames if opacity_at(kfs.get(i, [(0, 1 if i == 0 else 0)]), p) > 0.5]
        f = vis[0] if vis else (out[-1][1] if out else 0)
        if not out or out[-1][1] != f:
            out.append([round(p / 100 * dur), f])
    return out

def main():
    dst = ROOT / "assets" / "anim"; dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in sorted((ROOT / "assets" / "src").glob("*.svg")):
        vb, frames, dur, kfs = parse(f.read_text())
        order = sorted(frames)
        remap = {old: i for i, old in enumerate(order)}
        data = {"w": vb[2], "h": vb[3], "ox": vb[0], "oy": vb[1], "duration_ms": round(dur),
                "frames": [frames[o] for o in order],
                "timeline": [[t, remap[fr]] for t, fr in timeline(frames, kfs, dur)]}
        (dst / f"{f.stem}.json").write_text(json.dumps(data, separators=(",", ":")))
        n += 1
    print(f"{n} animacoes")

if __name__ == "__main__":
    main()

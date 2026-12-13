"""Traça uma imagem de pixel art (JPG/PNG ampliada) para uma grade de pixels limpa.

uso: python tools/trace.py ref.jpg saida.json [--unit U] [--colors N]
Detecta o tamanho do pixel original e o deslocamento pela alinhamento das bordas,
amostra uma cor por célula, troca branco por transparente e junta cores parecidas.
"""
import json, sys
from PySide6.QtGui import QImage

def load(path):
    im = QImage(path).convertToFormat(QImage.Format.Format_RGB32)
    W, H = im.width(), im.height()
    px = [[(0, 0, 0)] * W for _ in range(H)]
    for y in range(H):
        for x in range(W):
            c = im.pixelColor(x, y)
            px[y][x] = (c.red(), c.green(), c.blue())
    return px, W, H

def grad(px, W, H, axis):
    n = W if axis == 0 else H
    g = [0.0] * n
    for i in range(1, n):
        s = 0
        rng = range(0, H, 2) if axis == 0 else range(0, W, 2)
        for j in rng:
            a, b = (px[j][i], px[j][i - 1]) if axis == 0 else (px[i][j], px[i - 1][j])
            s += abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])
        g[i] = s
    return g

def fit(g, lo=4.0, hi=20.0):
    best = (-1, 0, 0)
    n = len(g)
    u = lo
    while u <= hi:
        for off in [o * u / 12 for o in range(12)]:
            k = 0; s = 0.0
            while True:
                x = int(round(off + k * u))
                if x >= n: break
                s += g[x] + (g[x + 1] if x + 1 < n else 0) * 0.3 + g[x - 1] * 0.3
                k += 1
            sc = s / k  # media por linha de grade
            if sc > best[0] * 1.0001:
                best = (sc, u, off)
        u += 0.05
    return best

def main():
    path, out = sys.argv[1], sys.argv[2]
    ncol = int(sys.argv[sys.argv.index("--colors") + 1]) if "--colors" in sys.argv else 8
    px, W, H = load(path)
    if "--unit" in sys.argv:
        ux = uy = float(sys.argv[sys.argv.index("--unit") + 1]); ox = oy = 0.0
        # so alinha deslocamento
        gx, gy = grad(px, W, H, 0), grad(px, W, H, 1)
        ox = max(range(int(ux)), key=lambda o: sum(gx[int(round(o + k * ux))] for k in range(int((W - o) / ux) - 1)))
        oy = max(range(int(uy)), key=lambda o: sum(gy[int(round(o + k * uy))] for k in range(int((H - o) / uy) - 1)))
    else:
        _, ux, ox = fit(grad(px, W, H, 0)); _, uy, oy = fit(grad(px, W, H, 1))
    print(f"unit x={ux:.2f} y={uy:.2f} off=({ox:.1f},{oy:.1f})")
    cols = int((W - ox) / ux); rows = int((H - oy) / uy)
    cells = []
    for r in range(rows):
        row = []
        for c in range(cols):
            x0 = int(ox + c * ux + ux * 0.25); x1 = int(ox + (c + 1) * ux - ux * 0.25)
            y0 = int(oy + r * uy + uy * 0.25); y1 = int(oy + (r + 1) * uy - uy * 0.25)
            vals = [px[y][x] for y in range(max(y0, 0), min(max(y1, y0 + 1), H)) for x in range(max(x0, 0), min(max(x1, x0 + 1), W))]
            if not vals:
                row.append(None); continue
            m = tuple(sorted(v[i] for v in vals)[len(vals) // 2] for i in range(3))
            row.append(None if min(m) > 232 else m)
        cells.append(row)
    # paleta: juntar cores parecidas, manter as mais frequentes
    from collections import Counter
    cnt = Counter(c for row in cells for c in row if c)
    pal = []
    for c, _ in cnt.most_common():
        if all(sum(abs(c[i] - p[i]) for i in range(3)) > 70 for p in pal):
            pal.append(c)
        if len(pal) >= ncol: break
    def snap(c):
        return min(range(len(pal)), key=lambda i: sum(abs(c[k] - pal[i][k]) for k in range(3)))
    grid = [[None if c is None else snap(c) for c in row] for row in cells]
    # recorta a caixa util
    used = [(r, c) for r, row in enumerate(grid) for c, v in enumerate(row) if v is not None]
    r0 = min(r for r, _ in used); r1 = max(r for r, _ in used); c0 = min(c for _, c in used); c1 = max(c for _, c in used)
    grid = [row[c0:c1 + 1] for row in grid[r0:r1 + 1]]
    hexpal = ["#%02X%02X%02X" % p for p in pal]
    json.dump({"palette": hexpal, "grid": grid}, open(out, "w"))
    print("grade", len(grid[0]), "x", len(grid), "paleta", hexpal)
    chars = " " + "0123456789abcdef"
    for row in grid:
        print("".join(chars[0 if v is None else v + 1] for v in row))

if __name__ == "__main__":
    main()

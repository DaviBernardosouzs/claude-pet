"""Gera assets/anim/*.json: o mascote redesenhado a partir das referencias (sem contorno preto).

Coordenadas em 'celulas' de pixel. Canvas fixo W x H; o chao e a borda de baixo.
Poses: corpo em pe (ref1), pensando com balao (ref1), digitando no notebook (ref2),
deitado sob o livro (ref3). Animacoes sao montadas de forma procedural.
"""
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
W, H = 32, 38
C = {"O": "#FB815A", "D": "#DB5D2F", "L": "#F8BD9D", "K": "#0A0A0A", "W": "#FFFDF5",
     "G": "#26242B", "g": "#47454B", "w": "#E6E5EA", "Y": "#FEF3DF", "B": "#F4D7AF",
     "b": "#D98531", "S": "#8F4A1A",
     "h": "#FF9A7C", "s": "#EE6F47", "P": "#FF6F83", "M": "#A63D1F",   # brilho, sombra do corpo, bochecha, boca
     "X": "#4A000000", "x": "#2A000000"}                              # sombra no chao (ARGB)
BX, BY = 4, 20      # canto do corpo em pe
BW, BH = 17, 13

def blank():
    return {}

def put(g, r, c, k):
    if 0 <= r < H and 0 <= c < W:
        g[(r, c)] = k

def rect(g, r0, c0, h, w, k):
    for r in range(r0, r0 + h):
        for c in range(c0, c0 + w):
            put(g, r, c, k)

def shadow(g, c0=BX + 1, c1=BX + BW - 2):
    """Sombra suave no chao, em duas camadas (nao depende de dy: fica no chao quando ele pula)."""
    for c in range(c0, c1 + 1):
        g.setdefault((H - 2, c), "X")
    for c in range(c0 + 2, c1 - 1):
        g.setdefault((H - 1, c), "x")
    for c in (c0 - 1, c1 + 1):
        g.setdefault((H - 2, c), "x")

# ---------- personagem em pe (ref1)
LEGS = [(1, 2), (4, 5), (12, 13), (15, 16)]   # colunas relativas ao corpo (inicio, fim)

def standing(dy=0, dx=0, eyes="open", eye_shift=0, arm_l=0, arm_r=0, lift=(0, 0, 0, 0), patch=False):
    g = blank()
    rect(g, BY + dy, BX + dx, BH, BW, "O")
    rect(g, BY + 7 + dy + arm_l, BX - 3 + dx, 3, 3, "O")           # braco esquerdo
    rect(g, BY + 7 + dy + arm_r, BX + BW + dx, 3, 3, "O")          # braco direito
    # volume em pixel art: cantos arredondados, brilho no topo, sombra embaixo e a direita
    for r, c in ((0, 0), (0, BW - 1), (BH - 1, 0), (BH - 1, BW - 1)):
        g.pop((BY + r + dy, BX + c + dx), None)
    for c in range(1, BW - 1):
        put(g, BY + dy, BX + c + dx, "h")
        put(g, BY + BH - 1 + dy, BX + c + dx, "s")
    for r in range(1, BH - 1):
        put(g, BY + r + dy, BX + BW - 1 + dx, "s")
    put(g, BY + 1 + dy, BX + 1 + dx, "h")
    for aa in (arm_l, arm_r):
        pass
    rect(g, BY + 9 + dy + arm_l, BX - 3 + dx, 1, 3, "s"); rect(g, BY + 9 + dy + arm_r, BX + BW + dx, 1, 3, "s")
    if eyes == "open":
        rect(g, BY + 7 + dy, BX + 1 + dx, 1, 2, "P"); rect(g, BY + 7 + dy, BX + BW - 3 + dx, 1, 2, "P")   # bochechas
        put(g, BY + 7 + dy, BX + 7 + dx, "M"); put(g, BY + 8 + dy, BX + 8 + dx, "M"); put(g, BY + 7 + dy, BX + 9 + dx, "M")  # sorriso
    if patch:  # detalhe mais escuro da ref1 (mao/lapis), canto inferior direito
        for i, (r, c) in enumerate([(8, 13), (9, 14), (10, 14), (11, 15), (12, 15), (9, 15)]):
            put(g, BY + r + dy, BX + c + dx, "D")
    if eyes == "open":
        for c in (3 + eye_shift, 13 + eye_shift):
            rect(g, BY + 3 + dy, BX + c + dx, 3, 1, "K")
    elif eyes == "half":
        for c in (3 + eye_shift, 13 + eye_shift):
            rect(g, BY + 4 + dy, BX + c + dx, 1, 1, "K")
    for i, (a, b) in enumerate(LEGS):
        h = 3 - lift[i]
        hh = h - dy if dy > 0 else h
        rect(g, BY + BH + dy, BX + a + dx, hh, b - a + 1, "O")
        rect(g, BY + BH + dy + hh - 1, BX + a + dx, 1, b - a + 1, "s")
    shadow(g)
    return g

# ---------- balao de pensamento (traçado da ref1)
def bubble(n_dots=3):
    tr = json.load(open(ROOT / "assets" / "trace" / "ref1.json"))
    grid = tr["grid"]
    pal = tr["palette"]
    g = blank()
    off_c = BX - 3 + 0   # corpo da ref1 comeca na coluna 3 da grade tracada
    dots = []
    for r in range(0, 19):
        row = grid[r]
        cols = [c for c in range(15, len(row)) if row[c] is not None]
        if not cols:
            continue
        for c in range(min(cols), max(cols) + 1):
            v = row[c]
            if v is None:
                put(g, r, c + off_c, "W")                  # miolo branco
            elif pal[v] == pal[1] or v == 1:
                put(g, r, c + off_c, "K")
            elif v == 0:
                dots.append((r, c + off_c))
                put(g, r, c + off_c, "W")
            else:
                put(g, r, c + off_c, "K")
    # grupos de pontos laranja dentro do balao
    dots.sort()
    for i, (r, c) in enumerate(dots):
        pass
    return g, dots

def merge(*gs):
    out = {}
    for g in gs:
        out.update(g)
    return out

# ---------- digitando (ref2)
def typing(hand=0, blink=False):
    g = blank()
    top = 21
    rect(g, top, 5, 12, 17, "O")                                   # corpo
    rect(g, top + 6, 2, 3, 3, "O"); rect(g, top + 6, 22, 3, 3, "O")  # bracos
    if not blink:
        rect(g, top + 3, 8, 3, 1, "K"); rect(g, top + 3, 18, 3, 1, "K")
    rect(g, top + 12, 21, 3, 2, "O")                               # perna que aparece a direita
    for c in range(6, 21):
        put(g, top, c, "h"); put(g, top + 11, c, "s")
    for r in range(1, 11):
        put(g, top + r, 21, "s")
    rect(g, top + 6, 7, 1, 2, "P"); rect(g, top + 6, 17, 1, 2, "P")   # bochechas
    shadow(g, 4, 24)
    # notebook: tela inclinada (parte de tras) + base
    for i, r in enumerate(range(27, 33)):
        rect(g, r, 2 + (r - 27) // 2, 1, 13 - (r - 27) // 2, "G")
    put(g, 29, 6, "w"); put(g, 29, 7, "w"); put(g, 30, 7, "w"); put(g, 30, 8, "w"); put(g, 31, 8, "w")  # simbolo na tela
    for r in range(33, 36):
        rect(g, r, 4 + (r - 33) * 2, 1, 14, "g")                   # base/teclado
    rect(g, 31 + hand, 18, 2, 5, "O")                              # mao digitando
    rect(g, 33 + hand, 18, 1, 5, "D")
    return g

# ---------- deitado sob o livro (ref3)
def lying(breath=0, eyes="closed", z=0):
    g = blank()
    rect(g, 29, 5, 6, 22, "O")                                     # corpo
    rect(g, 29, 23, 6, 4, "D")                                     # lado sombreado
    rect(g, 35, 7, 1, 20, "D")                                     # base
    rect(g, 33, 2, 2, 3, "O"); rect(g, 34, 3, 2, 3, "D")           # pata esq
    rect(g, 32, 27, 2, 3, "O"); rect(g, 33, 26, 2, 3, "D")         # pata dir
    rect(g, 34, 8, 2, 3, "D"); rect(g, 34, 22, 2, 3, "D")          # pezinhos
    if eyes == "closed":
        rect(g, 31, 8, 1, 3, "K"); rect(g, 31, 17, 1, 3, "K")
    else:
        rect(g, 30, 9, 2, 2, "K"); rect(g, 30, 18, 2, 2, "K")
    shadow(g, 3, 27)
    t = 29 - breath
    rect(g, t - 4, 7, 4, 10, "B")                                  # pagina esq
    rect(g, t - 5, 16, 5, 11, "Y")                                 # pagina dir
    rect(g, t - 3, 5, 2, 3, "B"); rect(g, t - 3, 26, 2, 2, "Y")
    rect(g, t, 5, 1, 23, "b")                                      # borda/capa
    rect(g, t - 4, 15, 4, 2, "S")                                  # lombada
    rect(g, t + 1, 6, 1, 21, "S")
    for i in range(z):
        r = 14 - i * 4
        c = 24 + i * 2
        for rr, cc in [(r, c), (r, c + 1), (r + 1, c + 1), (r + 2, c), (r + 2, c + 1)]:
            put(g, rr, cc, "L")
    return g

# ---------- exporta
def to_rects(g):
    rects = []
    for r in range(H):
        c = 0
        while c < W:
            k = g.get((r, c))
            if not k:
                c += 1; continue
            c2 = c
            while g.get((r, c2 + 1)) == k:
                c2 += 1
            rects.append([c, r, c2 - c + 1, 1, C[k]])
            c = c2 + 1
    # junta linhas iguais empilhadas
    rects.sort(key=lambda t: (t[0], t[2], t[4], t[1]))
    merged = []
    for x, y, w, h, col in rects:
        if merged and merged[-1][0] == x and merged[-1][2] == w and merged[-1][4] == col and merged[-1][1] + merged[-1][3] == y:
            merged[-1][3] += h
        else:
            merged.append([x, y, w, h, col])
    return merged

def save(name, seq):
    """seq = [(duracao_ms, grade), ...]"""
    frames, timeline, t = [], [], 0
    for ms, g in seq:
        timeline.append([t, len(frames)])
        frames.append(to_rects(g))
        t += ms
    (ROOT / "assets" / "anim" / f"{name}.json").write_text(json.dumps(
        {"w": W, "h": H, "ox": 0, "oy": 0, "duration_ms": t, "frames": frames, "timeline": timeline}, separators=(",", ":")))

def main():
    out = ROOT / "assets" / "anim"
    for f in out.glob("*.json"):
        f.unlink()
    S = standing
    save("idle", [(2600, S()), (140, S(eyes="half")), (90, S(eyes="none")), (140, S(eyes="half")), (1500, S())])
    save("idle-breathe", [(900, S()), (900, S(arm_l=-1, arm_r=-1)), (900, S()), (900, S(arm_l=1, arm_r=1))])
    save("idle-look-around", [(1200, S()), (900, S(eye_shift=-1)), (500, S()), (900, S(eye_shift=1)), (700, S())])
    save("walking", [(140, S(lift=(1, 0, 0, 1), dy=0)), (110, S()), (140, S(lift=(0, 1, 1, 0))), (110, S())])
    save("greeting", [(160, S()), (140, S(dy=-2, arm_l=-2, arm_r=-2)), (140, S(dy=-3, arm_l=-3, arm_r=-3)), (140, S(dy=-2, arm_l=-2, arm_r=-2)), (160, S()), (1800, S(arm_r=-3))])
    save("waiting-for-you", [(700, S(arm_r=-3)), (400, S(arm_r=-4)), (700, S(arm_r=-3)), (400, S(arm_r=-2))])
    save("done", [(160, S()), (140, S(dy=-2, arm_l=-3, arm_r=-3)), (200, S(dy=-3, arm_l=-4, arm_r=-4)), (140, S(dy=-2, arm_l=-3, arm_r=-3)), (500, S(arm_l=-3, arm_r=-3))])
    save("error", [(90, S(dx=-1, eyes="half")), (90, S(dx=1, eyes="half"))] * 4 + [(900, S(eyes="half"))])
    bub, dots = bubble()
    blocks = [[(3, 21), (3, 22), (4, 21), (4, 22)], [(5, 24), (5, 25), (6, 24), (6, 25)], [(6, 22)]]
    def think(n):
        g = dict(bub)
        for r, c in [cell for b in blocks[:max(n, 0)] for cell in b]:
            g[(r, c)] = "O"
        return merge(S(eyes="open", eye_shift=0), g)
    save("thinking", [(450, think(1)), (450, think(2)), (450, think(3)), (450, think(0))])
    save("typing", [(160, typing(0)), (160, typing(1)), (160, typing(0)), (160, typing(1)), (160, typing(0)), (130, typing(1, True))])
    save("reading", [(1600, lying(0, "closed")), (1600, lying(1, "closed"))])
    save("asleep", [(1400, lying(0, "closed", 1)), (1400, lying(1, "closed", 2)), (1400, lying(0, "closed", 3)), (1400, lying(1, "closed", 1))])
    print(len(list(out.glob("*.json"))), "animacoes")

if __name__ == "__main__":
    main()

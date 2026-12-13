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
     "X": "#4A000000", "x": "#2A000000",
     "N": "#2F4F94", "n": "#1F3770", "C": "#F6E4C4", "R": "#5A3A25", "J": "#F5C542",      # chapeu de mago, varinha, brilho
     "V": "#7B8FC4", "v": "#5E72A8", "E": "#4A2E1E",                                         # gorro de dormir, cafe
     "U": "#3F63A8", "u": "#2B4A85",
     "Z": "#FF6F9C", "A": "#8EC9F2", "F": "#E5484D", "y": "#F5C542", "m": "#5FB3A5", "k": "#B49FCC",   # coracao, suor, alerta, confete
     "Q": "#7A6C64", "q": "#2B2724", "T": "#9A8C82", "r": "#5E5954"}                                        # chapeu de detetive, lupa                                                         # paraquedas                              # sombra no chao (ARGB)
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

ACC = "none"     # acessorio atual (mudado pelo loop principal)
OUT = None

def line(g, r0, c0, r1, c1, k):
    dr, dc = abs(r1 - r0), abs(c1 - c0); sr = 1 if r0 < r1 else -1; sc = 1 if c0 < c1 else -1
    err = dc - dr
    while True:
        put(g, r0, c0, k)
        if (r0, c0) == (r1, c1): break
        e2 = 2 * err
        if e2 > -dr: err -= dr; c0 += sc
        if e2 < dc: err += dc; r0 += sr

def accessory(g, r0, c0, arm_l=0, arm_r=0, mug=True):
    """Desenha o acessorio escolhido por cima do corpo cujo canto superior esquerdo e (r0, c0)."""
    P = lambda r, c, k: put(g, r0 + r, c0 + c, k)
    R = lambda r, c, h, w, k: rect(g, r0 + r, c0 + c, h, w, k)
    if ACC == "wizard":
        R(-1, -2, 2, 21, "N"); R(0, -2, 1, 21, "n")                       # aba larga
        R(-2, 3, 1, 11, "N"); R(-3, 4, 1, 9, "C"); R(-4, 4, 1, 9, "N")    # base do cone com faixa clara
        R(-5, 5, 1, 7, "N"); R(-6, 5, 1, 6, "N"); R(-7, 6, 1, 4, "N"); R(-8, 6, 1, 3, "N")
        P(-9, 5, "N"); P(-9, 6, "N"); P(-10, 4, "n")                       # ponta torta
        for r in range(-8, -1): P(r, 4 if r > -5 else 5, "n")
        # varinha na mao direita, com brilho
        ar = 7 + arm_r
        for i, (rr, cc) in enumerate([(ar - 1, 18), (ar - 2, 19), (ar - 3, 19), (ar - 4, 20), (ar - 5, 21)]): P(rr, cc, "R")
        for rr, cc in [(ar - 7, 22), (ar - 6, 21), (ar - 6, 22), (ar - 6, 23), (ar - 5, 22)]: P(rr, cc, "J")
        P(ar - 8, 24, "J"); P(ar - 5, 25, "J"); P(ar - 7, 20, "J")
    elif ACC == "nightcap":
        R(-1, 1, 1, 14, "C")                                               # barra clara
        R(-2, 2, 1, 13, "V"); R(-3, 4, 1, 12, "V"); R(-4, 8, 1, 9, "V"); R(-5, 12, 1, 6, "V")
        R(-1, 14, 1, 3, "v"); P(-2, 17, "v"); P(-3, 17, "v"); P(-3, 18, "v"); P(-4, 18, "v")
        P(-2, 4, "v"); P(-3, 6, "v")
        R(-5, 17, 2, 2, "W"); P(-6, 17, "C")                               # pompom
    elif ACC == "coffee" and mug:
        al = 7 + arm_l
        R(al - 3, -3, 6, 5, "C"); R(al - 3, -3, 1, 5, "E"); R(al - 2, -2, 1, 3, "E")   # caneca com cafe
        R(al - 3, -4, 1, 1, "C"); P(al - 1, -4, "C"); P(al, -4, "C")                    # alca
        P(al - 5, -2, "L"); P(al - 6, -1, "C"); P(al - 5, 0, "L")                        # vapor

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
    if patch:  # detalhe mais escuro da ref1 (mao/lapis), canto inferior direito
        for i, (r, c) in enumerate([(8, 13), (9, 14), (10, 14), (11, 15), (12, 15), (9, 15)]):
            put(g, BY + r + dy, BX + c + dx, "D")
    if eyes == "open":
        for c in (3 + eye_shift, 13 + eye_shift):
            rect(g, BY + 3 + dy, BX + c + dx, 3, 1, "K")
    elif eyes == "happy":      # ^ ^
        for c0_ in (2, 12):
            put(g, BY + 4 + dy, BX + c0_ + dx, "K"); put(g, BY + 3 + dy, BX + c0_ + 1 + dx, "K"); put(g, BY + 4 + dy, BX + c0_ + 2 + dx, "K")
    elif eyes == "sad":        # >  <
        for c0_, a_, b_ in ((3, 3, 4), (13, 13, 12)):
            put(g, BY + 3 + dy, BX + a_ + dx, "K"); put(g, BY + 4 + dy, BX + b_ + dx, "K"); put(g, BY + 5 + dy, BX + a_ + dx, "K")
    elif eyes == "half":
        for c in (3 + eye_shift, 13 + eye_shift):
            rect(g, BY + 4 + dy, BX + c + dx, 1, 1, "K")
    for i, (a, b) in enumerate(LEGS):
        h = 3 - lift[i]
        hh = h - dy if dy > 0 else h
        rect(g, BY + BH + dy, BX + a + dx, hh, b - a + 1, "O")
        rect(g, BY + BH + dy + hh - 1, BX + a + dx, 1, b - a + 1, "s")
    accessory(g, BY + dy, BX + dx, arm_l, arm_r)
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
    accessory(g, top, 5, mug=False)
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

# ---------- dormindo (ref): agachado, olhos em traco, gorro caido com pompom, Zs azuis
ZSMALL = ["111", "001", "010", "100", "111"]
ZBIG = ["11111", "00010", "00100", "01000", "11111"]

def sleeping(dy=2, zs=1, zoff=0):
    global ACC
    old, ACC = ACC, "none"                                  # dorme sempre de gorro, qualquer que seja o acessorio escolhido
    g = standing(dy=dy, eyes="none")
    ACC = old
    r0, c0 = BY + dy, BX
    for rr in range(r0 + 7, r0 + 11):                       # tira os bracos e deixa so um tocoto de cada lado
        for cc in list(range(c0 - 3, c0)) + list(range(c0 + BW, c0 + BW + 3)):
            g.pop((rr, cc), None)
    rect(g, r0 + 6, c0 - 1, 3, 1, "O"); rect(g, r0 + 6, c0 + BW, 3, 1, "O"); rect(g, r0 + 8, c0 - 1, 1, 1, "s"); rect(g, r0 + 8, c0 + BW, 1, 1, "s")
    for c in (2, 12):                                       # olhos fechados: traco
        rect(g, r0 + 4, c0 + c, 1, 3, "K")
    P = lambda r, c, k: put(g, r0 + r, c0 + c, k)
    R = lambda r, c, h, w, k: rect(g, r0 + r, c0 + c, h, w, k)
    # gorro: cupula azul, faixa clara sobre a testa e o tecido caido pelo lado direito, com pompom
    for r, (x0, x1) in zip(range(-5, 0), [(9, 17), (6, 16), (4, 15), (2, 14), (1, 13)]):
        R(r, x0, 1, x1 - x0 + 1, "V")
    for r, (x0, x1) in zip(range(-3, 5), [(15, 18), (15, 19), (14, 20), (14, 21), (16, 21), (17, 21), (18, 21), (18, 20)]):
        R(r, x0, 1, x1 - x0 + 1, "V")
    R(0, 0, 1, 14, "C"); R(1, 0, 1, 8, "C"); R(-1, 1, 1, 3, "C")          # barra clara
    for r, c in ((-4, 12), (-3, 11), (-2, 10), (-1, 9), (-1, 10), (-1, 11), (-1, 12), (-1, 13)):
        P(r, c, "v")                                                           # dobra e sombra do tecido
    for r in range(-2, 4): P(r, 21 if r > -2 else 19, "v")
    R(5, 18, 3, 3, "W"); R(8, 18, 1, 3, "C"); P(5, 18, "C"); P(6, 20, "C"); P(7, 20, "C")   # pompom
    # Zs azuis subindo
    seq = [(ZSMALL, 13, 2), (ZSMALL, 8, 0), (ZBIG, 2, 5)]
    for i, (shape, rr, cc) in enumerate(seq[:zs]):
        rr -= (zoff if i == zs - 1 else 0)
        for r, row in enumerate(shape):
            for c, ch in enumerate(row):
                if ch == "1":
                    put(g, rr + r, cc + c, "V")
    return g

# ---------- Claude mexendo no computador (arte do Davi): notebook preto, olhos brancos, faiscas
def computing(ph=0):
    global ACC
    old, ACC = ACC, "none"
    g = standing(dy=2 + (ph % 2 == 1) * 0, eyes="none")
    ACC = old
    r0, c0 = BY + 2, BX
    for (r, c) in list(g):                                   # tira bracos e a sombra do chao: o deck escuro faz esse papel
        if g[(r, c)] in ("X", "x"): del g[(r, c)]
    for rr in range(r0 + 7, r0 + 11):
        for cc in list(range(c0 - 3, c0)) + list(range(c0 + BW, c0 + BW + 3)): g.pop((rr, cc), None)
    rect(g, r0 + 6, c0 - 1, 3, 1, "O")                       # tocoto esquerdo (a mao fica atras do notebook)
    ar = r0 + 5 + (ph % 2)                                   # braco direito mexendo no mouse
    rect(g, ar, c0 + BW, 3, 3, "O"); rect(g, ar + 2, c0 + BW, 1, 3, "s"); rect(g, ar, c0 + BW + 2, 3, 1, "s")
    for c in (3, 13):                                        # olhos brancos, altos
        rect(g, r0 + 3, c0 + c, 3, 1, "W")
    # deck escuro no chao, como na arte
    rect(g, H - 3, 0, 1, W, "G"); rect(g, H - 2, 2, 1, W - 4, "G"); rect(g, H - 1, 4, 1, W - 8, "g")
    # notebook: tela inclinada e base
    top = H - 11
    for i, r in enumerate(range(top, top + 7)):
        rect(g, r, 1, 1, 11 + i // 2, "G")
        put(g, r, 1, "g"); put(g, r, 11 + i // 2, "g")
    rect(g, top, 1, 1, 10, "g")
    rect(g, H - 4, 0, 1, 16, "G"); rect(g, H - 4, 0, 1, 16, "g"); rect(g, H - 4, 1, 1, 14, "G")
    on = (top + 3, top + 4)
    pat = [(on[0], 5), (on[0], 7), (on[1], 6), (on[1], 8)] if ph % 2 == 0 else [(on[1], 5), (on[1], 7), (on[0], 6), (on[0], 8)]
    for r, c in pat: put(g, r, c, "w")
    # faiscas subindo no canto
    sp = [(r0 - 9, c0 + 2), (r0 - 8, c0 + 3), (r0 - 8, c0 + 4), (r0 - 7, c0 + 4), (r0 - 5, c0), (r0 - 4, c0 + 1), (r0 - 4, c0 + 2)]
    for i, (r, c) in enumerate(sp):
        if (i + ph) % 3 != 0: put(g, r - (ph % 2), c, "w")
    return g

# ---------- exporta
HEART = ["01010", "11111", "01110", "00100"]

def hearts(g, ph):
    for i, (dc, off) in enumerate(((14, 0), (19, 3))):
        r0 = BY - 5 - ((ph * 2 + off) % 9)
        for r, row in enumerate(HEART):
            for c, ch in enumerate(row):
                if ch == "1" and (i == 0 or ph % 2 == 0 or True):
                    put(g, r0 + r, BX + dc + c - 2, "Z")
    return g

def sweat(g, dy=0):
    for r, c in ((1, 16), (2, 16), (3, 15), (3, 16), (3, 17), (4, 16)):
        put(g, BY + r + dy, BX + c, "A")
    return g

def alert_mark(g, bob):
    r = BY - 9 + bob
    rect(g, r, BX + 8, 5, 2, "F"); rect(g, r + 6, BX + 8, 2, 2, "F")
    return g

CONFETTI = [(2, 3, "y"), (4, 9, "Z"), (1, 15, "m"), (5, 21, "k"), (3, 27, "y"), (7, 6, "m"), (6, 17, "Z"), (8, 25, "k"), (0, 11, "k"), (9, 2, "Z"), (10, 13, "y"), (9, 29, "m")]

def confetti(g, ph):
    for r, c, k in CONFETTI:
        rr = (r + ph * 3) % 22 + 4
        if rr < BY - 1 or c < BX - 3 or c > BX + BW + 3:
            put(g, rr, c, k)
    return g

def inspecting(ph=0):
    """Detetive (ref): chapeu deerstalker, olho esquerdo grande, direito apertado, lupa varrendo."""
    global ACC
    old, ACC = ACC, "none"
    g = standing(eyes="none", arm_r=1)
    ACC = old
    r0, c0 = BY, BX
    P = lambda r, c, k: put(g, r0 + r, c0 + c, k)
    R = lambda r, c, h, w, k: rect(g, r0 + r, c0 + c, h, w, k)
    # chapeu
    R(-1, -2, 1, 21, "q"); R(-2, -1, 1, 19, "Q"); R(-2, 1, 1, 15, "q")
    for r, (a, b) in zip(range(-3, -9, -1), [(1, 15), (2, 14), (3, 13), (4, 12), (5, 11), (6, 10)]):
        R(r, a, 1, b - a + 1, "Q"); P(r, a, "q"); P(r, b, "q")
    R(-7, 7, 1, 3, "q"); R(-5, 5, 1, 4, "T"); R(-4, 4, 1, 3, "T")      # costura e brilho do tecido
    R(-9, 6, 1, 2, "q"); R(-9, 9, 1, 2, "q"); P(-8, 6, "q"); P(-8, 10, "q")   # pontinhas do topo
    # olhos: esquerdo grande, direito apertado
    R(3, 3, 3, 2, "K"); R(4, 12, 1, 3 if ph % 2 == 0 else 2, "K")
    # lupa que varre para cima e para baixo
    sw = (0, -1, 0, 1)[ph % 4]
    cr, cc = 3 + sw, 17
    for (rr, c0_, w) in ((0, 2, 3), (1, 1, 5), (2, 0, 7), (3, 0, 7), (4, 0, 7), (5, 1, 5), (6, 2, 3)):
        R(cr + rr, cc + c0_, 1, w, "r")                                 # aro
    for (rr, c0_, w) in ((1, 2, 3), (2, 1, 5), (3, 1, 5), (4, 1, 5), (5, 2, 3)):
        R(cr + rr, cc + c0_, 1, w, "w")                                 # vidro
    P(cr + 2 + (ph % 2), cc + 2, "W"); P(cr + 2 + (ph % 2), cc + 3, "W")   # brilho que alterna
    line(g, r0 + cr + 6, c0 + cc + 1, r0 + 11 + sw, c0 + 15, "r"); line(g, r0 + cr + 6, c0 + cc + 2, r0 + 11 + sw, c0 + 16, "r")        # cabo
    return g

def parachute(sway=0):
    g = standing(dy=-0, arm_l=-3, arm_r=-3, eyes="open")
    for k in [k for k in g if k[0] >= H - 2]:
        g.pop(k)                                               # sem sombra no ar
    widths = [10, 16, 20, 24, 26, 28, 30, 30]                 # cupula arredondada
    for i, wd in enumerate(widths):
        r = 1 + i
        rect(g, r, 16 - wd // 2 + sway, 1, wd, "U")
        rect(g, r, 16 - wd // 2 + sway, 1, 1, "u"); rect(g, r, 15 + wd // 2 + sway, 1, 1, "u")
    rect(g, 3, 12 + sway, 2, 8, "C")                           # faixa clara
    rect(g, 9, 1 + sway, 1, 30, "u")
    for c in range(1, 31, 6):
        rect(g, 10, c + sway, 1, 3, "u")                       # barra serrilhada
    for c0, r1, c1 in ((2, BY + 5, BX - 2), (11, BY - 1, BX + 3), (20, BY - 1, BX + BW - 4), (29, BY + 5, BX + BW + 2)):
        line(g, 11, c0 + sway, r1, c1, "K")                    # cordas ate as maos
    return g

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
    (OUT / f"{name}.json").write_text(json.dumps(
        {"w": W, "h": H, "ox": 0, "oy": 0, "duration_ms": t, "frames": frames, "timeline": timeline}, separators=(",", ":")))

def main():
    global ACC
    root = ROOT / "claude_pet" / "assets" / "anim"
    for f in root.rglob("*.json"):
        f.unlink()
    for acc in ("none", "wizard", "nightcap", "coffee"):
        ACC = acc
        build(root / acc)
    print("acessorios: none, wizard, nightcap, coffee")

def build(out):
    global OUT
    OUT = out; out.mkdir(parents=True, exist_ok=True)
    S = standing
    save("idle", [(2600, S()), (140, S(eyes="half")), (90, S(eyes="none")), (140, S(eyes="half")), (1500, S())])
    save("idle-breathe", [(900, S()), (900, S(arm_l=-1, arm_r=-1)), (900, S()), (900, S(arm_l=1, arm_r=1))])
    save("idle-look-around", [(1200, S()), (900, S(eye_shift=-1)), (500, S()), (900, S(eye_shift=1)), (700, S())])
    save("walking", [(140, S(lift=(1, 0, 0, 1), dy=0)), (110, S()), (140, S(lift=(0, 1, 1, 0))), (110, S())])
    save("greeting", [(160, S()), (140, S(dy=-2, arm_l=-2, arm_r=-2)), (140, S(dy=-3, arm_l=-3, arm_r=-3)), (140, S(dy=-2, arm_l=-2, arm_r=-2)), (160, S()), (1800, S(arm_r=-3))])
    save("waiting-for-you", [(700, S(arm_r=-3)), (400, S(arm_r=-4)), (700, S(arm_r=-3)), (400, S(arm_r=-2))])
    save("done", [(120, confetti(S(dy=-2, arm_l=-3, arm_r=-3, eyes="happy"), 0)), (120, confetti(S(dy=-3, arm_l=-4, arm_r=-4, eyes="happy"), 1)),
                  (120, confetti(S(dy=-2, arm_l=-3, arm_r=-3, eyes="happy"), 2)), (120, confetti(S(arm_l=-3, arm_r=-3, eyes="happy"), 3)),
                  (120, confetti(S(dy=-2, arm_l=-3, arm_r=-3, eyes="happy"), 4)), (500, S(arm_l=-3, arm_r=-3, eyes="happy"))])
    save("error", [(90, sweat(S(dx=-1, eyes="sad"))), (90, sweat(S(dx=1, eyes="sad", arm_l=1, arm_r=1), 1))] * 5 + [(1100, sweat(S(eyes="sad", arm_l=1, arm_r=1)))])
    save("happy", [(260, hearts(S(eyes="happy", arm_l=-1, arm_r=-1), 0)), (260, hearts(S(eyes="happy", dy=-1, arm_l=-2, arm_r=-2), 1)),
                   (260, hearts(S(eyes="happy", arm_l=-1, arm_r=-1), 2)), (260, hearts(S(eyes="happy", dy=-1, arm_l=-2, arm_r=-2), 3))])
    save("alert", [(260, alert_mark(S(arm_r=-4), 0)), (260, alert_mark(S(arm_r=-3), -1)), (260, alert_mark(S(arm_r=-4), 0)), (260, alert_mark(S(arm_r=-3), 1))])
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
    save("asleep", [(1300, sleeping(2, 1)), (1300, sleeping(1, 2)), (1300, sleeping(2, 3)), (1300, sleeping(1, 3, 1)), (1300, sleeping(2, 2)), (1300, sleeping(1, 1))])
    save("computing", [(200, computing(0)), (200, computing(1)), (200, computing(2)), (200, computing(3))])
    save("inspecting", [(260, inspecting(0)), (260, inspecting(1)), (260, inspecting(2)), (260, inspecting(3))])
    save("parachute", [(220, parachute(0)), (220, parachute(0)), (220, parachute(1)), (220, parachute(1))])

if __name__ == "__main__":
    main()

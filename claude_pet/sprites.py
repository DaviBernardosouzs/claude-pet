"""Carrega animacoes por quadros (assets/anim/<acessorio>/*.json) e as desenha com QPainter."""
import json, pathlib
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QRegion

BASE = pathlib.Path(__file__).resolve().parent / "assets" / "anim"
ACCESSORIES = {"none": "Nenhum", "wizard": "Chapéu de mago", "nightcap": "Gorro de dormir", "coffee": "Café"}

# cores do corpo no sprite original -> por tema (brilho, base, sombra, sombra forte, claro)
BODY = ["#FF9A7C", "#FB815A", "#EE6F47", "#DB5D2F", "#F8BD9D"]
THEMES = {
    "claude":  ("Laranja", BODY),
    "rosa":    ("Rosa",    ["#FFB3D0", "#F58FB5", "#DF6F98", "#C95883", "#FAD0E1"]),
    "azul":    ("Azul",    ["#9CC2F2", "#6FA3E8", "#5586CC", "#3F6AAE", "#C5DCF7"]),
    "verde":   ("Verde",   ["#A5DBA8", "#7BC47F", "#5FA864", "#468A4C", "#CBE8CD"]),
    "roxo":    ("Roxo",    ["#C6B0F0", "#A98BE0", "#8A6CC4", "#6E52A8", "#DDD0F5"]),
    "grafite": ("Grafite", ["#B8BEC6", "#9AA0A8", "#7C838C", "#5F666F", "#D6DADF"]),
}

class Options:
    accessory = "none"
    theme = "claude"
    shadow = True

OPT = Options()

def _recolor(c: str) -> str:
    if OPT.theme == "claude":
        return c
    try:
        return THEMES[OPT.theme][1][BODY.index(c.upper())]
    except (ValueError, KeyError):
        return c

class Animation:
    def __init__(self, name: str):
        d = json.loads((BASE / OPT.accessory / f"{name}.json").read_text(encoding="utf-8"))
        self.name = name
        self.w, self.h, self.ox, self.oy = d["w"], d["h"], d["ox"], d["oy"]
        self.duration = max(d["duration_ms"], 1)
        self.frames = d["frames"]
        self.timeline = d["timeline"]
        self._colors: dict[str, QColor] = {}
        self._masks: dict[tuple, QRegion] = {}

    def frame_at(self, t_ms: float) -> int:
        t = t_ms % self.duration
        cur = self.timeline[0][1]
        for start, fr in self.timeline:
            if start <= t:
                cur = fr
            else:
                break
        return cur

    def _rects(self, frame: int):
        for r in self.frames[frame]:
            if len(r[4]) == 9 and not OPT.shadow:      # #AARRGGBB = sombra no chao
                continue
            yield r

    def mask(self, frame: int, scale: float, flip: bool, width: int) -> QRegion:
        key = (frame, scale, flip, width, OPT.shadow)
        r = self._masks.get(key)
        if r is None:
            r = QRegion()
            for x, y, w, h, _c in self._rects(frame):
                x0 = int((x - self.ox) * scale); x1 = int((x + w - self.ox) * scale + 0.999)
                y0 = int((y - self.oy) * scale); y1 = int((y + h - self.oy) * scale + 0.999)
                if flip:
                    x0, x1 = width - x1, width - x0
                r = r.united(QRect(x0, y0, max(x1 - x0, 1), max(y1 - y0, 1)))
            self._masks[key] = r
        return r

    def paint(self, p: QPainter, t_ms: float, scale: float, flip: bool = False):
        p.save()
        if flip:
            p.translate(self.w * scale, 0)
            p.scale(-1, 1)
        p.scale(scale, scale)
        p.translate(-self.ox, -self.oy)
        p.setPen(Qt.PenStyle.NoPen)  # sem contorno
        for x, y, w, h, c in self._rects(self.frame_at(t_ms)):
            col = self._colors.get(c)
            if col is None:
                col = self._colors[c] = QColor(_recolor(c))
            p.setBrush(col)
            p.drawRect(QRectF(x, y, w, h))
        p.restore()

_cache: dict[tuple, Animation] = {}

def get(name: str) -> Animation:
    key = (OPT.accessory, OPT.theme, name)
    if key not in _cache:
        _cache[key] = Animation(name)
    return _cache[key]

def configure(accessory: str = None, theme: str = None, shadow: bool = None):
    if accessory in ACCESSORIES:
        OPT.accessory = accessory
    if theme in THEMES:
        OPT.theme = theme
    if shadow is not None:
        OPT.shadow = bool(shadow)

"""Carrega animacoes por quadros (assets/anim/*.json) e as desenha com QPainter."""
import json, pathlib
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QRegion

ANIM_DIR = pathlib.Path(__file__).resolve().parent.parent / "assets" / "anim"
# Mascote desenhado em 240x220 (viewBox -20 -40); o corpo ocupa ~ x 20..180, y 20..160.

class Animation:
    def __init__(self, name: str):
        d = json.loads((ANIM_DIR / f"{name}.json").read_text())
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

    def mask(self, frame: int, scale: float, flip: bool, width: int) -> QRegion:
        key = (frame, scale, flip, width)
        r = self._masks.get(key)
        if r is None:
            r = QRegion()
            for x, y, w, h, _c in self.frames[frame]:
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
        for x, y, w, h, c in self.frames[self.frame_at(t_ms)]:
            col = self._colors.get(c)
            if col is None:
                col = self._colors[c] = QColor(c)
            p.setBrush(col)
            p.drawRect(QRectF(x, y, w, h))
        p.restore()

_cache: dict[str, Animation] = {}

def get(name: str) -> Animation:
    if name not in _cache:
        _cache[name] = Animation(name)
    return _cache[name]

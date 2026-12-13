"""Gera o logo (estrela de 12 raios irregulares) em assets/logo/: SVG e PNGs.

Raios medidos na imagem de referencia: (angulo em graus a partir de cima, sentido horario, comprimento, largura na base, largura na ponta).
Coordenadas em um quadrado de 1000 x 1000 com centro em (500, 500).
"""
import math, pathlib, sys
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPolygonF

ROOT = pathlib.Path(__file__).resolve().parent.parent
COLOR = "#DA7756"
RAYS = [(-25, 480, 150, 88), (9, 428, 124, 66), (40, 452, 182, 96), (80, 430, 104, 70), (100, 432, 112, 72), (131, 454, 166, 88),
        (150, 438, 150, 66), (181, 434, 118, 70), (212, 438, 132, 74), (237, 406, 118, 76), (270, 434, 84, 58), (305, 452, 154, 76)]
INNER = 90       # onde o raio comeca (dentro do miolo)
CORE = 150       # raio do miolo
CHAMFER = 9      # corte nos cantos das pontas

def ray_polygon(angle, length, wb, wt):
    a = math.radians(angle - 90)
    ux, uy = math.cos(a), math.sin(a)          # direcao do raio
    nx, ny = -uy, ux                           # normal
    cx, cy = 500, 500
    def pt(d, off): return QPointF(cx + ux * d + nx * off, cy + uy * d + ny * off)
    c = CHAMFER
    return [pt(INNER, -wb / 2), pt(length - c * 1.6, -wt / 2), pt(length - c * 0.3, -wt / 2 + c * 0.55), pt(length, -wt / 2 + c * 1.6),
            pt(length, wt / 2 - c * 1.6), pt(length - c * 0.3, wt / 2 - c * 0.55), pt(length - c * 1.6, wt / 2), pt(INNER, wb / 2)]

def path() -> QPainterPath:
    p = QPainterPath(); p.setFillRule(Qt.FillRule.WindingFill)
    p.addEllipse(QPointF(500, 500), CORE, CORE)
    for r in RAYS:
        p.addPolygon(QPolygonF(ray_polygon(*r))); p.closeSubpath()
    return p.simplified()

def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32); img.fill(Qt.GlobalColor.transparent)
    q = QPainter(img); q.setRenderHint(QPainter.RenderHint.Antialiasing); q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    q.scale(size / 1000, size / 1000); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(COLOR)); q.drawPath(path()); q.end()
    return img

def svg() -> str:
    pts = " ".join(f"M{pt.x():.1f} {pt.y():.1f}" + "".join(f" L{p.x():.1f} {p.y():.1f}" for p in poly[1:]) + " Z"
                   for poly in (ray_polygon(*r) for r in RAYS) for pt in [poly[0]])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000" width="256" height="256" role="img" aria-label="Claude">'
            f'<circle cx="500" cy="500" r="{CORE}" fill="{COLOR}"/><path d="{pts}" fill="{COLOR}"/></svg>\n')

if __name__ == "__main__":
    QGuiApplication([])
    out = ROOT / "claude_pet" / "assets" / "logo"; out.mkdir(parents=True, exist_ok=True)
    for n in (1024, 256, 96, 48, 28):
        render(n).save(str(out / f"claude-spark-{n}.png"))
    (out / "claude-spark.svg").write_text(svg())
    print("logo gerado em", out)

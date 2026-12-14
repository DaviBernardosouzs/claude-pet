"""Pecas visuais do painel: ponto de status, cabecalho de secao, estado vazio com o mascote e botao de icone."""
import pathlib

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from . import icons, render, sprites

ART = pathlib.Path(__file__).resolve().parent / "assets" / "art"

class StatusDot(QWidget):
    """Bolinha de status com halo suave (substitui os glifos de texto)."""
    def __init__(self, color: str, ring: bool = True, size: int = 22):
        super().__init__(); self.color, self.ring = QColor(color), ring; self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        c = self.rect().center()
        if self.ring:
            halo = QColor(self.color); halo.setAlpha(46); p.setBrush(halo); p.drawEllipse(c, 9, 9)
        p.setBrush(self.color); p.drawEllipse(c, 4, 4)

class IconBadge(QWidget):
    """Quadradinho arredondado com um icone dentro (no lugar do emoji ou glifo)."""
    def __init__(self, name: str, color: str, size: int = 30):
        super().__init__(); self.setFixedSize(size, size); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.name, self.color = name, color

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        bg = QColor(self.color); bg.setAlpha(34); p.setBrush(bg); p.drawRoundedRect(self.rect(), 10, 10)
        s = self.width() // 2 + 2; p.drawPixmap((self.width() - s) // 2, (self.height() - s) // 2, icons.pixmap(self.name, self.color, s, 1.9))

def glyph_widget(glyph: str, color: str) -> QWidget:
    """Converte os glifos de texto antigos (●, ✓, ⏱…) em ponto de status ou selo com icone."""
    badge = {"▲": "alert", "✓": "check", "✕": "close", "◆": "review", "⏱": "clock", "⏸": "pause", "＋": "plus", "▶": "play"}
    if glyph in badge:
        return IconBadge(badge[glyph], color)
    return StatusDot(color, ring=glyph == "●")

def icon_button(name: str, tip: str, color: str = None, size: int = 17) -> QToolButton:
    b = QToolButton(); b.setIcon(icons.icon(name, color or render.MUTED, size)); b.setIconSize(QSize(size, size)); b.setToolTip(tip); b.setAccessibleName(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor); b.setObjectName("iconbtn"); return b

class SectionHeader(QWidget):
    def __init__(self, text: str, count=None):
        super().__init__(); l = QHBoxLayout(self); l.setContentsMargins(4, 14, 4, 4); l.setSpacing(8)
        t = QLabel(text.upper()); t.setObjectName("sect"); l.addWidget(t)
        if count is not None:
            c = QLabel(str(count)); c.setObjectName("count"); c.setAlignment(Qt.AlignmentFlag.AlignCenter); l.addWidget(c)
        l.addStretch()

def mascot_pixmap(scene: str, height: int = 108) -> QPixmap:
    """Ilustracao do estado vazio: usa arte/<cena>.png se existir; senao um quadro do proprio mascote."""
    f = ART / f"{scene}.png"
    if f.exists():
        pm = QPixmap(str(f))
        if not pm.isNull():
            k = 0.75 if height >= 100 else 0.5            # cada celula de arte (8 px no arquivo) vira 6 ou 4 px: escala inteira, sem pixel borrado
            return pm.scaled(int(pm.width() * k), int(pm.height() * k), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
    names = {"vazio-agentes": "asleep", "vazio-revisar": "happy", "vazio-agendados": "waiting-for-you", "vazio-conexoes": "typing",
             "vazio-painel": "idle", "vazio-historico": "idle-look-around", "vazio-memoria": "reading"}
    anim = sprites.get(names.get(scene, "idle")); scale = max(2, round(height * 2 / anim.h))
    pm = QPixmap(int(anim.w * scale), int(anim.h * scale)); pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); anim.paint(p, 0, scale); p.end()
    return pm

class EmptyState(QWidget):
    def __init__(self, scene: str, title: str, hint: str = "", compact: bool = False):
        super().__init__(); self.setObjectName("empty"); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        l = QVBoxLayout(self); l.setContentsMargins(18, 22, 18, 22); l.setSpacing(6)
        if compact:
            self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        else:
            l.addStretch(1)
        pic = QLabel(); pm = mascot_pixmap(scene, 84 if compact else 108); pm.setDevicePixelRatio(2.0); pic.setPixmap(pm); pic.setAlignment(Qt.AlignmentFlag.AlignHCenter); l.addWidget(pic)
        t = QLabel(title); t.setObjectName("emptyTitle"); t.setAlignment(Qt.AlignmentFlag.AlignHCenter); t.setWordWrap(True); l.addWidget(t)
        if hint:
            h = QLabel(hint); h.setObjectName("emptyHint"); h.setAlignment(Qt.AlignmentFlag.AlignHCenter); h.setWordWrap(True); l.addWidget(h)
        l.addStretch(1)

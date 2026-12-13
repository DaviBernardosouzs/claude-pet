"""O cursor do Claude: uma seta em pixel art laranja que desliza ate onde ele vai agir, como no controle de computador do app desktop."""
from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRectF, QTimer, Qt, Property
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

ARROW = ["o...........",
         "oo..........",
         "oco.........",
         "occo........",
         "occco.......",
         "occcco......",
         "occccco.....",
         "occcccco....",
         "occccccco...",
         "occcccccco..",
         "occccccccco.",
         "occccccccccco"[:12],
         "occccccooooo",
         "occcocco....",
         "occo.occo...",
         "oco..occo...",
         "oo....occo..",
         "......occo..",
         ".......oo..."]
EDGE, FILL = QColor("#F0833A"), QColor("#FFE6D5")
CELL = 3                                        # pixels logicos por celula
W, H = 12 * CELL, len(ARROW) * CELL

class ClaudeCursor(QWidget):
    LABEL_H = 18

    def __init__(self, label: str = "Claude"):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.ToolTip | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.label, self._pulse = label, 0.0
        f = QFont(); f.setPixelSize(11); f.setWeight(QFont.Weight.DemiBold); self._font = f
        self._lw = QFontMetrics(f).horizontalAdvance(label) + 16
        self.resize(34 + max(W + 22, self._lw + W // 2 + 10) + 10, 34 + H + self.LABEL_H + 10)
        self._tip = QPoint(34, 34)                   # onde fica a ponta da seta dentro do widget
        self._move = QPropertyAnimation(self, b"pos", self); self._move.setDuration(420); self._move.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._pulse_anim = QPropertyAnimation(self, b"pulse", self); self._pulse_anim.setDuration(480); self._pulse_anim.setStartValue(0.0); self._pulse_anim.setEndValue(1.0)
        self._hide = QTimer(self, singleShot=True); self._hide.timeout.connect(self.hide)
        self._seen = False

    def _get_pulse(self): return self._pulse
    def _set_pulse(self, v): self._pulse = v; self.update()
    pulse = Property(float, _get_pulse, _set_pulse)

    def glide_to(self, px: float, py: float, hold_ms: int = 2600):
        """px, py: pixel real da tela (o mesmo do servidor). O Qt usa coordenadas logicas (pixel / escala)."""
        dpr = QGuiApplication.primaryScreen().devicePixelRatio() or 1.0
        target = QPoint(int(px / dpr) - self._tip.x(), int(py / dpr) - self._tip.y())
        self._move.stop()
        if not self.isVisible() or not self._seen:
            self.move(target + QPoint(60, 40))        # primeira vez: chega de perto, sem atravessar a tela
        self._seen = True
        self._move.setStartValue(self.pos()); self._move.setEndValue(target)
        self.show(); self.raise_(); self._move.start(); self._hide.start(hold_ms)

    def click_pulse(self):
        self._pulse_anim.stop(); self._pulse_anim.start(); self._hide.start(1600)

    def hide_now(self):
        self._move.stop(); self._hide.stop(); self.hide(); self._seen = False

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        ox, oy = self._tip.x(), self._tip.y()
        if self._pulse > 0:                                                  # ondinha do clique
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            r = 6 + 26 * self._pulse; c = QColor(EDGE); c.setAlphaF(max(0.0, 0.7 * (1 - self._pulse)))
            p.setPen(QPen(c, 3)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawEllipse(QRectF(ox - r, oy - r, 2 * r, 2 * r))
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)
        sh = QColor(0, 0, 0, 45)                                             # sombra suave
        for r, row in enumerate(ARROW):
            for c, ch in enumerate(row):
                if ch != ".":
                    p.fillRect(ox + c * CELL + 2, oy + r * CELL + 2, CELL, CELL, sh)
        for r, row in enumerate(ARROW):
            for c, ch in enumerate(row):
                if ch != ".":
                    p.fillRect(ox + c * CELL, oy + r * CELL, CELL, CELL, EDGE if ch == "o" else FILL)
        # etiqueta «Claude» ao lado, como no app desktop
        lx, ly = ox + W - 4, oy + H - 2
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setBrush(EDGE); p.drawRoundedRect(QRectF(lx, ly, self._lw, self.LABEL_H), 9, 9)
        p.setPen(QColor("white")); p.setFont(self._font); p.drawText(QRectF(lx, ly, self._lw, self.LABEL_H), Qt.AlignmentFlag.AlignCenter, self.label)

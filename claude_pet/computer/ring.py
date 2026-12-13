"""Anel vermelho que marca na tela onde o Claude vai agir, antes de ele agir."""
from PySide6.QtCore import QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

class Ring(QWidget):
    SIZE = 90

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.ToolTip | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.resize(self.SIZE, self.SIZE); self._t = QTimer(self, singleShot=True); self._t.timeout.connect(self.hide)

    def show_at(self, px: float, py: float, ms: int = 1100):
        """px, py: pixel real da tela (o mesmo que o servidor usa). O Qt trabalha em coordenadas logicas (pixel / escala)."""
        dpr = QGuiApplication.primaryScreen().devicePixelRatio() or 1.0
        self.move(int(px / dpr - self.SIZE / 2), int(py / dpr - self.SIZE / 2)); self.show(); self.raise_(); self._t.start(ms); self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#ff4d4f"), 4)); p.setBrush(QColor(255, 77, 79, 40)); p.drawEllipse(QRectF(10, 10, self.SIZE - 20, self.SIZE - 20))
        p.setPen(QPen(QColor("#ff4d4f"), 2)); c = self.SIZE / 2; p.drawLine(int(c - 6), int(c), int(c + 6), int(c)); p.drawLine(int(c), int(c - 6), int(c), int(c + 6))

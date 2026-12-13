"""Balao de fala em pixel art acima do mascote."""
from PySide6.QtCore import QRect, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

PX = 3  # tamanho do "pixel" das bordas

class Bubble(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.ToolTip | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.font_ = QFont("Inter", 9)
        self.font_.setStyleHint(QFont.StyleHint.SansSerif)
        self.text = ""
        self.hide_timer = QTimer(self, singleShot=True)
        self.hide_timer.timeout.connect(self.hide)

    def say(self, text: str, ms: int = 0):
        self.text = text
        fm = QFontMetrics(self.font_)
        w = fm.horizontalAdvance(text) + PX * 8
        h = fm.height() + PX * 6
        self.resize(w, h)
        # cantos "cortados" em degrau: visual de pixel art, sem alpha (evita o blur do KWin)
        r = QRegion(QRect(PX, 0, w - 2 * PX, h)) | QRegion(QRect(0, PX, w, h - 2 * PX))
        self.setMask(r)
        self.update()
        self.show()
        if ms:
            self.hide_timer.start(ms)
        else:
            self.hide_timer.stop()

    def follow(self, pet_geo: QRect):
        scr = QApplication.screenAt(pet_geo.center()) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        x = pet_geo.center().x() - self.width() // 2
        y = pet_geo.top() - self.height() + 6
        self.move(min(max(g.left(), x), g.right() - self.width()), max(g.top(), y))

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1f1d1b"))
        inner = self.rect().adjusted(PX, PX, -PX, -PX)
        p.fillRect(inner, QColor("#FFFDF5"))
        p.setPen(QColor("#1f1d1b"))
        p.setFont(self.font_)
        p.drawText(inner, Qt.AlignmentFlag.AlignCenter, self.text)

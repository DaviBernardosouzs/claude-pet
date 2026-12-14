"""Balao de fala minimalista: pilula escura com ponto laranja."""
from PySide6.QtCore import QRect, QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from . import render
from PySide6.QtWidgets import QApplication, QWidget

PAD_X, PAD_Y, DOT = 14, 7, 6

class Bubble(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.ToolTip | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)  # o KWin nao desfoca a classe claude-pet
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
        self.resize(fm.horizontalAdvance(text) + PAD_X * 2 + DOT + 8 + 2, fm.height() + PAD_Y * 2 + 2)
        self.update()
        self.show()
        self.hide_timer.start(ms) if ms else self.hide_timer.stop()

    def follow(self, pet_geo: QRect):
        scr = QApplication.screenAt(pet_geo.center()) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        x = pet_geo.center().x() - self.width() // 2
        y = pet_geo.top() - self.height() + 6
        self.move(min(max(g.left(), x), g.right() - self.width()), max(g.top(), y))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(render.C("#3d3d3a")), 1))
        p.setBrush(QColor(*render._rgb(render.BG), 245))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        cy = r.center().y()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(render.ACCENT))
        p.drawEllipse(QRectF(PAD_X, cy - DOT / 2, DOT, DOT))
        p.setPen(QColor(render.TEXT))
        p.setFont(self.font_)
        p.drawText(QRectF(PAD_X + DOT + 8, r.top(), r.width(), r.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text)

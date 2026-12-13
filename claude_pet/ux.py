"""Aviso rapido (toast) com acao opcional, ex.: «Tarefa removida · Desfazer»."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from . import render

class Toast(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setStyleSheet(f"QFrame#toast{{background:#1f1e1d;border:1px solid {render.BORDER};border-radius:14px;}}"
                           f"QLabel{{color:{render.TEXT};font-family:Inter;font-size:12px;background:transparent;}}"
                           f"QPushButton{{background:transparent;color:{render.ACCENT};border:none;font-family:Inter;font-size:12px;font-weight:700;padding:2px 6px;}}"
                           f"QPushButton:hover{{color:#e8896a;}}QPushButton:focus{{text-decoration:underline;}}")
        self.msg = QLabel(); self.act = QPushButton(); self.act.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self); lay.setContentsMargins(14, 8, 10, 8); lay.setSpacing(8)
        lay.addWidget(self.msg); lay.addWidget(self.act)
        self._cb = None
        self._t = QTimer(self, singleShot=True); self._t.timeout.connect(self.hide)
        self.act.clicked.connect(self._clicked)
        self.setAccessibleName("Aviso"); self.hide()

    def _clicked(self):
        cb, self._cb = self._cb, None
        self.hide()
        if cb:
            cb()

    def show_msg(self, text: str, action: str = "", cb=None, ms: int = 5500):
        self.msg.setText(text); self._cb = cb
        self.act.setText(action); self.act.setVisible(bool(action))
        self.adjustSize(); self.raise_(); self.show(); self.place(); self._t.start(ms)

    def place(self):
        p = self.parentWidget()
        if p:
            self.move(max(12, (p.width() - self.width()) // 2), p.height() - 150 - self.height())

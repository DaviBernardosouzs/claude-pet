"""Aviso de resultado com acoes: um cartao no canto da tela quando um agente termina com mudancas (Ver, Commitar/Mesclar, Dispensar)."""
from PySide6.QtCore import QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import icons, render
from .widgets import IconBadge

STYLE = f"""
QWidget#popup {{ background:{render.PANEL}; border:1px solid #57554f; border-radius:18px; }}
QLabel#ptitle {{ color:{render.TEXT}; font-family:Inter; font-size:13px; font-weight:600; background:transparent; border:none; }}
QLabel#psub {{ color:{render.MUTED}; font-family:Inter; font-size:11px; background:transparent; border:none; }}
QLabel#pwarn {{ color:#e5b94e; font-family:Inter; font-size:11px; background:transparent; border:none; }}
QPushButton {{ font-family:Inter; font-size:12px; border-radius:10px; padding:6px 12px; }}
QPushButton#pmain {{ background:{render.ACCENT}; color:#fff; border:none; font-weight:600; }}
QPushButton#pmain:hover {{ background:#e8896a; }}
QPushButton#pghost {{ background:transparent; color:{render.SOFT}; border:1px solid {render.BORDER}; }}
QPushButton#pghost:hover {{ border-color:{render.ACCENT}; color:{render.TEXT}; }}
QPushButton#pclose {{ background:transparent; border:none; padding:4px; border-radius:8px; }}
QPushButton#pclose:hover {{ background:#454340; }}
"""

class ClipPopup(QWidget):
    """Cartao pequeno: 'voce copiou um erro: perguntar ao Claude?'"""
    ask = Signal(); ignored = Signal()

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setFixedWidth(340); self.setStyleSheet(STYLE)
        self.card = QWidget(self); self.card.setObjectName("popup"); self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(self.card)
        l = QVBoxLayout(self.card); l.setContentsMargins(14, 12, 12, 12); l.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(10)
        col = QVBoxLayout(); col.setSpacing(1); t = QLabel("Você copiou um erro?"); t.setObjectName("ptitle"); self.sub = QLabel(); self.sub.setObjectName("psub"); self.sub.setWordWrap(True)
        col.addWidget(t); col.addWidget(self.sub); top.addWidget(IconBadge("alert", "#e5b94e", 34), 0, Qt.AlignmentFlag.AlignTop); top.addLayout(col, 1); l.addLayout(top)
        row = QHBoxLayout(); row.setSpacing(6); a = QPushButton("Perguntar ao Claude"); a.setObjectName("pmain"); b = QPushButton("Ignorar"); b.setObjectName("pghost")
        for x in (a, b): x.setCursor(Qt.CursorShape.PointingHandCursor); row.addWidget(x)
        l.addLayout(row); a.clicked.connect(lambda: (self.hide(), self.ask.emit())); b.clicked.connect(lambda: (self.hide(), self.ignored.emit()))
        self._t = QTimer(self, singleShot=True); self._t.timeout.connect(self.hide)

    def show_for(self, text: str, ms: int = 12000):
        first = next((x.strip() for x in text.splitlines() if x.strip()), "")
        self.sub.setText(f"{len(text.splitlines())} linhas · {first[:70]}")
        self.adjustSize(); scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(QPoint(scr.right() - self.width() - 16, scr.bottom() - self.height() - 16)); self.show(); self.raise_(); self._t.start(ms)

class ResultPopup(QWidget):
    view = Signal(object); approve = Signal(object); dismissed = Signal(object)

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setFixedWidth(360)
        self.card = QWidget(self); self.card.setObjectName("popup"); self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True); self.setStyleSheet(STYLE)
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(self.card)
        l = QVBoxLayout(self.card); l.setContentsMargins(14, 12, 12, 12); l.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(10); self.badge = IconBadge("check", "#6fbf73", 34)
        col = QVBoxLayout(); col.setSpacing(1); self.title = QLabel(); self.title.setObjectName("ptitle"); self.sub = QLabel(); self.sub.setObjectName("psub"); self.sub.setWordWrap(True)
        col.addWidget(self.title); col.addWidget(self.sub)
        self.x = QPushButton(); self.x.setObjectName("pclose"); self.x.setIcon(icons.icon("close", render.MUTED, 14)); self.x.setCursor(Qt.CursorShape.PointingHandCursor); self.x.setToolTip("Dispensar")
        top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop); top.addLayout(col, 1); top.addWidget(self.x, 0, Qt.AlignmentFlag.AlignTop); l.addLayout(top)
        self.warn = QLabel(); self.warn.setObjectName("pwarn"); self.warn.setWordWrap(True); l.addWidget(self.warn)
        row = QHBoxLayout(); row.setSpacing(6)
        self.b_view = QPushButton("Ver mudanças"); self.b_view.setObjectName("pmain"); self.b_ok = QPushButton(); self.b_ok.setObjectName("pghost"); self.b_no = QPushButton("Dispensar"); self.b_no.setObjectName("pghost")
        for b in (self.b_view, self.b_ok, self.b_no, self.x): b.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.b_view); row.addWidget(self.b_ok); row.addWidget(self.b_no); l.addLayout(row)
        self.task = None; self._t = QTimer(self, singleShot=True); self._t.timeout.connect(self.hide)
        self.b_view.clicked.connect(lambda: (self.hide(), self.view.emit(self.task))); self.b_ok.clicked.connect(lambda: (self.hide(), self.approve.emit(self.task)))
        self.b_no.clicked.connect(self._dismiss); self.x.clicked.connect(self._dismiss)

    def _dismiss(self):
        self.hide(); self.dismissed.emit(self.task)

    def show_task(self, t, flags: list, isolated: bool, ms: int = 25000):
        import os
        self.task = t; nf, ad, de = t.stat
        self.title.setText((t.title if len(t.title) < 40 else t.title[:39] + "…")); self.sub.setText(f"{t.project} · {nf} arquivo{'s' if nf != 1 else ''} +{ad} −{de} · pronto para revisar")
        self.warn.setText(("Atenção: " + "; ".join(flags[:2])) if flags else ""); self.warn.setVisible(bool(flags))
        self.b_ok.setText("Mesclar no projeto" if isolated else "Commitar")
        self.adjustSize(); scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(QPoint(scr.right() - self.width() - 16, scr.bottom() - self.height() - 16)); self.show(); self.raise_(); self._t.start(ms)

    def enterEvent(self, e):
        self._t.stop()

    def leaveEvent(self, e):
        self._t.start(8000)

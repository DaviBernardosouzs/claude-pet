"""Componentes de interface proprios (no lugar dos widgets padrao do Qt): interruptor, seletor e menu."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, QVariantAnimation, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QCheckBox, QMenu, QPushButton, QSizePolicy, QWidget

from . import render

MENU_QSS = f"""
QMenu {{ background:#2b2a28; border:1px solid {render.BORDER}; border-radius:12px; padding:6px; color:{render.TEXT}; font-family:Inter; font-size:12px; }}
QMenu::item {{ padding:7px 18px 7px 12px; border-radius:8px; margin:1px 0; }}
QMenu::item:selected {{ background:#3a3936; }}
QMenu::item:disabled {{ color:#7b7a73; }}
QMenu::separator {{ height:1px; background:{render.BORDER}; margin:5px 8px; }}
QMenu::indicator {{ width:0; }}
"""

TOOLTIP_QSS = f"QToolTip {{ background:#2b2a28; color:{render.TEXT}; border:1px solid {render.BORDER}; border-radius:8px; padding:5px 9px; font-family:Inter; font-size:11px; }}"

def menu(parent=None) -> QMenu:
    """QMenu escuro de cantos redondos (janela sem moldura e translucida para o canto arredondar)."""
    m = QMenu(parent)
    m.setWindowFlags(m.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
    m.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    m.setStyleSheet(MENU_QSS)
    return m

def mark(label: str, on: bool) -> str:
    """Marca o item atual de um menu com um ponto (sem usar o indicador padrao do Qt)."""
    return ("●  " if on else "     ") + label

class Switch(QCheckBox):
    """Interruptor com bolinha deslizante (mesma API do QCheckBox: toggled, setChecked, isChecked, setText)."""
    W, H = 38, 22

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._t = 1.0 if self.isChecked() else 0.0
        self._anim = QVariantAnimation(self, duration=130, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_t", float(v)), self.update()))
        self.toggled.connect(self._go)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def _go(self, on: bool):
        self._anim.stop(); self._anim.setStartValue(self._t); self._anim.setEndValue(1.0 if on else 0.0); self._anim.start()

    def setChecked(self, on: bool):
        super().setChecked(on)
        if not self.isVisible():                       # estado inicial: aplica na hora, sem animar
            self._anim.stop(); self._t = 1.0 if on else 0.0; self.update()

    def sizeHint(self):
        fm = QFontMetrics(self._font())
        return QSize(self.W + (12 + fm.horizontalAdvance(self.text()) if self.text() else 0), max(self.H + 6, fm.height() + 6))

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def _font(self) -> QFont:
        f = QFont("Inter"); f.setPixelSize(12); return f

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        y = (self.height() - self.H) / 2
        off, on = QColor(render.C("#4a4945")), QColor(render.ACCENT)
        t = self._t
        track = QColor(int(off.red() + (on.red() - off.red()) * t), int(off.green() + (on.green() - off.green()) * t), int(off.blue() + (on.blue() - off.blue()) * t))
        if not self.isEnabled():
            track.setAlpha(110)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(track)
        p.drawRoundedRect(QRectF(0, y, self.W, self.H), self.H / 2, self.H / 2)
        r = 8.0
        cx = 3 + r + (self.W - 6 - 2 * r) * t
        p.setBrush(QColor("#ffffff") if self.isEnabled() else QColor(255, 255, 255, 150))
        p.drawEllipse(QPointF(cx, y + self.H / 2), r, r)
        if self.text():
            p.setPen(QColor(render.SOFT) if self.isEnabled() else QColor(render.MUTED)); p.setFont(self._font())
            p.drawText(QRectF(self.W + 12, 0, self.width() - self.W - 12, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())

class Select(QPushButton):
    """Seletor em pilula: abre uma lista escura de cantos redondos (no lugar do QComboBox padrao)."""
    currentIndexChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list = []
        self._i = -1
        self.setObjectName("select"); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"QPushButton#select{{background:{render.PANEL};color:{render.TEXT};border:1px solid {render.BORDER};border-radius:11px;"
                           f"padding:6px 12px;font-family:Inter;font-size:12px;text-align:left;}}QPushButton#select:hover{{border-color:{render.MUTED};}}")
        self.clicked.connect(self._open)

    def addItem(self, text: str, data=None):
        self._items.append((text, data))
        if self._i < 0:
            self._i = 0
        self._sync()

    def clear(self):
        self._items.clear(); self._i = -1; self._sync()

    def count(self): return len(self._items)
    def currentIndex(self): return self._i
    def currentData(self): return self._items[self._i][1] if 0 <= self._i < len(self._items) else None
    def currentText(self): return self._items[self._i][0] if 0 <= self._i < len(self._items) else ""

    def findData(self, data) -> int:
        return next((i for i, (_t, d) in enumerate(self._items) if d == data), -1)

    def setCurrentIndex(self, i: int):
        if 0 <= i < len(self._items) and i != self._i:
            self._i = i; self._sync()
            if not self.signalsBlocked():
                self.currentIndexChanged.emit(i)
        elif 0 <= i < len(self._items):
            self._sync()

    def _sync(self):
        t = self.currentText()
        fm = QFontMetrics(self.font())
        self.setText((fm.elidedText(t, Qt.TextElideMode.ElideRight, 230) if t else "—") + "   ▾")

    def _open(self):
        m = menu(self)
        m.setMinimumWidth(max(self.width(), 160))
        for i, (t, _d) in enumerate(self._items[:200]):
            a = m.addAction(mark(t if len(t) < 60 else t[:59] + "…", i == self._i))
            a.triggered.connect(lambda _=False, i=i: self.setCurrentIndex(i))
        m.exec(self.mapToGlobal(self.rect().bottomLeft() + QPointF(0, 4).toPoint()))

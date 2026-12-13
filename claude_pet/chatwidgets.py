"""Pecas pequenas do chat: barra de contexto e caixa de texto."""
from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter
from PySide6.QtWidgets import QPlainTextEdit, QWidget
from . import render


class CtxBar(QWidget):
    """Barra fina: quanto do contexto ja foi usado (verde, ambar, vermelho). Com resposta em andamento, um brilho corre por ela."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(3); self.pct = 0.0; self.busy = False; self._x = 0.0
        self._t = QTimer(self, interval=33); self._t.timeout.connect(self._step)

    def set_pct(self, pct: float):
        self.pct = max(0.0, min(pct, 100.0)); self.update()

    def set_busy(self, on: bool):
        self.busy = on
        self._t.start() if on else (self._t.stop(), self.update())

    def _step(self):
        self._x = (self._x + 0.018) % 1.3; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setPen(Qt.PenStyle.NoPen)
        p.fillRect(self.rect(), QColor("#33322f"))
        col = "#6fbf73" if self.pct < 60 else "#e5b94e" if self.pct < 80 else "#e5645c"
        p.fillRect(0, 0, int(self.width() * self.pct / 100), self.height(), QColor(col))
        if self.busy:
            w = int(self.width() * 0.3); x = int((self._x - 0.15) * self.width())
            c = QColor(render.ACCENT); c.setAlpha(230)
            p.fillRect(x, 0, w, self.height(), c)

class Composer(QPlainTextEdit):
    submit = Signal()
    delegate = Signal()
    focus_changed = Signal(bool)
    cycle_mode = Signal()
    attach_mime = Signal(object)          # colou uma imagem ou arquivos (Ctrl+V): vira anexo, nao texto

    def canInsertFromMimeData(self, source):
        return super().canInsertFromMimeData(source) or source.hasImage()

    def insertFromMimeData(self, source):
        if source.hasImage() or (source.hasUrls() and any(u.isLocalFile() for u in source.urls())):
            self.attach_mime.emit(source); return
        super().insertFromMimeData(source)

    def focusInEvent(self, e):
        super().focusInEvent(e); self.focus_changed.emit(True)

    def focusOutEvent(self, e):
        super().focusOutEvent(e); self.focus_changed.emit(False)

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() == Qt.Key.Key_Backtab:
            self.cycle_mode.emit(); return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (e.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self.delegate.emit(); return          # Ctrl+Enter: manda para segundo plano
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submit.emit(); return
        super().keyPressEvent(e)

"""Pecas pequenas do chat: barra de contexto e caixa de texto."""
from PySide6.QtCore import QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter
from PySide6.QtWidgets import QInputDialog, QListWidget, QListWidgetItem, QPlainTextEdit, QWidget
from . import icons, render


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
        p.fillRect(self.rect(), QColor(render.C("#33322f")))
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
    recipe_picked = Signal(str)           # escolheu uma receita no menu de /
    attach_mime = Signal(object)          # colou uma imagem ou arquivos (Ctrl+V): vira anexo, nao texto

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.pop = QListWidget(self); self.pop.setWindowFlags(Qt.WindowType.ToolTip); self.pop.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pop.setStyleSheet(f"QListWidget{{background:{render.PANEL};color:{render.TEXT};border:1px solid {render.BORDER};border-radius:10px;padding:4px;font-family:Inter;font-size:12px;outline:none;}}"
                               f"QListWidget::item{{padding:5px 8px;border-radius:6px;}}QListWidget::item:selected{{background:{render.ACCENT};color:#fff;}}")
        self.pop.hide(); self.pop.itemClicked.connect(lambda it: self._pick(it)); self._all: list = []
        self.textChanged.connect(self._slash)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu); self.customContextMenuRequested.connect(self._ctx)

    # ---- menu de '/': prompts salvos e skills
    def _slash(self):
        t = self.toPlainText()
        if not t.startswith("/") or "\n" in t or " " in t.strip():
            self.pop.hide(); return
        from . import slash
        self._all = slash.match(t, slash.entries())
        if not self._all:
            self.pop.hide(); return
        self.pop.clear()
        for kind, name, text, desc in self._all[:8]:
            it = QListWidgetItem(icons.icon({"prompt": "edit", "recipe": "play"}.get(kind, "sparkle"), render.SOFT, 15), name + (f"   —  {desc}" if desc else "")); self.pop.addItem(it)
        self.pop.setCurrentRow(0)
        w = min(self.width(), 560); h = min(8, self.pop.count()) * 30 + 14
        self.pop.resize(w, h); self.pop.move(self.mapToGlobal(self.rect().topLeft()) - QPoint(0, h + 6)); self.pop.show()

    def _pick(self, item=None):
        row = self.pop.row(item) if item is not None else self.pop.currentRow()
        if 0 <= row < len(self._all):
            if self._all[row][0] == "recipe":
                name = self._all[row][1]; self.pop.hide(); self.blockSignals(True); self.clear(); self.blockSignals(False); self.recipe_picked.emit(name); return
            text = self._all[row][2]
            self.pop.hide(); self.blockSignals(True); self.setPlainText(text); self.blockSignals(False)
            c = self.textCursor(); c.movePosition(c.MoveOperation.End); self.setTextCursor(c); self.setFocus()

    def _ctx(self, pos):
        m = self.createStandardContextMenu()
        if self.toPlainText().strip():
            m.addSeparator(); a = m.addAction("Salvar como prompt…")
            def save():
                name, ok = QInputDialog.getText(self, "Salvar como prompt", "Nome (aparece ao digitar / na caixa):")
                if ok:
                    from . import slash
                    slash.save_prompt(name, self.toPlainText())
            a.triggered.connect(save)
        m.exec(self.mapToGlobal(pos))

    def canInsertFromMimeData(self, source):
        return super().canInsertFromMimeData(source) or source.hasImage()

    def insertFromMimeData(self, source):
        if source.hasImage() or (source.hasUrls() and any(u.isLocalFile() for u in source.urls())):
            self.attach_mime.emit(source); return
        super().insertFromMimeData(source)

    def focusInEvent(self, e):
        super().focusInEvent(e); self.focus_changed.emit(True)

    def focusOutEvent(self, e):
        super().focusOutEvent(e); self.focus_changed.emit(False); self.pop.hide()

    def keyPressEvent(self, e: QKeyEvent):
        if self.pop.isVisible():
            k = e.key()
            if k in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                self.pop.setCurrentRow((self.pop.currentRow() + (1 if k == Qt.Key.Key_Down else -1)) % self.pop.count()); return
            if k in (Qt.Key.Key_Tab, Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._pick(); return
            if k == Qt.Key.Key_Escape:
                self.pop.hide(); return
        if e.key() == Qt.Key.Key_Backtab:
            self.cycle_mode.emit(); return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (e.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self.delegate.emit(); return          # Ctrl+Enter: manda para segundo plano
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submit.emit(); return
        super().keyPressEvent(e)

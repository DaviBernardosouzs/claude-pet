"""Acessibilidade: nome para leitores de tela nos botoes so de icone, nos campos de texto e na conversa, mais foco por teclado."""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractButton, QApplication, QLineEdit, QPlainTextEdit, QTextBrowser, QWidget

_F = None

def label(w: QWidget):
    if not w.accessibleName():
        if isinstance(w, QAbstractButton):
            name = w.text().replace("&", "").strip() or w.toolTip().split("  (")[0].strip()
            if name:
                w.setAccessibleName(name)
        elif isinstance(w, (QLineEdit, QPlainTextEdit)) and w.placeholderText():
            w.setAccessibleName(w.placeholderText().split("  (")[0])
    if isinstance(w, QAbstractButton) and w.focusPolicy() == Qt.FocusPolicy.NoFocus:
        w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)          # todo botao alcancavel com Tab
    if isinstance(w, QTextBrowser):
        w.setFocusPolicy(Qt.FocusPolicy.StrongFocus); w.setTextInteractionFlags(w.textInteractionFlags() | Qt.TextInteractionFlag.TextSelectableByKeyboard)

class _Filter(QObject):
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Show and isinstance(obj, QWidget):
            label(obj)
        return False

def install():
    global _F
    if _F is None and QApplication.instance():
        _F = _Filter(QApplication.instance()); QApplication.instance().installEventFilter(_F)

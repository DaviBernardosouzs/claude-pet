"""Janela das decisoes de um projeto: ver, adicionar e apagar."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import decisions, render
from .widgets import SectionHeader, icon_button

class DecisionsDialog(QDialog):
    def __init__(self, parent, cwd: str):
        super().__init__(parent); self.cwd = cwd; self.setWindowTitle("Decisões do projeto"); self.setMinimumWidth(480)
        lay = QVBoxLayout(self); lay.setContentsMargins(18, 16, 18, 14); lay.setSpacing(8)
        t = QLabel(os.path.basename(cwd.rstrip("/")) or cwd); t.setStyleSheet(f"color:{render.TEXT};font-family:'Source Serif 4','Noto Serif',serif;font-size:18px;font-weight:600;")
        sub = QLabel("O que ficou combinado neste projeto. Entra no prompt de toda conversa e de todo agente daqui, para o Claude não reabrir o assunto. "
                     "No chat, digite «# texto» ou «/decidir texto» para salvar sem sair da conversa."); sub.setWordWrap(True); sub.setObjectName("cardSub")
        lay.addWidget(t); lay.addWidget(sub)
        self.box = QVBoxLayout(); self.box.setSpacing(4); wrap = QWidget(); wrap.setLayout(self.box); sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(wrap); sc.setMinimumHeight(180); lay.addWidget(sc, 1)
        row = QHBoxLayout(); self.inp = QLineEdit(); self.inp.setObjectName("search"); self.inp.setPlaceholderText("Nova decisão… (Enter)"); add = QPushButton("Adicionar"); add.setObjectName("primary")
        row.addWidget(self.inp, 1); row.addWidget(add); lay.addLayout(row)
        close = QPushButton("Fechar"); close.setObjectName("ghost"); lay.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        add.clicked.connect(self._add); self.inp.returnPressed.connect(self._add); close.clicked.connect(self.accept); self.refresh()

    def refresh(self):
        while self.box.count():
            w = self.box.takeAt(0).widget()
            if w: w.deleteLater()
        its = decisions.items(self.cwd)
        if not its:
            e = QLabel("Nenhuma decisão ainda."); e.setObjectName("cardSub"); self.box.addWidget(e)
        for i, x in reversed(list(enumerate(its))):
            r = QWidget(); r.setObjectName("trow"); r.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True); h = QHBoxLayout(r); h.setContentsMargins(10, 8, 6, 8)
            c = QVBoxLayout(); c.setSpacing(0); a = QLabel(x["text"]); a.setWordWrap(True); a.setObjectName("cardTitle"); d = QLabel(x["date"]); d.setObjectName("cardSub"); c.addWidget(a); c.addWidget(d)
            b = icon_button("trash", "Apagar esta decisão"); b.clicked.connect(lambda _=False, i=i: (decisions.remove(self.cwd, i), self.refresh()))
            h.addLayout(c, 1); h.addWidget(b); self.box.addWidget(r)
        self.box.addStretch()

    def _add(self):
        if decisions.add(self.cwd, self.inp.text()):
            self.inp.clear(); self.refresh()

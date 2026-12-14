"""Janela do perfil de um projeto: o que muda so nessa pasta (o resto herda do geral)."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QVBoxLayout)

from . import profiles, render
from .ui import Select

INHERIT = "__herdar__"

class ProfileDialog(QDialog):
    def __init__(self, parent, cwd: str, models: list, modes: list, mcp_names: list):
        super().__init__(parent)
        self.cwd = cwd; self.setWindowTitle("Perfil do projeto"); self.setMinimumWidth(460)
        cur = profiles.get(cwd); lay = QVBoxLayout(self); lay.setContentsMargins(18, 16, 18, 14); lay.setSpacing(8)
        t = QLabel(os.path.basename(cwd.rstrip("/")) or cwd); t.setStyleSheet(f"color:{render.TEXT};font-family:'Source Serif 4','Noto Serif',serif;font-size:18px;font-weight:600;")
        sub = QLabel("Vale só nesta pasta e nas de dentro dela. O que ficar em «Herdar do geral» segue as suas preferências de sempre."); sub.setWordWrap(True); sub.setObjectName("cardSub")
        lay.addWidget(t); lay.addWidget(sub)
        self.model = Select(); self.model.addItem("Herdar do geral", INHERIT)
        for v, l in models: self.model.addItem(l, v)
        self.mode = Select(); self.mode.addItem("Herdar do geral", INHERIT)
        for v, l, _d in modes:
            if v != "bypassPermissions":                       # «Sem travas» nunca fica salvo em perfil
                self.mode.addItem(l, v)
        self.chrome = Select(); self.chrome.addItem("Herdar do geral", INHERIT); self.chrome.addItem("Ligado", True); self.chrome.addItem("Desligado", False)
        for sel, key in ((self.model, "model"), (self.mode, "perm_mode"), (self.chrome, "chrome")):
            if key in cur:
                i = sel.findData(cur[key]); sel.setCurrentIndex(max(i, 0))
        for label, w in (("Modelo", self.model), ("Modo de aprovação", self.mode), ("Claude in Chrome", self.chrome)):
            lb = QLabel(label); lb.setObjectName("cardSub"); lay.addWidget(lb); lay.addWidget(w)
        self.custom_mcp = QCheckBox("Escolher quais MCPs ficam ligados neste projeto"); self.custom_mcp.setChecked("mcp_off" in cur)
        self.mcps = QListWidget(); self.mcps.setMaximumHeight(120)
        off = set(cur.get("mcp_off", []))
        for n in mcp_names:
            it = QListWidgetItem(n); it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable); it.setCheckState(Qt.CheckState.Unchecked if n in off else Qt.CheckState.Checked); self.mcps.addItem(it)
        self.mcps.setVisible(self.custom_mcp.isChecked()); self.custom_mcp.toggled.connect(self.mcps.setVisible)
        lay.addWidget(self.custom_mcp); lay.addWidget(self.mcps)
        lb = QLabel("Prompt inicial (somado às instruções do Claude em toda conversa deste projeto)"); lb.setObjectName("cardSub"); lay.addWidget(lb)
        self.prompt = QPlainTextEdit(cur.get("prompt", "")); self.prompt.setPlaceholderText("Ex.: Responda em português. Rode os testes antes de dizer que terminou."); self.prompt.setFixedHeight(84); lay.addWidget(self.prompt)
        row = QHBoxLayout(); self.rm = QPushButton("Remover perfil"); self.rm.setObjectName("ghost"); self.rm.setVisible(bool(cur))
        no = QPushButton("Cancelar"); no.setObjectName("ghost"); ok = QPushButton("Salvar"); ok.setObjectName("primary")
        row.addWidget(self.rm); row.addStretch(); row.addWidget(no); row.addWidget(ok); lay.addLayout(row)
        no.clicked.connect(self.reject); ok.clicked.connect(self._save); self.rm.clicked.connect(self._remove)

    def values(self) -> dict:
        v = {}
        for key, sel in (("model", self.model), ("perm_mode", self.mode), ("chrome", self.chrome)):
            if sel.currentData() != INHERIT:
                v[key] = sel.currentData()
        if self.custom_mcp.isChecked():
            v["mcp_off"] = [self.mcps.item(i).text() for i in range(self.mcps.count()) if self.mcps.item(i).checkState() == Qt.CheckState.Unchecked]
        if self.prompt.toPlainText().strip():
            v["prompt"] = self.prompt.toPlainText().strip()
        return v

    def _save(self):
        profiles.put(self.cwd, self.values()); self.accept()

    def _remove(self):
        profiles.remove(self.cwd); self.accept()

"""Janela para criar ou editar uma receita."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout

from . import recipes, render

class RecipeDialog(QDialog):
    def __init__(self, parent, recipe: dict = None):
        super().__init__(parent); self.setWindowTitle("Receita"); self.setMinimumWidth(520); self.old = recipe["name"] if recipe else ""
        lay = QVBoxLayout(self); lay.setContentsMargins(18, 16, 18, 14); lay.setSpacing(8)
        t = QLabel("Receita"); t.setStyleSheet(f"color:{render.TEXT};font-family:'Source Serif 4','Noto Serif',serif;font-size:18px;font-weight:600;"); lay.addWidget(t)
        sub = QLabel("Um passo por parágrafo (separe com uma linha em branco). Cada passo vira um agente que só roda depois do anterior terminar bem; "
                     "se um falhar, os seguintes são cancelados. Use {texto} para o pet perguntar algo ao rodar."); sub.setWordWrap(True); sub.setObjectName("cardSub"); lay.addWidget(sub)
        self.name = QLineEdit(recipe["name"] if recipe else ""); self.name.setObjectName("search"); self.name.setPlaceholderText("Nome da receita"); lay.addWidget(self.name)
        self.steps = QPlainTextEdit("\n\n".join(recipe["steps"]) if recipe else ""); self.steps.setPlaceholderText("Passo 1…\n\nPasso 2…"); self.steps.setMinimumHeight(190)
        self.steps.setStyleSheet(f"QPlainTextEdit{{background:{render.PANEL};border:1px solid {render.BORDER};border-radius:12px;padding:8px;font-family:Inter;font-size:12px;color:{render.TEXT};}}"); lay.addWidget(self.steps)
        self.err = QLabel(); self.err.setStyleSheet("color:#ff8a80;font-size:11px;"); self.err.hide(); lay.addWidget(self.err)
        row = QHBoxLayout(); no = QPushButton("Cancelar"); no.setObjectName("ghost"); ok = QPushButton("Salvar"); ok.setObjectName("primary"); row.addStretch(); row.addWidget(no); row.addWidget(ok); lay.addLayout(row)
        no.clicked.connect(self.reject); ok.clicked.connect(self._save)

    @staticmethod
    def split(text: str) -> list:
        return [p.strip() for p in text.replace("\r", "").split("\n\n") if p.strip()]

    def _save(self):
        steps = self.split(self.steps.toPlainText())
        if not self.name.text().strip() or not steps:
            self.err.setText("Dê um nome e escreva pelo menos um passo."); self.err.show(); return
        if self.old and self.old != self.name.text().strip():
            recipes.remove(self.old)
        recipes.put(self.name.text(), steps); self.accept()

"""Janela do planejador: descreva a meta, veja o plano, desmarque o que nao quer e rode."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QVBoxLayout

from . import decisions, llm, planner, render

class PlanDialog(QDialog):
    def __init__(self, parent, cwd: str, mgr):
        super().__init__(parent); self.cwd, self.mgr, self.plan = cwd, mgr, []; self.setWindowTitle("Planejar uma meta"); self.setMinimumWidth(560)
        lay = QVBoxLayout(self); lay.setContentsMargins(18, 16, 18, 14); lay.setSpacing(8)
        t = QLabel("Planejar uma meta"); t.setStyleSheet(f"color:{render.TEXT};font-family:'Source Serif 4','Noto Serif',serif;font-size:18px;font-weight:600;"); lay.addWidget(t)
        sub = QLabel("Descreva o que você quer alcançar. O Claude quebra em tarefas encadeadas (uma chamada curta e barata); você revisa e só então os agentes rodam, um depois do outro quando há dependência.")
        sub.setWordWrap(True); sub.setObjectName("cardSub"); lay.addWidget(sub)
        self.goal = QPlainTextEdit(); self.goal.setPlaceholderText("Ex.: Adicionar login com Google ao app, com testes e documentação"); self.goal.setFixedHeight(76)
        self.goal.setStyleSheet(f"QPlainTextEdit{{background:{render.PANEL};border:1px solid {render.BORDER};border-radius:12px;padding:8px;font-family:Inter;font-size:12px;color:{render.TEXT};}}"); lay.addWidget(self.goal)
        self.gen = QPushButton("Gerar plano"); self.gen.setObjectName("primary"); lay.addWidget(self.gen, 0, Qt.AlignmentFlag.AlignLeft)
        self.status = QLabel(); self.status.setObjectName("cardSub"); self.status.setWordWrap(True); lay.addWidget(self.status)
        self.list = QListWidget(); self.list.setMinimumHeight(190); self.list.hide(); lay.addWidget(self.list)
        row = QHBoxLayout(); self.no = QPushButton("Fechar"); self.no.setObjectName("ghost"); self.go = QPushButton("Rodar as tarefas marcadas"); self.go.setObjectName("primary"); self.go.hide()
        row.addStretch(); row.addWidget(self.no); row.addWidget(self.go); lay.addLayout(row)
        self.gen.clicked.connect(self.generate); self.no.clicked.connect(self.reject); self.go.clicked.connect(self.start)
        self._proc = None

    def generate(self):
        goal = self.goal.toPlainText().strip()
        if not goal:
            self.status.setText("Escreva a meta primeiro."); return
        self.gen.setEnabled(False); self.status.setText("Planejando… (uma chamada curta ao Haiku)"); self.list.hide(); self.go.hide()
        ctx = decisions.block(self.cwd) or "(nenhum)"
        self._proc = llm.quick(self, "planejador", planner.PLAN_PROMPT.format(goal=goal[:1500], context=ctx), self._got, model="sonnet")

    def _got(self, text: str):
        self.gen.setEnabled(True)
        try:
            self.plan = planner.parse(text)
        except (ValueError, TypeError, KeyError) as e:
            self.status.setText(f"Não consegui montar o plano ({e}). Tente descrever a meta com mais detalhe."); return
        self.fill()

    def fill(self):
        self.list.clear()
        for i, s in enumerate(self.plan):
            dep = (" · depois de " + ", ".join(str(a + 1) for a in s["after"])) if s["after"] else " · pode rodar já"
            it = QListWidgetItem(f"{i + 1}. {s['title']}{dep}{' · Haiku' if s['simple'] else ''}\n    {s['prompt'][:160]}"); it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable); it.setCheckState(Qt.CheckState.Checked); self.list.addItem(it)
        self.list.show(); self.go.show(); self.status.setText(f"{len(self.plan)} tarefas. Desmarque as que não quer; as que dependem de uma desmarcada rodam sem esperar por ela.")

    def chosen(self) -> list:
        return [i for i in range(self.list.count()) if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def start(self):
        made = planner.run(self.plan, self.cwd, self.mgr, self.chosen()); self.made = made; self.accept()

"""Aba Painel: o que voce e os agentes fizeram nos ultimos 7 dias."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QGridLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from . import llm, render, stats

class DayBars(QWidget):
    """Barras simples: um valor por dia, com o numero em cima."""
    def __init__(self, color: str):
        super().__init__(); self.setFixedHeight(84); self.color = color; self.rows: list = []

    def set_rows(self, rows: list):
        self.rows = rows; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.rows:
            return
        mx = max(max(v for _, v in self.rows), 1); n = len(self.rows); gap = 8; w = (self.width() - gap * (n - 1)) / n; h = self.height() - 34
        for i, (label, v) in enumerate(self.rows):
            x = i * (w + gap); bh = max(h * v / mx, 2 if v else 0)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(self.color if v else render.BORDER)); p.drawRoundedRect(QRectF(x, 16 + h - bh, w, max(bh, 2)), 4, 4)
            p.setPen(QColor(render.SOFT)); p.drawText(QRectF(x - 4, 0, w + 8, 14), Qt.AlignmentFlag.AlignCenter, str(v) if v else "")
            p.setPen(QColor(render.MUTED)); p.drawText(QRectF(x - 4, h + 20, w + 8, 14), Qt.AlignmentFlag.AlignCenter, label)

class DashPanel(QScrollArea):
    def __init__(self, mgr, sessions_provider):
        super().__init__()
        self.mgr, self.sessions_provider = mgr, sessions_provider
        self.setWidgetResizable(True); self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.body = QWidget(); self.lay = QVBoxLayout(self.body); self.lay.setContentsMargins(0, 4, 4, 8); self.lay.setSpacing(8); self.setWidget(self.body)
        mgr.changed.connect(self._maybe)

    def showEvent(self, e):
        super().showEvent(e); self.rebuild()

    def _maybe(self):
        if self.isVisible():
            self.rebuild()

    def _card(self, big: str, small: str):
        w = QWidget(); w.setObjectName("trow"); l = QVBoxLayout(w); l.setContentsMargins(12, 8, 12, 8); l.setSpacing(0)
        a = QLabel(big); a.setStyleSheet(f"color:{render.TEXT};font-family:'Source Serif 4','Noto Serif',serif;font-size:20px;font-weight:600;background:transparent;")
        b = QLabel(small); b.setObjectName("cardSub"); l.addWidget(a); l.addWidget(b); return w

    def _head(self, text: str):
        h = QLabel(text); h.setStyleSheet(f"color:{render.MUTED};font-size:10px;font-weight:700;letter-spacing:1px;margin-top:8px;"); return h

    def rebuild(self):
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w: w.deleteLater()
        days = stats.week(self.mgr.tasks, self.sessions_provider()); tot, today = stats.total(days), days[-1]
        grid = QGridLayout(); grid.setSpacing(8)
        cards = [(str(today.tasks), "agentes prontos hoje"), (stats.hm(today.seconds), "de agentes trabalhando hoje"), (str(tot.tasks), "agentes prontos na semana"),
                 (stats.hm(tot.seconds), "de agentes na semana"), (str(tot.approved), f"resultados aprovados de {tot.tasks}"), (f"US$ {tot.cost:.2f}", "gasto pelos agentes na semana")]
        for i, (big, small) in enumerate(cards):
            grid.addWidget(self._card(big, small), i // 2, i % 2)
        gw = QWidget(); gw.setLayout(grid); self.lay.addWidget(gw)
        for title, key, color in (("AGENTES PRONTOS POR DIA", "tasks", render.ACCENT), ("ARQUIVOS MUDADOS PELOS AGENTES", "files", "#6a9bcc"), ("CONVERSAS COM O CLAUDE", "chats", "#8aa56b")):
            self.lay.addWidget(self._head(title)); b = DayBars(color); b.set_rows([(d.label, getattr(d, key)) for d in days]); self.lay.addWidget(b)
        h = llm.totals()
        note = QLabel(f"Os números vêm do que o pet já guarda: tarefas dos agentes e as suas conversas. Chamadas de apoio do pet: {h['calls']} · US$ {h['cost']:.4f}.")
        note.setWordWrap(True); note.setStyleSheet(f"color:{render.MUTED};font-size:10px;margin-top:6px;"); self.lay.addWidget(note); self.lay.addStretch()

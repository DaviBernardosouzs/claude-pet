"""Aba Painel: o que voce e os agentes fizeram nos ultimos 7 dias."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from . import llm, render, stats
from .widgets import IconBadge, SectionHeader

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
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(self.color if v else render.BORDER)); p.drawRoundedRect(QRectF(x, 16 + h - bh, w, max(bh, 3)), 6, 6)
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

    def _card(self, big: str, small: str, icon: str = "check", color: str = "#d97757"):
        w = QWidget(); w.setObjectName("card"); w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True); l = QHBoxLayout(w); l.setContentsMargins(12, 12, 12, 12); l.setSpacing(10)
        col = QVBoxLayout(); col.setSpacing(0)
        a = QLabel(big); a.setObjectName("bignum"); b = QLabel(small); b.setObjectName("bigsub"); b.setWordWrap(True)
        col.addWidget(a); col.addWidget(b); l.addWidget(IconBadge(icon, color)); l.addLayout(col, 1); return w

    def _head(self, text: str):
        return SectionHeader(text)

    def rebuild(self):
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w: w.deleteLater()
        days = stats.week(self.mgr.tasks, self.sessions_provider()); tot, today = stats.total(days), days[-1]
        grid = QGridLayout(); grid.setSpacing(8)
        cards = [(str(today.tasks), "agentes prontos hoje", "bot", "#d97757"), (stats.hm(today.seconds), "de agentes trabalhando hoje", "clock", "#6a9bcc"),
                 (str(tot.tasks), "agentes prontos na semana", "check", "#6fbf73"), (stats.hm(tot.seconds), "de agentes na semana", "zap", "#e5b94e"),
                 (str(tot.approved), f"aprovados de {tot.tasks}", "review", "#8aa56b"), (f"US$ {tot.cost:.2f}", "gasto pelos agentes (semana)", "chart", "#b49fcc")]
        for i, (big, small, ic, col) in enumerate(cards):
            grid.addWidget(self._card(big, small, ic, col), i // 2, i % 2)
        gw = QWidget(); gw.setLayout(grid); self.lay.addWidget(gw)
        for title, key, color in (("AGENTES PRONTOS POR DIA", "tasks", render.ACCENT), ("ARQUIVOS MUDADOS PELOS AGENTES", "files", "#6a9bcc"), ("CONVERSAS COM O CLAUDE", "chats", "#8aa56b")):
            self.lay.addWidget(self._head(title)); b = DayBars(color); b.set_rows([(d.label, getattr(d, key)) for d in days]); self.lay.addWidget(b)
        h = llm.totals()
        note = QLabel(f"Os números vêm do que o pet já guarda: tarefas dos agentes e as suas conversas. Chamadas de apoio do pet: {h['calls']} · US$ {h['cost']:.4f}.")
        note.setWordWrap(True); note.setStyleSheet(f"color:{render.MUTED};font-size:10px;margin-top:6px;"); self.lay.addWidget(note); self.lay.addStretch()

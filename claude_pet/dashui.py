"""Aba Painel: o que voce e os agentes fizeram nos ultimos 7 dias."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QScrollArea, QToolButton, QVBoxLayout, QWidget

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
    def bind_usage(self, svc):
        self.usage = svc; svc.changed.connect(self._maybe)

    def __init__(self, mgr, sessions_provider):
        super().__init__()
        self.mgr, self.sessions_provider = mgr, sessions_provider
        self.gh = []; self.gh_state = ""; self.gh_at = 0.0
        self.setWidgetResizable(True); self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.body = QWidget(); self.lay = QVBoxLayout(self.body); self.lay.setContentsMargins(0, 4, 4, 8); self.lay.setSpacing(8); self.setWidget(self.body)
        mgr.changed.connect(self._maybe)

    def showEvent(self, e):
        super().showEvent(e); self.rebuild(); self.load_github()

    def load_github(self, force: bool = False):
        """PRs esperando a sua revisao (via `gh`, a sua conta). So consulta ao abrir o Painel e no maximo a cada 10 minutos."""
        import time
        from PySide6.QtCore import QProcess
        from . import github
        if self.gh_state == "loading" or (not force and time.time() - self.gh_at < 600) or not github.available():
            return
        self.gh_state = "loading"
        p = QProcess(self)
        def fin(code, _s, p=p):
            try:
                out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace"); p.deleteLater()
            except RuntimeError:
                return
            self.gh = github.parse_reviews(out) if code == 0 else []; self.gh_state = "ok" if code == 0 else "erro"; self.gh_at = time.time()
            if self.isVisible(): self.rebuild()
        p.finished.connect(fin); p.start("gh", github.REVIEW_ARGS); p.closeWriteChannel()

    def _maybe(self):
        if self.isVisible():
            self.rebuild()

    def _card(self, big: str, small: str, icon: str = "check", color: str = "#d97757"):
        w = QWidget(); w.setObjectName("card"); w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True); l = QHBoxLayout(w); l.setContentsMargins(12, 12, 12, 12); l.setSpacing(10)
        col = QVBoxLayout(); col.setSpacing(0)
        a = QLabel(big); a.setObjectName("bignum"); b = QLabel(small); b.setObjectName("bigsub"); b.setWordWrap(True)
        col.addWidget(a); col.addWidget(b); l.addWidget(IconBadge(icon, color)); l.addLayout(col, 1); return w

    def _usage_card(self):
        """Uso do plano, com o texto exato do /usage do Claude (sessao e semana), barras e o que mais pesa."""
        from . import icons, usage as U
        d = self.usage.data
        w = QWidget(); w.setObjectName("card"); w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        l = QVBoxLayout(w); l.setContentsMargins(14, 12, 14, 12); l.setSpacing(8)
        top = QHBoxLayout(); t = QLabel("USO DO PLANO"); t.setObjectName("sect"); top.addWidget(t); top.addStretch()
        r = QToolButton(); r.setObjectName("iconbtn"); r.setIcon(icons.icon("refresh", render.MUTED, 16)); r.setToolTip("Atualizar agora (consulta o /usage do Claude; não gasta tokens)"); r.setCursor(Qt.CursorShape.PointingHandCursor)
        r.clicked.connect(self.usage.refresh); top.addWidget(r); l.addLayout(top)
        if not d.limits:
            msg = ("Consultando o Claude…" if self.usage.loading else self.usage.error or "Seu plano não informa limites de uso (conta de API ou ainda sem dados).")
            n = QLabel(msg); n.setObjectName("bigsub"); n.setWordWrap(True); l.addWidget(n); return w
        for lim in d.limits:
            row = QLabel(lim.line); row.setObjectName("cardTitle"); row.setWordWrap(True); l.addWidget(row)
            bar = QWidget(); bar.setFixedHeight(10); bar.setStyleSheet(f"background:{render.BG};border-radius:5px;")
            fill = QWidget(bar); fill.setStyleSheet(f"background:{U.level(lim.pct)};border-radius:5px;"); fill.setGeometry(0, 0, 0, 10); bar._fill, bar._pct = fill, lim.pct
            bar.resizeEvent = lambda e, b=bar: b._fill.setGeometry(0, 0, max(8, int(b.width() * b._pct / 100)), 10)
            l.addWidget(bar)
        if d.tips:
            tl = QLabel("O que mais pesa (segundo o Claude):\n" + "\n".join("• " + x for x in d.tips)); tl.setObjectName("bigsub"); tl.setWordWrap(True); l.addWidget(tl)
        import time
        ago = int((time.time() - d.fetched) / 60) if d.fetched else 0
        f = QLabel(f"Mesmos números do /usage do Claude Code · atualizado há {ago} min" if d.fetched else ""); f.setObjectName("bigsub"); l.addWidget(f)
        return w

    def _github_section(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from . import github
        from .agentsui import AgentRow
        if not github.available() or self.gh_state in ("", "erro") and not self.gh:
            return
        self.lay.addWidget(SectionHeader("GITHUB · ESPERANDO A SUA REVISÃO", len(self.gh) if self.gh_state == "ok" else None))
        if self.gh_state == "loading" and not self.gh:
            n = QLabel("Consultando o GitHub…"); n.setObjectName("bigsub"); self.lay.addWidget(n); return
        if not self.gh:
            n = QLabel("Nenhum pull request esperando a sua revisão."); n.setObjectName("bigsub"); self.lay.addWidget(n); return
        for pr in self.gh[:8]:
            ref = {"repo": pr["repo"], "kind": "pr", "number": pr["number"], "url": pr["url"]}
            acts = [("Abrir no navegador", lambda u=pr["url"]: QDesktopServices.openUrl(QUrl(u)))]
            if getattr(self, "review_cb", None):
                acts.append(("Revisar com um agente", lambda r=ref: self.review_cb(r)))
            self.lay.addWidget(AgentRow("◆", "#6a9bcc", pr["title"], f"{pr['repo']}#{pr['number']}", actions=acts))

    def _head(self, text: str):
        return SectionHeader(text)

    def rebuild(self):
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w: w.deleteLater()
        days = stats.week(self.mgr.tasks, self.sessions_provider()); tot, today = stats.total(days), days[-1]
        if getattr(self, "usage", None) is not None:
            self.lay.addWidget(self._usage_card())
        self._github_section()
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

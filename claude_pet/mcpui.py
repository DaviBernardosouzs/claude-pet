"""Aba Conexoes: os MCPs que o proprio Claude Code oferece (seus, de plugins e conectores do claude.ai)."""
import time

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Qt, Signal
from PySide6.QtWidgets import QLabel, QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import icons, mcps, profiles, render
from .agentsui import AgentRow
from .widgets import EmptyState, SectionHeader
from .settings import Settings
from .term import open_in_terminal

class McpService(QObject):
    """Roda `claude mcp ...` sem travar a interface. A lista leva alguns segundos (o Claude testa cada conexao)."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.items: list = []
        self.loading = False
        self.error = ""
        self.stamp = 0.0

    def run(self, args: list, done=None):
        p = QProcess(self)
        env = QProcessEnvironment.systemEnvironment(); env.insert("CLAUDE_PET_CHILD", "1"); env.insert("NO_COLOR", "1"); p.setProcessEnvironment(env)
        def fin(code, _s, p=p):
            try:
                out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace"); err = bytes(p.readAllStandardError()).decode("utf-8", "replace")
                if done: done(code == 0, out, err)
                p.deleteLater()
            except RuntimeError:
                pass
        p.finished.connect(fin); p.start("claude", args); p.closeWriteChannel()

    def refresh(self):
        if self.loading:
            return
        self.loading = True; self.changed.emit()
        def got(ok, out, err):
            self.loading = False
            if ok or out.strip():
                self.items = mcps.parse_list(out); self.error = "" if self.items else "O Claude não listou nenhum servidor."
            else:
                self.error = (err or "falha ao listar").strip()[:160]
            self.stamp = time.time(); self.changed.emit()
        self.run(["mcp", "list"], got)

    def add(self, name: str, cmd: list, done):
        self.run(mcps.add_args(name, cmd), lambda ok, out, err: (done(ok, (err or out).strip()[:200]), self.refresh()))

    def remove(self, name: str, done):
        self.run(["mcp", "remove", "-s", "user", name], lambda ok, out, err: (done(ok, (err or out).strip()[:200]), self.refresh()))

class McpPanel(QScrollArea):
    changed = Signal()          # o conjunto ligado/desligado mudou: o chat reinicia na proxima mensagem
    toast = Signal(str)

    def __init__(self, settings: Settings, cwd_provider=lambda: ""):
        super().__init__()
        self.cwd_provider = cwd_provider; self.settings = settings; self.svc = McpService(); self.loaded = False
        self.setWidgetResizable(True); self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.body = QWidget(); self.lay = QVBoxLayout(self.body); self.lay.setContentsMargins(0, 4, 4, 8); self.lay.setSpacing(2)
        self.setWidget(self.body)
        self.svc.changed.connect(self.rebuild)

    def showEvent(self, e):
        super().showEvent(e)
        if not self.loaded or time.time() - self.svc.stamp > 120:
            self.loaded = True; self.svc.refresh()
        self.rebuild()

    def _label(self, text, style=""):
        l = QLabel(text); l.setWordWrap(True); l.setStyleSheet(style or f"color:{render.SOFT};font-family:Inter;font-size:11px;"); return l

    def _head(self, text):
        return SectionHeader(text)

    def rebuild(self):
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w: w.deleteLater()
        info = self._label("Os MCPs ligam o Claude a outros serviços (docs, agenda, e-mail, navegador…). Cada um que fica ligado coloca as ferramentas dele "
                                       "no contexto, então desligue o que você não usa: o chat do pet fica mais leve. Desligar aqui vale só para o pet; o seu Claude Code não muda.",
                           f"color:{render.SOFT};font-family:Inter;font-size:11px;background:#2d2c2a;border:1px solid {render.BORDER};border-radius:14px;padding:10px 12px;")
        self.lay.addWidget(info)
        if self.svc.loading and not self.svc.items:
            self.lay.addWidget(EmptyState("vazio-conexoes", "Verificando as conexões…", "Leva alguns segundos: o Claude testa cada uma."))
        elif self.svc.error and not self.svc.items:
            self.lay.addWidget(self._label("Não consegui listar: " + self.svc.error, f"color:{render.ACCENT};font-size:11px;"))
        configured = [m for m in self.svc.items if m.configured]
        if configured:
            self.lay.addWidget(self._head("SUAS CONEXÕES" + ("  ·  verificando…" if self.svc.loading else "")))
        for m in configured:
            self.lay.addWidget(self._row(m))
        have = {m.name for m in self.svc.items if m.configured}
        offer = [(n, d, c) for n, d, c in mcps.CATALOG if n not in have]
        if offer:
            self.lay.addWidget(self._head("ADICIONAR"))
            for n, d, c in offer:
                self.lay.addWidget(AgentRow("＋", render.MUTED, n, d, actions=[("Adicionar…", lambda n=n, c=c: self._add(n, c))]))
        self.lay.addWidget(self._label("Conectores do claude.ai (Google Drive, Slack, Notion…) se gerenciam em claude.ai/settings/connectors; depois de conectar, aparecem aqui.",
                                       f"color:{render.MUTED};font-size:10px;margin-top:8px;"))
        b = QPushButton("Atualizar"); b.setObjectName("ghost"); b.setCursor(Qt.CursorShape.PointingHandCursor); b.clicked.connect(self.svc.refresh); b.setFixedWidth(100)
        b.setIcon(icons.icon("refresh", render.SOFT, 15)); self.lay.addWidget(b); self.lay.addStretch()

    def _row(self, m):
        off = m.name in (profiles.get_pref(self.settings, self.cwd_provider(), "mcp_off") or [])
        sub = f"{mcps.STATE_LABEL.get(m.state, m.state)} · {m.kind}" + (f" · {m.target}" if m.target else "")
        acts = []
        if m.state == "needs-auth":
            acts.append(("Entrar…", lambda n=m.name: self._login(n)))
        if m.removable:
            acts.append(("Remover…", lambda n=m.name: self._remove(n)))
        return AgentRow("●", mcps.STATE_COLOR.get(m.state, "#9c9a92"), m.title, sub, actions=acts, switch=(not off, lambda on, n=m.name: self._toggle(n, on)), dim=off)

    def _toggle(self, name: str, on: bool):
        cwd = self.cwd_provider(); cur = [n for n in (profiles.get_pref(self.settings, cwd, "mcp_off") or []) if n != name]
        profiles.set_pref(self.settings, cwd, "mcp_off", cur if on else cur + [name]); self.changed.emit()
        self.toast.emit(f"{name}: {'ligado' if on else 'desligado'} no pet (vale na próxima mensagem)")

    def _login(self, name: str):
        if not open_in_terminal(["claude", "mcp", "login", name]):
            QMessageBox.information(self, "Entrar", f"Rode no seu terminal:\n\n  claude mcp login {name}")

    def _add(self, name: str, cmd: list):
        box = QMessageBox(self); box.setWindowTitle("Adicionar MCP"); box.setIcon(QMessageBox.Icon.Question)
        box.setText(f"Adicionar «{name}» ao seu Claude Code?\n\nIsto grava no seu Claude (para todos os projetos) e, quando for usado, roda no seu computador:\n\n  {' '.join(cmd)}\n\n"
                    "É um pacote de terceiros baixado do npm. Confira o nome antes de aceitar.")
        ok = box.addButton("Adicionar", QMessageBox.ButtonRole.AcceptRole); box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole); box.exec()
        if box.clickedButton() is ok:
            self.svc.add(name, cmd, lambda good, info, n=name: self.toast.emit(f"{n} adicionado" if good else f"Não consegui adicionar {n}: {info}"))

    def _remove(self, name: str):
        if QMessageBox.question(self, "Remover MCP", f"Remover «{name}» do seu Claude Code (todos os projetos)?") == QMessageBox.StandardButton.Yes:
            self.svc.remove(name, lambda good, info, n=name: self.toast.emit(f"{n} removido" if good else f"Não consegui remover {n}: {info}"))

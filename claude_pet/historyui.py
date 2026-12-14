"""Painel de historico: agentes, recentes, projetos, memoria, plugins e economia."""
import os
from PySide6.QtCore import QEvent, QSize, Qt, Signal
from .settings import Settings
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QPushButton, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget
from . import history, icons, render
from .tasks import Task, TaskManager
from .agentsui import AgentsPanel
from .pluginsui import PluginsPanel
from .mcpui import McpPanel
from .dashui import DashPanel
from .widgets import EmptyState
from .economy import EconomyPanel


AVATARS = ["#d97757", "#6a9bcc", "#8aa56b", "#b49fcc", "#c9a24d", "#d98aa0", "#5fb3a5"]

def _avatar(name: str, size: int = 38) -> QLabel:
    col = AVATARS[sum(map(ord, name)) % len(AVATARS)]
    a = QLabel((name[:1] or "?").upper()); a.setAlignment(Qt.AlignmentFlag.AlignCenter); a.setFixedSize(size, size)
    a.setStyleSheet(f"background:{col}33; color:{col}; border-radius:{size // 3}px; font-family:Inter; font-size:{int(size * 0.42)}px; font-weight:700;")
    return a

def _card(title: str, sub: str, name: str, chevron: bool = True) -> QWidget:
    w = QWidget(); w.setObjectName("card")
    row = QHBoxLayout(w); row.setContentsMargins(6, 4, 8, 4); row.setSpacing(12)
    row.addWidget(_avatar(name))
    col = QVBoxLayout(); col.setSpacing(1)
    t = QLabel(title); t.setObjectName("cardTitle"); u = QLabel(sub); u.setObjectName("cardSub")
    col.addWidget(t); col.addWidget(u); row.addLayout(col, 1)
    if chevron:
        c = QLabel("›"); c.setObjectName("chev"); row.addWidget(c)
    for x in w.findChildren(QWidget):
        x.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return w

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]

def _bucket(ts: float) -> str:
    """Hoje | Ontem | Esta semana | Este mês | <Mês de AAAA>. Cada dia cai em um só grupo."""
    import datetime as dt
    day = dt.date.fromtimestamp(ts); today = dt.date.today(); d = (today - day).days
    if d <= 0: return "Hoje"
    if d == 1: return "Ontem"
    if d <= 7: return "Esta semana"
    if (day.year, day.month) == (today.year, today.month): return "Este mês"
    return f"{MESES[day.month - 1].capitalize()} de {day.year}"

class HistoryPanel(QWidget):
    open_session = Signal(object, object)   # projeto, sessao
    new_chat_in = Signal(object)            # projeto
    open_memory = Signal(str, str)          # titulo, caminho
    open_terminal = Signal(object)          # projeto
    open_task_sig = Signal(object)          # Task
    open_profile = Signal(str)              # cwd do projeto
    open_decisions = Signal(str)

    def __init__(self, settings: Settings, mgr: TaskManager, cwd_provider):
        super().__init__()
        self.settings = settings
        self.projects: list = []
        self.mem_filter = None
        self.tasks_panel = AgentsPanel(mgr, cwd_provider)
        self.tasks_panel.open_task.connect(self.open_task_sig)
        self.plugins_panel = PluginsPanel()
        self.mcp_panel = McpPanel(settings, cwd_provider)
        self.dash_panel = DashPanel(mgr, lambda: [s.mtime for pr in self.projects for s in pr.sessions])
        self.dash_panel.review_cb = lambda ref: mgr.add(__import__("claude_pet.github", fromlist=["x"]).review_prompt(ref), cwd_provider(), title=f"Revisar PR #{ref['number']} · {ref['repo']}")
        self.economy_panel = EconomyPanel(cwd_provider)
        self.mode = "tasks"                 # tasks | recent | projects | memory | plugins
        self.current = None                 # projeto aberto na aba Projetos
        self.search = QLineEdit(); self.search.setObjectName("search"); self.search.setPlaceholderText("Buscar…"); self.search.addAction(icons.icon("search", render.MUTED, 16), QLineEdit.ActionPosition.LeadingPosition)
        self.tabs = {}; self.tab_labels = {}
        tabs = QHBoxLayout(); tabs.setContentsMargins(4, 4, 4, 4); tabs.setSpacing(2)
        ICON = {"tasks": "bot", "recent": "clock", "projects": "folder", "memory": "book", "plugins": "blocks", "mcp": "plug", "dash": "chart", "economy": "zap"}
        for key, label in (("tasks", "Agentes"), ("recent", "Recentes"), ("projects", "Projetos"), ("memory", "Memória"), ("plugins", "Plugins"), ("mcp", "Conexões"), ("dash", "Painel"), ("economy", "Economia")):
            b = QPushButton(); b.setObjectName("tab"); b.setCheckable(True); b.setCursor(Qt.CursorShape.PointingHandCursor); b.setToolTip(label); b.setAccessibleName(label)
            b.setIconSize(QSize(17, 17)); b.clicked.connect(lambda _=False, k=key: self.set_mode(k)); self.tabs[key] = b; self.tab_labels[key] = (label, ICON[key]); tabs.addWidget(b)
        tabs.addStretch()
        self.tabbar = QFrame(); self.tabbar.setObjectName("tabbar"); self.tabbar.setLayout(tabs); self.tabbar.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.list = QListWidget(); self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        lay = QVBoxLayout(self); lay.setContentsMargins(14, 6, 14, 10); lay.setSpacing(8)
        # cabecalho da pagina do projeto
        self.detail = QWidget(); self.detail.setObjectName("detail")
        self.back_b = QPushButton(" Todos os projetos"); self.back_b.setObjectName("back"); self.back_b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.d_av = QHBoxLayout(); self.d_title = QLabel(); self.d_title.setObjectName("cardTitle"); self.d_sub = QLabel(); self.d_sub.setObjectName("cardSub")
        self.d_new = QPushButton("  Novo chat"); self.d_new.setObjectName("primary")
        self.d_mem = QPushButton("Memória"); self.d_mem.setObjectName("ghost")
        self.d_term = QPushButton("  Terminal"); self.d_term.setObjectName("ghost")
        self.d_prof = QPushButton("  Perfil"); self.d_prof.setObjectName("ghost")
        self.d_dec = QPushButton("  Decisões"); self.d_dec.setObjectName("ghost")
        for b, ic, col in ((self.d_new, "plus", "#ffffff"), (self.d_mem, "book", render.SOFT), (self.d_term, "terminal", render.SOFT), (self.d_prof, "sparkle", render.SOFT), (self.d_dec, "check", render.SOFT), (self.back_b, "chevron-left", render.MUTED)):
            b.setCursor(Qt.CursorShape.PointingHandCursor); b.setIcon(icons.icon(ic, col, 16)); b.setIconSize(QSize(16, 16))
        dl = QVBoxLayout(self.detail); dl.setContentsMargins(14, 12, 14, 12); dl.setSpacing(10)
        top = QHBoxLayout(); top.setSpacing(12); top.addLayout(self.d_av)
        tc = QVBoxLayout(); tc.setSpacing(1); tc.addWidget(self.d_title); tc.addWidget(self.d_sub); top.addLayout(tc, 1)
        acts = QHBoxLayout(); acts.setSpacing(8); acts.addWidget(self.d_new); acts.addWidget(self.d_mem); acts.addWidget(self.d_term); acts.addWidget(self.d_prof); acts.addWidget(self.d_dec); acts.addStretch()
        dl.addLayout(top); dl.addLayout(acts); self.detail.hide()
        self.back_b.hide()
        self.back_b.clicked.connect(self._back)
        self.d_new.clicked.connect(lambda: self.new_chat_in.emit(self.current))
        self.d_mem.clicked.connect(self._project_memory)
        self.d_term.clicked.connect(lambda: self.open_terminal.emit(self.current))
        self.d_prof.clicked.connect(lambda: self.open_profile.emit(self.current.cwd)); self.d_dec.clicked.connect(lambda: self.open_decisions.emit(self.current.cwd))
        self.empty_w = EmptyState("vazio-historico", ""); self.empty_w.hide()
        lay.addWidget(self.tabbar); lay.addWidget(self.search); lay.addWidget(self.back_b); lay.addWidget(self.detail); lay.addWidget(self.list, 1); lay.addWidget(self.empty_w, 1); lay.addWidget(self.tasks_panel, 1); lay.addWidget(self.plugins_panel, 1); lay.addWidget(self.mcp_panel, 1); lay.addWidget(self.dash_panel, 1); lay.addWidget(self.economy_panel, 1)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu); self.list.customContextMenuRequested.connect(self._context)
        self.search.textChanged.connect(self.populate); self.list.itemClicked.connect(self._clicked); self.list.itemActivated.connect(self._clicked)
        self.search.installEventFilter(self); self.search.returnPressed.connect(self._first_item)

    def eventFilter(self, obj, ev):
        if obj is self.search and ev.type() == QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Down:
            self._first_item(select_only=True); return True
        return super().eventFilter(obj, ev)

    def _first_item(self, select_only: bool = False):
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.flags() & Qt.ItemFlag.ItemIsSelectable and it.data(Qt.ItemDataRole.UserRole):
                self.list.setCurrentRow(i); self.list.setFocus()
                if not select_only: self._clicked(it)
                return

    def set_mode(self, mode: str):
        self.mode = mode; self.current = None; self.mem_filter = None; self.populate()

    def reload(self):
        self.projects = history.projects(); self.populate()

    def _back(self):
        if self.mode == "memory" and self.mem_filter is not None:
            self.current = self.mem_filter; self.mem_filter = None; self.mode = "projects"
        else:
            self.current = None
        self.populate()

    def _project_memory(self):
        self.mem_filter = self.current; self.current = None; self.mode = "memory"; self.populate()

    def _show_detail(self):
        pr = self.current
        while self.d_av.count():
            w = self.d_av.takeAt(0).widget()
            if w: w.deleteLater()
        self.d_av.addWidget(_avatar(pr.name, 46))
        self.d_title.setText(pr.name)
        n, m = len(pr.sessions), len(pr.memory)
        self.d_sub.setText(f"{pr.cwd.replace(str(history.pathlib.Path.home()), '~')}\n{n} {'chat' if n == 1 else 'chats'} · {m} {'memória' if m == 1 else 'memórias'}")
        self.d_mem.setText(f"Memória ({m})"); self.d_mem.setEnabled(m > 0)

    def _head(self, text: str):
        h = QListWidgetItem(text)
        f = h.font(); f.setPointSizeF(8.5); f.setBold(True); h.setFont(f)
        h.setForeground(Qt.GlobalColor.gray); h.setFlags(Qt.ItemFlag.ItemIsEnabled); self.list.addItem(h)

    def _action(self, text: str, data):
        a = QListWidgetItem(text); a.setData(Qt.ItemDataRole.UserRole, data); a.setForeground(Qt.GlobalColor.white); self.list.addItem(a)

    def _session_rows(self, rows, with_project: bool):
        """rows = [(projeto, sessao)] ordenadas da mais nova para a mais antiga; abre um grupo a cada mudanca de periodo."""
        label, n = None, 0
        pins = [(pr, sess) for pr, sess in rows if sess.id in self.settings.pinned]
        if pins:
            self._head("FIXADAS")
            for pr, sess in sorted(pins, key=lambda t: self.settings.pinned.index(t[1].id)):
                sub = f"{pr.name} · {history.ago(sess.mtime)}" if with_project else history.ago(sess.mtime)
                it = QListWidgetItem(icons.icon("pin", render.ACCENT, 14), f"{sess.title[:68]}\n{sub}"); it.setData(Qt.ItemDataRole.UserRole, ("session", pr, sess)); self.list.addItem(it)
            rows = [(pr, sess) for pr, sess in rows if sess.id not in self.settings.pinned]
        for pr, sess in rows:
            b = _bucket(sess.mtime)
            if b != label:
                label, n = b, 0; self._head(b.upper())
            if n >= 100:
                continue
            n += 1
            sub = f"{pr.name} · {history.ago(sess.mtime)}" if with_project else history.ago(sess.mtime)
            it = QListWidgetItem(f"{sess.title[:70]}\n{sub}"); it.setData(Qt.ItemDataRole.UserRole, ("session", pr, sess))
            self.list.addItem(it)

    def populate(self):
        q = self.search.text().strip().lower()
        for k, b in self.tabs.items():
            b.setChecked(k == self.mode); label, ic = self.tab_labels[k]
            b.setText(label if k == self.mode else ""); b.setIcon(icons.icon(ic, render.ACCENT if k == self.mode else render.MUTED, 17, 1.9))     # so a aba aberta mostra o nome: cabe todas na barra
        is_tasks, is_plugins, is_eco, is_mcp, is_dash = self.mode == "tasks", self.mode == "plugins", self.mode == "economy", self.mode == "mcp", self.mode == "dash"
        self.tasks_panel.setVisible(is_tasks); self.plugins_panel.setVisible(is_plugins); self.economy_panel.setVisible(is_eco); self.mcp_panel.setVisible(is_mcp); self.dash_panel.setVisible(is_dash)
        self.list.setVisible(not (is_tasks or is_plugins or is_eco or is_mcp or is_dash)); self.search.setVisible(not (is_tasks or is_plugins or is_eco or is_mcp or is_dash))
        if is_plugins or is_eco or is_mcp or is_dash:
            self.detail.hide(); self.back_b.hide(); return
        if is_tasks:
            self.detail.hide(); self.back_b.hide()
            self.tasks_panel.reload(self.projects)
            return
        self.list.clear()
        in_detail = self.mode == "projects" and self.current is not None
        self.detail.setVisible(in_detail); self.back_b.setVisible(in_detail or (self.mode == "memory" and self.mem_filter is not None))
        self.back_b.setText(" Todos os projetos" if in_detail else " Voltar ao projeto")
        if in_detail:
            self._show_detail()
        home = str(history.pathlib.Path.home())
        if self.mode == "recent":
            rows = sorted(((pr, s) for pr in self.projects for s in pr.sessions
                           if not q or q in s.title.lower() or q in pr.name.lower()), key=lambda t: t[1].mtime, reverse=True)
            self._session_rows(rows, True)
        elif self.mode == "projects" and self.current is None:
            for pr in self.projects:
                if q and q not in pr.name.lower() and q not in pr.cwd.lower():
                    continue
                n = len(pr.sessions); m = len(pr.memory)
                meta = f"{pr.cwd.replace(home, '~')}\n{n} {'chat' if n == 1 else 'chats'} · {m} {'memória' if m == 1 else 'memórias'}" + (f" · {history.ago(pr.latest)}" if pr.latest else "")
                it = QListWidgetItem(); it.setData(Qt.ItemDataRole.UserRole, ("project", pr))
                path, stats = meta.split("\n")
                card = _card(pr.name, f"{stats}", pr.name)
                it.setSizeHint(QSize(0, 58)); self.list.addItem(it); self.list.setItemWidget(it, card)
                it.setToolTip(path)
        elif self.mode == "projects":
            pr = self.current
            rows = [(pr, s) for s in pr.sessions if not q or q in s.title.lower()]
            self._session_rows(rows, False)
        else:
            for pr in self.projects:
                if self.mem_filter is not None and pr is not self.mem_filter:
                    continue
                rows = [m for m in pr.memory if not q or q in m[0].lower() or q in pr.name.lower()]
                if not rows:
                    continue
                self._head(f"{pr.name.upper()}   ·   {pr.cwd.replace(home, '~')}")
                for title, path in rows:
                    it = QListWidgetItem(title); it.setData(Qt.ItemDataRole.UserRole, ("memory", title, path)); self.list.addItem(it)
        if self.list.count() == 0:
            self._show_empty(q)
        else:
            self.empty_w.hide(); self.list.show()

    def _show_empty(self, q: str):
        """Lista vazia: mascote e uma frase que diz o que fazer, em vez de um 'nada encontrado' seco."""
        scene, title, hint = {"recent": ("vazio-historico", "Nenhuma conversa ainda", "As conversas do Claude Code aparecem aqui, a de hoje no topo."),
                              "projects": ("vazio-historico", "Nenhum projeto ainda", "Os projetos aparecem depois que você usa o Claude Code em uma pasta."),
                              "memory": ("vazio-memoria", "Nenhuma memória ainda", "As memórias que o Claude guarda por projeto aparecem aqui.")}.get(self.mode, ("vazio-historico", "Nada por aqui", ""))
        if q:
            title, hint = f"Nada encontrado para «{q[:30]}»", "Tente outra palavra."
        new = EmptyState(scene, title, hint); self.layout().replaceWidget(self.empty_w, new); self.empty_w.deleteLater(); self.empty_w = new; self.layout().setStretchFactor(new, 1)
        self.list.hide(); self.empty_w.show()

    def _context(self, pos):
        it = self.list.itemAt(pos); d = it.data(Qt.ItemDataRole.UserRole) if it else None
        if not d or d[0] != "session":
            return
        pr, sess = d[1], d[2]
        pinned = sess.id in self.settings.pinned
        m = menu(self)
        m.addAction("Abrir").triggered.connect(lambda: self.open_session.emit(pr, sess))
        m.addAction("Renomear…").triggered.connect(lambda: self._rename(sess))
        m.addAction("Desafixar" if pinned else "Fixar no topo").triggered.connect(lambda: self._pin(sess, not pinned))
        m.addSeparator()
        m.addAction("Mover para a lixeira…").triggered.connect(lambda: self._trash(sess))
        m.exec(self.list.viewport().mapToGlobal(pos))

    def _rename(self, sess):
        from PySide6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getText(self, "Renomear conversa", "Novo nome:", text=sess.title)
        if ok and text.strip() and history.rename_session(sess.path, text):
            self.reload()

    def _pin(self, sess, on: bool):
        cur = [i for i in self.settings.pinned if i != sess.id]
        self.settings.pinned = ([sess.id] + cur) if on else cur
        self.settings.save(); self.populate()

    def _trash(self, sess):
        from PySide6.QtCore import QFile
        from PySide6.QtWidgets import QMessageBox
        if QMessageBox.question(self, "Mover para a lixeira", f"Mover a conversa «{sess.title[:60]}» para a lixeira?\n\nEla some do histórico do Claude, mas dá para restaurar pela lixeira do sistema.") != QMessageBox.StandardButton.Yes:
            return
        if QFile.moveToTrash(str(sess.path)):
            self.settings.pinned = [i for i in self.settings.pinned if i != sess.id]; self.settings.save(); self.reload()
        else:
            QMessageBox.warning(self, "Lixeira", "Não consegui mover para a lixeira. A conversa continua no lugar.")

    def _clicked(self, it):
        d = it.data(Qt.ItemDataRole.UserRole)
        if not d:
            return
        if d[0] == "session":
            self.open_session.emit(d[1], d[2])
        elif d[0] == "new":
            self.new_chat_in.emit(d[1])
        elif d[0] == "memory":
            self.open_memory.emit(d[1], d[2])
        elif d[0] == "project":
            self.current = d[1]; self.search.clear(); self.populate()

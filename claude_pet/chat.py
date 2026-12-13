"""Chat no estilo do Claude: roda `claude -p` em streaming e renderiza markdown."""
import json, os, shutil
from PySide6.QtCore import QEvent, QObject, QProcess, QProcessEnvironment, QSize, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QColor, QDesktopServices, QImage, QTextDocument, QFont, QKeyEvent, QKeySequence, QPainter, QShortcut
from .settings import Settings
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QCheckBox, QComboBox, QGridLayout, QInputDialog, QMenu, QFrame, QLineEdit, QListWidget, QScrollArea, QSlider, QListWidgetItem, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

from . import history, render, sprites
from .runner import ClaudeRunner, RunnerAsk
from .tasks import Task, TaskManager, templates
from .agentsui import AgentsPanel
from .pluginsui import PluginsPanel
from .economy import EconomyPanel
from .ui import MENU_QSS, Select, Switch, mark, menu
from .ux import Toast
from . import gitutil, llm
from .hook import describe

ACTIONS = [
    ("Explicar", "Explique de forma clara e curta, em português: {ref}"),
    ("Resumir", "Resuma em poucos pontos objetivos: {ref}"),
    ("Revisar", "Revise e aponte problemas, riscos e correções concretas: {ref}"),
    ("Traduzir", "Traduza para o português (se já estiver em português, para o inglês): {ref}"),
    ("Salvar no cérebro", "Use o skill save para guardar no meu cérebro do Obsidian o que for importante de: {ref}"),
    ("Perguntar…", ""),
]

class CtxBar(QWidget):
    """Barra fina: quanto do contexto ja foi usado (verde, ambar, vermelho). Com resposta em andamento, um brilho corre por ela."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(3); self.pct = 0.0; self.busy = False; self._x = 0.0
        self._t = QTimer(self, interval=33); self._t.timeout.connect(self._step)

    def set_pct(self, pct: float):
        self.pct = max(0.0, min(pct, 100.0)); self.update()

    def set_busy(self, on: bool):
        self.busy = on
        self._t.start() if on else (self._t.stop(), self.update())

    def _step(self):
        self._x = (self._x + 0.018) % 1.3; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setPen(Qt.PenStyle.NoPen)
        p.fillRect(self.rect(), QColor("#33322f"))
        col = "#6fbf73" if self.pct < 60 else "#e5b94e" if self.pct < 80 else "#e5645c"
        p.fillRect(0, 0, int(self.width() * self.pct / 100), self.height(), QColor(col))
        if self.busy:
            w = int(self.width() * 0.3); x = int((self._x - 0.15) * self.width())
            c = QColor(render.ACCENT); c.setAlpha(230)
            p.fillRect(x, 0, w, self.height(), c)

SUGGESTIONS = [
    ("Explicar este projeto", "Explique este projeto em até 10 linhas: o que é, como roda e onde fica cada parte importante."),
    ("Revisar o que mudou (git)", "Rode git status e git diff e revise as mudanças: aponte bugs, riscos e o que falta testar. Não altere nada."),
    ("Resumir o que fiz hoje", "Olhe os commits e arquivos modificados hoje neste projeto e escreva um resumo curto do que foi feito e do que ficou pendente."),
    ("Achar e corrigir um bug", "Procure o bug mais provável neste projeto, explique a causa raiz e proponha a menor correção. Não altere nada antes de eu aprovar."),
]

IMPROVE = ("Reescreva o pedido abaixo como um prompt claro e específico para um assistente de programação. "
           "Mantenha a intenção e o idioma. Acrescente só o que faltar: objetivo, contexto relevante, restrições e como saber que está pronto. "
           "Seja enxuto (no máximo 8 linhas). Responda SOMENTE com o prompt reescrito, sem comentários.\n\nPedido original:\n<<<\n{t}\n>>>")

HANDOFF = ("Escreva uma nota de passagem de bastão desta conversa, para eu continuar em uma conversa nova com o contexto limpo. "
           "Em português, no máximo 25 linhas, com: objetivo, o que já foi feito (arquivos e decisões), estado atual, problemas abertos e próximos passos exatos. "
           "Não faça mais nada além de escrever a nota.")

class Composer(QPlainTextEdit):
    submit = Signal()
    delegate = Signal()
    focus_changed = Signal(bool)
    cycle_mode = Signal()

    def focusInEvent(self, e):
        super().focusInEvent(e); self.focus_changed.emit(True)

    def focusOutEvent(self, e):
        super().focusOutEvent(e); self.focus_changed.emit(False)

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() == Qt.Key.Key_Backtab:
            self.cycle_mode.emit(); return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (e.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self.delegate.emit(); return          # Ctrl+Enter: manda para segundo plano
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submit.emit(); return
        super().keyPressEvent(e)

QSS = f"""
QWidget#root {{ background:{render.BG}; }}
QLabel#title {{ color:{render.TEXT}; font-family:Inter; font-size:13px; font-weight:600; }}
QLabel#sub {{ color:{render.MUTED}; font-family:Inter; font-size:11px; }}
QPushButton.flat {{ background:transparent; color:{render.MUTED}; border:1px solid transparent; border-radius:9px; padding:0; min-width:32px; max-width:32px; min-height:32px; max-height:32px; font-size:13px; }}
QPushButton.flat:hover {{ background:{render.PANEL}; color:{render.TEXT}; }}
QPushButton.flat:focus {{ border:1px solid {render.ACCENT}; color:{render.TEXT}; }}
QPushButton.flat[on="true"] {{ color:{render.ACCENT}; background:#3a2a24; }}
QPushButton:focus {{ outline:none; }}
QPushButton#tab:hover {{ color:{render.TEXT}; background:#2e2d2b; }}
QPushButton#tab:focus, QPushButton#chip:focus, QPushButton#mchip:focus, QPushButton#act:focus, QPushButton#tmpl:focus, QPushButton#ghost:focus, QPushButton#run:focus, QPushButton#warnbtn:focus {{ border:1px solid {render.ACCENT}; }}
QLineEdit:focus {{ border:1px solid {render.ACCENT}; }}
QFrame#composer[focus="true"] {{ border:1px solid {render.ACCENT}; }}
QPushButton[sug="true"] {{ background:{render.PANEL}; color:{render.SOFT}; border:1px solid {render.BORDER}; border-radius:11px; padding:8px 12px; font-family:Inter; font-size:12px; text-align:left; }}
QPushButton[sug="true"]:hover, QPushButton[sug="true"]:focus {{ border-color:{render.ACCENT}; color:{render.TEXT}; }}
QTextBrowser {{ background:{render.BG}; border:none; color:{render.SOFT}; selection-background-color:{render.ACCENT}; }}
QScrollBar:vertical {{ background:transparent; width:8px; margin:2px; }}
QScrollBar::handle:vertical {{ background:#4a4945; border-radius:3px; min-height:28px; }}
QScrollBar::handle:vertical:hover {{ background:#5c5b56; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
QLineEdit#search {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:12px; padding:7px 12px; color:{render.TEXT}; font-family:Inter; font-size:12px; }}
QPushButton#tab {{ background:transparent; color:{render.MUTED}; border:none; border-radius:10px; padding:5px 6px; font-family:Inter; font-size:11px; }}
QPushButton#tab:checked {{ background:{render.PANEL}; color:{render.TEXT}; }}
QListWidget {{ background:{render.BG}; border:none; outline:none; font-family:Inter; font-size:12px; }}
QListWidget::item {{ padding:8px 10px; border-radius:10px; color:{render.SOFT}; }}
QListWidget::item:hover {{ background:#2e2d2b; }}
QListWidget::item:selected {{ background:{render.PANEL}; color:{render.TEXT}; }}
QWidget#card {{ background:transparent; border-radius:12px; }}
QLabel#cardTitle {{ color:{render.TEXT}; font-family:Inter; font-size:13px; font-weight:600; }}
QLabel#cardSub {{ color:{render.MUTED}; font-family:Inter; font-size:11px; }}
QLabel#chev {{ color:{render.MUTED}; font-size:16px; }}
QWidget#detail {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:14px; }}
QPushButton#primary {{ background:{render.ACCENT}; color:#fff; border:none; border-radius:10px; padding:7px 14px; font-family:Inter; font-size:12px; font-weight:600; }}
QPushButton#primary:hover {{ background:#e8896a; }}
QPushButton#ghost {{ background:transparent; color:{render.SOFT}; border:1px solid {render.BORDER}; border-radius:10px; padding:7px 12px; font-family:Inter; font-size:12px; }}
QPushButton#ghost:hover {{ border-color:{render.ACCENT}; color:{render.TEXT}; }}
QPushButton#back {{ background:transparent; color:{render.MUTED}; border:none; text-align:left; padding:2px 0; font-family:Inter; font-size:12px; }}
QPushButton#back:hover {{ color:{render.TEXT}; }}
QLabel#sect {{ color:{render.MUTED}; font-family:Inter; font-size:10px; font-weight:700; letter-spacing:1px; }}
QPushButton#chip {{ background:{render.PANEL}; color:{render.SOFT}; border:1px solid {render.BORDER}; border-radius:10px; padding:7px 12px; font-family:Inter; font-size:12px; }}
QPushButton#chip:hover {{ border-color:{render.ACCENT}; }}
QPushButton#chip:checked {{ background:#3a2a24; border-color:{render.ACCENT}; color:{render.TEXT}; }}
QCheckBox {{ color:{render.SOFT}; font-family:Inter; font-size:12px; spacing:10px; padding:3px 0; }}
QCheckBox::indicator {{ width:34px; height:20px; border-radius:10px; background:#4a4945; }}
QCheckBox::indicator:checked {{ background:{render.ACCENT}; }}
QSlider::groove:horizontal {{ height:4px; background:#4a4945; border-radius:2px; }}
QSlider::sub-page:horizontal {{ background:{render.ACCENT}; border-radius:2px; }}
QSlider::handle:horizontal {{ background:#fff; width:14px; height:14px; margin:-5px 0; border-radius:7px; }}
QComboBox {{ background:{render.PANEL}; color:{render.TEXT}; border:1px solid {render.BORDER}; border-radius:10px; padding:5px 10px; font-family:Inter; font-size:12px; }}
QComboBox QAbstractItemView {{ background:{render.PANEL}; color:{render.TEXT}; selection-background-color:{render.ACCENT}; border:1px solid {render.BORDER}; }}
QPushButton#mchip {{ background:transparent; color:{render.MUTED}; border:1px solid {render.BORDER}; border-radius:10px; padding:3px 10px; font-family:Inter; font-size:11px; }}
QPushButton#mchip:hover {{ color:{render.TEXT}; border-color:{render.MUTED}; }}
QPushButton#mchip[danger="true"] {{ color:#ff8a80; border-color:#a8453f; }}
QPushButton#mchip[on="true"] {{ color:{render.ACCENT}; border-color:{render.ACCENT}; }}
QDialog {{ background:{render.BG}; }}
QDialog QLabel {{ color:{render.SOFT}; font-family:Inter; font-size:12px; }}
QDialog QLineEdit {{ background:{render.PANEL}; color:{render.TEXT}; border:1px solid {render.BORDER}; border-radius:10px; padding:7px 10px; font-family:Inter; font-size:12px; }}
QDialog QPushButton {{ background:#3a3936; color:{render.TEXT}; border:none; border-radius:10px; padding:7px 16px; font-family:Inter; font-size:12px; font-weight:600; min-width:64px; }}
QDialog QPushButton:hover {{ background:{render.ACCENT}; color:#fff; }}
QPushButton#frow {{ background:transparent; color:{render.SOFT}; border:1px solid transparent; border-radius:8px; padding:3px 6px; text-align:left; font-family:'JetBrains Mono','Noto Sans Mono',monospace; font-size:11px; }}
QPushButton#frow:hover, QPushButton#frow:focus {{ background:#2e2d2b; border-color:{render.BORDER}; color:{render.TEXT}; }}
QFrame#attach {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:14px; }}
QLabel#attname {{ color:{render.TEXT}; font-family:Inter; font-size:12px; font-weight:600; }}
QLabel#attsub {{ color:{render.MUTED}; font-family:Inter; font-size:10px; }}
QPushButton#act {{ background:#3a3936; color:{render.TEXT}; border:none; border-radius:9px; padding:6px 10px; font-family:Inter; font-size:11px; font-weight:600; }}
QPushButton#act:hover {{ background:{render.ACCENT}; color:#fff; }}
QPushButton#attx {{ background:transparent; color:{render.MUTED}; border:none; font-size:12px; padding:0 4px; }}
QPushButton#attx:hover {{ color:{render.TEXT}; }}
QPushButton#tmpl {{ background:{render.PANEL}; color:{render.SOFT}; border:1px solid {render.BORDER}; border-radius:9px; padding:5px 8px; font-family:Inter; font-size:11px; text-align:left; }}
QPushButton#tmpl:hover {{ border-color:{render.ACCENT}; color:{render.TEXT}; }}
QPushButton#run {{ background:{render.ACCENT}; color:#fff; border:none; border-radius:10px; padding:7px 14px; font-family:Inter; font-size:12px; font-weight:700; }}
QPushButton#run:hover {{ background:#e8896a; }}
QLabel#stat {{ color:{render.MUTED}; font-family:Inter; font-size:11px; }}
QWidget#trow {{ background:transparent; border-radius:12px; }}
QWidget#trow:hover {{ background:#2e2d2b; }}
QFrame#warnbar {{ background:#3a2f24; border:1px solid #6a4a2e; border-radius:12px; }}
QLabel#warntxt {{ color:{render.SOFT}; font-family:Inter; font-size:11px; }}
QPushButton#warnbtn {{ background:{render.ACCENT}; color:#fff; border:none; border-radius:9px; padding:5px 10px; font-family:Inter; font-size:11px; font-weight:700; }}
QPushButton#warnbtn:hover {{ background:#e8896a; }}
QPushButton#spark {{ background:transparent; color:{render.MUTED}; border:none; font-size:15px; padding:0 4px; }}
QPushButton#spark:hover {{ color:{render.ACCENT}; }}
QFrame#composer {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:16px; }}
QPlainTextEdit {{ background:transparent; border:none; color:{render.TEXT}; font-family:Inter; font-size:13px; }}
QPushButton#send {{ background:{render.ACCENT}; color:#fff; border:none; border-radius:15px; font-size:15px; font-weight:700; }}
QPushButton#send:disabled {{ background:#4a4945; color:#8a8880; }}
QPushButton#send:hover:!disabled {{ background:#e8896a; }}
"""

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

    def __init__(self, settings: Settings, mgr: TaskManager, cwd_provider):
        super().__init__()
        self.projects: list = []
        self.mem_filter = None
        self.tasks_panel = AgentsPanel(mgr, cwd_provider)
        self.tasks_panel.open_task.connect(self.open_task_sig)
        self.plugins_panel = PluginsPanel()
        self.economy_panel = EconomyPanel(cwd_provider)
        self.mode = "tasks"                 # tasks | recent | projects | memory | plugins
        self.current = None                 # projeto aberto na aba Projetos
        self.search = QLineEdit(); self.search.setObjectName("search"); self.search.setPlaceholderText("Buscar…")
        self.tabs = {}
        tabs = QHBoxLayout()
        for key, label in (("tasks", "Agentes"), ("recent", "Recentes"), ("projects", "Projetos"), ("memory", "Memória"), ("plugins", "Plugins"), ("economy", "Economia")):
            b = QPushButton(label); b.setObjectName("tab"); b.setCheckable(True); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_mode(k)); self.tabs[key] = b; tabs.addWidget(b)
        tabs.addStretch()
        self.list = QListWidget(); self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        lay = QVBoxLayout(self); lay.setContentsMargins(14, 6, 14, 10); lay.setSpacing(8)
        # cabecalho da pagina do projeto
        self.detail = QWidget(); self.detail.setObjectName("detail")
        self.back_b = QPushButton("‹  Todos os projetos"); self.back_b.setObjectName("back"); self.back_b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.d_av = QHBoxLayout(); self.d_title = QLabel(); self.d_title.setObjectName("cardTitle"); self.d_sub = QLabel(); self.d_sub.setObjectName("cardSub")
        self.d_new = QPushButton("＋  Novo chat"); self.d_new.setObjectName("primary")
        self.d_mem = QPushButton("Memória"); self.d_mem.setObjectName("ghost")
        self.d_term = QPushButton(">_  Terminal"); self.d_term.setObjectName("ghost")
        for b in (self.d_new, self.d_mem, self.d_term, self.back_b):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        dl = QVBoxLayout(self.detail); dl.setContentsMargins(14, 12, 14, 12); dl.setSpacing(10)
        top = QHBoxLayout(); top.setSpacing(12); top.addLayout(self.d_av)
        tc = QVBoxLayout(); tc.setSpacing(1); tc.addWidget(self.d_title); tc.addWidget(self.d_sub); top.addLayout(tc, 1)
        acts = QHBoxLayout(); acts.setSpacing(8); acts.addWidget(self.d_new); acts.addWidget(self.d_mem); acts.addWidget(self.d_term); acts.addStretch()
        dl.addLayout(top); dl.addLayout(acts); self.detail.hide()
        self.back_b.hide()
        self.back_b.clicked.connect(self._back)
        self.d_new.clicked.connect(lambda: self.new_chat_in.emit(self.current))
        self.d_mem.clicked.connect(self._project_memory)
        self.d_term.clicked.connect(lambda: self.open_terminal.emit(self.current))
        lay.addWidget(self.search); lay.addLayout(tabs); lay.addWidget(self.back_b); lay.addWidget(self.detail); lay.addWidget(self.list, 1); lay.addWidget(self.tasks_panel, 1); lay.addWidget(self.plugins_panel, 1); lay.addWidget(self.economy_panel, 1)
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
            b.setChecked(k == self.mode)
        is_tasks, is_plugins, is_eco = self.mode == "tasks", self.mode == "plugins", self.mode == "economy"
        self.tasks_panel.setVisible(is_tasks); self.plugins_panel.setVisible(is_plugins); self.economy_panel.setVisible(is_eco)
        self.list.setVisible(not (is_tasks or is_plugins or is_eco)); self.search.setVisible(not (is_tasks or is_plugins or is_eco))
        if is_plugins or is_eco:
            self.detail.hide(); self.back_b.hide(); return
        if is_tasks:
            self.detail.hide(); self.back_b.hide()
            self.tasks_panel.reload(self.projects)
            return
        self.list.clear()
        in_detail = self.mode == "projects" and self.current is not None
        self.detail.setVisible(in_detail); self.back_b.setVisible(in_detail or (self.mode == "memory" and self.mem_filter is not None))
        self.back_b.setText("‹  Todos os projetos" if in_detail else "‹  Voltar ao projeto")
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
            e = QListWidgetItem("Nada encontrado."); e.setFlags(Qt.ItemFlag.NoItemFlags); self.list.addItem(e)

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

class ChatWindow(QWidget):
    expand_terminal = Signal()
    typing_changed = Signal(str)  # "thinking" | "typing" | "idle" | "error"

    settings_changed = Signal()
    context_warning = Signal(float)
    computer_changed = Signal(bool)

    def __init__(self, runner: ClaudeRunner, settings: Settings | None = None):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("root")
        self.runner = runner
        self.messages: list[dict] = []
        self.status = ""
        self._stick = True
        self.setFixedSize(440, 600)
        self.setStyleSheet(QSS)

        # cabecalho
        title = QLabel("Claude"); title.setObjectName("title")
        self.sub = QLabel(""); self.sub.setObjectName("sub")
        tcol = QVBoxLayout(); tcol.setSpacing(0); tcol.addWidget(title); tcol.addWidget(self.sub)
        def flat(txt, tip):
            b = QPushButton(txt); b.setProperty("class", "flat"); b.setToolTip(tip); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setAccessibleName(tip.split("  (")[0]); b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setStyleSheet("")  # usa a regra de classe
            return b
        self.hist_b = flat("☰", "Chats, tarefas, projetos e plugins  (Ctrl+K)")
        new_b, term_b = flat("＋", "Novo chat  (Ctrl+N)"), flat(">_", "Continuar no terminal")
        self.new_b, self.term_b = new_b, term_b
        self.min_b, self.max_b, close_b = flat("—", "Minimizar  (Esc)"), flat("▢", "Maximizar"), flat("✕", "Fechar")
        self.pin_b = flat("⊙", "Fixar aberto: não minimiza ao clicar fora"); self.pin_b.setCheckable(True)
        head = QHBoxLayout(); head.setContentsMargins(12, 10, 10, 4); head.setSpacing(2)
        head.addWidget(self.hist_b); head.addLayout(tcol); head.addStretch()
        for b in (new_b, term_b, self.pin_b, self.min_b, self.max_b, close_b):
            head.addWidget(b)

        # conversa
        self.view = QTextBrowser(); self.view.setOpenLinks(False); self.view.anchorClicked.connect(self._anchor); self.view.setAccessibleName("Conversa")
        self.doc: str | None = None
        self.view.document().setDocumentMargin(16)
        self.view.verticalScrollBar().valueChanged.connect(self._on_scroll)

        # caixa de texto
        from PySide6.QtWidgets import QFrame
        box = QFrame(); box.setObjectName("composer")
        self.input = Composer(); self.input.setPlaceholderText("Responder…  (Ctrl+Enter: segundo plano)")
        self.input.setFixedHeight(40); self.input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.send_b = QPushButton("↑"); self.send_b.setObjectName("send"); self.send_b.setFixedSize(30, 30)
        self.send_b.setCursor(Qt.CursorShape.PointingHandCursor); self.send_b.setEnabled(False)
        self.spark_b = QPushButton("✨"); self.spark_b.setObjectName("spark"); self.spark_b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.spark_b.setToolTip("Melhorar o prompt (reescreve de forma clara e específica antes de enviar)")
        row = QHBoxLayout(box); row.setContentsMargins(14, 6, 8, 6); row.addWidget(self.input, 1)
        row.addWidget(self.spark_b, 0, Qt.AlignmentFlag.AlignBottom); row.addWidget(self.send_b, 0, Qt.AlignmentFlag.AlignBottom)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.settings = settings or Settings.load()
        self.toast = Toast(self)
        self.tasks = TaskManager(self.settings)
        self.view.viewport().installEventFilter(self)
        self.sug_box = QWidget(self.view.viewport()); sl = QVBoxLayout(self.sug_box); sl.setContentsMargins(0, 0, 0, 0); sl.setSpacing(6)
        for label, prompt in SUGGESTIONS:
            b = QPushButton(label); b.setProperty("sug", "true"); b.setCursor(Qt.CursorShape.PointingHandCursor); b.setAccessibleName(label)
            b.clicked.connect(lambda _=False, pr=prompt, lb=label: self._send_text(pr, shown=lb)); sl.addWidget(b)
        self.history = HistoryPanel(self.settings, self.tasks, lambda: self.runner.cwd)
        self.history.open_task_sig.connect(self.open_task)
        self.tasks.notice.connect(lambda m: self.toast.show_msg(m, ms=5000))
        self.tasks.changed.connect(lambda: self.chg_task and self._show_changes(self.chg_task))
        self.history.tasks_panel.toast.connect(lambda t, a, cb: self.toast.show_msg(t, a, cb))
        self.history.plugins_panel.changed.connect(self.runner.restart_next)
        self.history.economy_panel.plugin_changed.connect(self.runner.restart_next)
        QTimer.singleShot(2500, self.history.plugins_panel.preload)      # catalogo pronto antes de voce abrir a aba
        self.stack = QStackedWidget(); self.stack.addWidget(self.view); self.stack.addWidget(self.history)
        self.ctx_bar = CtxBar()
        lay.addLayout(head); lay.addWidget(self.ctx_bar); lay.addWidget(self.stack, 1)
        self.composer_wrap = QWidget(); wrap = QVBoxLayout(self.composer_wrap); wrap.setContentsMargins(14, 6, 14, 14); wrap.setSpacing(6)
        self.model_b = QPushButton(); self.chrome_b = QPushButton("Chrome"); self.mode_b = QPushButton(); self.pc_b = QPushButton("🖱 PC")
        self.computer = False                      # controle do PC: so por conversa, sempre comeca desligado
        for b in (self.model_b, self.chrome_b, self.mode_b, self.pc_b):
            b.setObjectName("mchip"); b.setCursor(Qt.CursorShape.PointingHandCursor)
        chips = QHBoxLayout(); chips.setSpacing(6)
        for b in (self.model_b, self.chrome_b, self.mode_b, self.pc_b):
            chips.addWidget(b)
        chips.addStretch()
        self.att = None                                    # anexo atual: {"kind","ref","label","sub"}
        self.att_box = QFrame(); self.att_box.setObjectName("attach"); self.att_box.hide()
        al = QVBoxLayout(self.att_box); al.setContentsMargins(12, 8, 8, 10); al.setSpacing(6)
        top = QHBoxLayout(); self.att_name = QLabel(); self.att_name.setObjectName("attname"); self.att_sub = QLabel(); self.att_sub.setObjectName("attsub")
        col = QVBoxLayout(); col.setSpacing(0); col.addWidget(self.att_name); col.addWidget(self.att_sub)
        x = QPushButton("✕"); x.setObjectName("attx"); x.setCursor(Qt.CursorShape.PointingHandCursor); x.clicked.connect(self.clear_attachment)
        top.addLayout(col, 1); top.addWidget(x, 0, Qt.AlignmentFlag.AlignTop); al.addLayout(top)
        grid = QGridLayout(); grid.setSpacing(6)
        for i, (label, _tpl) in enumerate(ACTIONS):
            b = QPushButton(label); b.setObjectName("act"); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, l=label: self.run_action(l)); grid.addWidget(b, i // 3, i % 3)
        al.addLayout(grid)
        self.bg_chk = Switch("Rodar em segundo plano"); al.addWidget(self.bg_chk)
        self.warn_box = QFrame(); self.warn_box.setObjectName("warnbar"); self.warn_box.hide()
        wl = QHBoxLayout(self.warn_box); wl.setContentsMargins(12, 8, 8, 8); wl.setSpacing(8)
        self.warn_txt = QLabel(); self.warn_txt.setObjectName("warntxt"); self.warn_txt.setWordWrap(True)
        self.warn_btn = QPushButton("Passar o bastão"); self.warn_btn.setObjectName("warnbtn"); self.warn_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        wx = QPushButton("✕"); wx.setObjectName("attx"); wx.setCursor(Qt.CursorShape.PointingHandCursor)
        wl.addWidget(self.warn_txt, 1); wl.addWidget(self.warn_btn); wl.addWidget(wx)
        wx.clicked.connect(self._dismiss_warn); self.warn_btn.clicked.connect(self.handoff)
        self._warned = 0; self._handoff = False
        self._pinned = False; self._unread = False; self._activity = ""; self._drag = None; self._drag_moved = False
        self.chg_task = None
        self.chg_box = QFrame(); self.chg_box.setObjectName("attach"); self.chg_box.hide()
        cl = QVBoxLayout(self.chg_box); cl.setContentsMargins(12, 9, 10, 10); cl.setSpacing(4)
        self.chg_head = QLabel(); self.chg_head.setObjectName("attname")
        self.chg_note = QLabel(); self.chg_note.setObjectName("attsub"); self.chg_note.setWordWrap(True)
        self.chg_files = QVBoxLayout(); self.chg_files.setSpacing(0)
        self.chg_diff_b = QPushButton("Ver diff"); self.chg_copy_b = QPushButton("Copiar"); self.chg_commit_b = QPushButton("Commitar")
        for b_ in (self.chg_diff_b, self.chg_copy_b, self.chg_commit_b):
            b_.setObjectName("act"); b_.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chg_commit_b.setToolTip("Commita só os arquivos que o agente mudou, depois de você confirmar na caixa Sim/Não")
        rowb = QHBoxLayout(); rowb.setSpacing(6); rowb.addWidget(self.chg_diff_b); rowb.addWidget(self.chg_copy_b); rowb.addWidget(self.chg_commit_b); rowb.addStretch()
        cl.addWidget(self.chg_head); cl.addLayout(self.chg_files); cl.addWidget(self.chg_note); cl.addLayout(rowb)
        self.chg_diff_b.clicked.connect(lambda: self._chg_diff("")); self.chg_copy_b.clicked.connect(self._chg_copy); self.chg_commit_b.clicked.connect(self._chg_commit)
        wrap.addWidget(self.chg_box); wrap.addWidget(self.warn_box); wrap.addWidget(self.att_box); wrap.addLayout(chips); wrap.addWidget(box)
        lay.addWidget(self.composer_wrap)
        self._collapsed = False; self._big = False
        self._was_active = False       # so minimiza ao perder o foco depois de ter tido
        self._size_n = (440, 600); self._size_big = (720, 840); self._size_min = (440, 54)

        new_b.clicked.connect(self.new_chat); term_b.clicked.connect(self.expand_terminal); close_b.clicked.connect(self.hide)
        self.spark_b.clicked.connect(self.improve_prompt); runner.usage.connect(self._on_usage)
        self.pc_b.clicked.connect(self.toggle_computer)
        for b_ in (self.model_b, self.chrome_b, self.mode_b, self.pc_b, self.spark_b, self.send_b):
            b_.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.model_b.clicked.connect(self._model_menu); self.mode_b.clicked.connect(self._mode_menu); self.chrome_b.clicked.connect(self._toggle_chrome)
        self._apply_to_runner()
        self.hist_b.clicked.connect(self.toggle_history)
        self.history.open_session.connect(self.open_session); self.history.new_chat_in.connect(self.new_chat_in)
        self.history.open_memory.connect(self.open_memory); self.history.open_terminal.connect(self.terminal_in)
        self.min_b.clicked.connect(self.toggle_minimize); self.max_b.clicked.connect(self.toggle_maximize)
        self.comp_box = box
        self.input.focus_changed.connect(self._composer_focus); self.input.cycle_mode.connect(self._cycle_mode)
        self.input.setAccessibleName("Mensagem para o Claude"); self.send_b.setAccessibleName("Enviar"); self.spark_b.setAccessibleName("Melhorar o prompt")
        self.pin_b.toggled.connect(self._set_pin)
        for seq, fn in (("Esc", self._escape), ("Ctrl+K", self.toggle_history), ("Ctrl+N", self.new_chat), ("Ctrl+L", lambda: self.input.setFocus())):
            sc = QShortcut(QKeySequence(seq), self); sc.setContext(Qt.ShortcutContext.WindowShortcut); sc.activated.connect(fn)
        self.input.delegate.connect(self._delegate_input); self.input.submit.connect(self._send); self.send_b.clicked.connect(self._send_or_stop)
        self.input.textChanged.connect(self._on_text)
        runner.delta.connect(self._on_delta); runner.tool.connect(self._on_tool)
        runner.started.connect(self._on_started); runner.finished.connect(self._on_finished)

        self._render_timer = QTimer(self, singleShot=True, interval=50); self._render_timer.timeout.connect(self._render)
        self._first = True
        self._label()
        self._render()

    # ---- eficiencia: contexto, custo, passar o bastao, melhorar prompt
    def _on_usage(self, u: dict):
        pct = 100.0 * u["ctx"] / u["window"] if u["window"] else 0.0
        self.ctx_bar.set_pct(pct); self._label()
        if pct >= 85 and self._warned < 2:
            self._warned = 2; self._show_warn(pct, urgent=True)
        elif pct >= 70 and self._warned < 1:
            self._warned = 1; self._show_warn(pct, urgent=False)

    def _show_warn(self, pct: float, urgent: bool):
        self.warn_txt.setText(f"Contexto em {pct:.0f}%. " + ("Está quase cheio: o Claude fica mais lento, mais caro e perde detalhes. " if urgent
                              else "Conversas muito longas ficam mais caras e menos precisas. ") + "Resumir e continuar num chat limpo?")
        self.warn_box.show(); self.context_warning.emit(pct)

    def _dismiss_warn(self):
        self.warn_box.hide()

    def handoff(self):
        """Pede uma nota de passagem de bastao e continua num chat novo, com o contexto limpo."""
        if self.runner.busy:
            return
        self.warn_box.hide(); self._handoff = True
        self._send_text(HANDOFF, shown="↪ Passar o bastão: resumir e continuar em chat novo")

    def _finish_handoff(self):
        note = ""
        if self.messages and self.messages[-1]["role"] == "assistant":
            note = "\n".join(t for k, t in self.messages[-1]["parts"] if k == "text").strip()
        if not note:
            return
        self.runner.reset(); self.ctx_bar.set_pct(0); self._warned = 0
        self.messages = [{"role": "assistant", "parts": [("text", "**Nota de passagem de bastão**\n\n" + note)]}]
        self._send_text("Contexto da conversa anterior (nota de passagem de bastão):\n\n" + note +
                        "\n\nContinue a partir daí. Confirme em uma linha o que entendeu e aguarde o meu próximo pedido.",
                        shown="↪ Continuando com o contexto limpo")

    def improve_prompt(self):
        text = self.input.toPlainText().strip()
        if not text or getattr(self, "_improving", None):
            return
        self.spark_b.setText("…"); self.spark_b.setEnabled(False)
        def done(out):
            self._improving = None; self.spark_b.setText("✨"); self.spark_b.setEnabled(True)
            if out:
                self.input.selectAll(); self.input.insertPlainText(out)      # Ctrl+Z desfaz
                self.input.setFocus()
            else:
                self.toast.show_msg("Não consegui melhorar o prompt agora", ms=3000)
        self._improving = llm.quick(self, "melhorar-prompt", IMPROVE.format(t=text), done)

    # ---- anexos: arquivo, pasta, imagem, texto ou link soltos no bichinho
    def attach(self, kind: str, ref: str, label: str, sub: str = ""):
        """ref = trecho que entra no prompt ('o arquivo `/x`', 'o texto abaixo: ...')."""
        self.att = {"kind": kind, "ref": ref, "label": label, "sub": sub}
        self.att_name.setText(label if len(label) <= 46 else label[:45] + "…"); self.att_sub.setText(sub)
        self.att_box.show(); self._enter_chat()
        if self._collapsed:
            self.toggle_minimize()
        self.input.setFocus()

    def clear_attachment(self):
        self.att = None; self.att_box.hide()

    def run_action(self, label: str):
        if self.runner.busy or not self.att:
            return
        tpl = dict(ACTIONS)[label]
        if not tpl:                                  # "Perguntar…": so foca a caixa; o anexo vai junto
            self.input.setFocus(); return
        prompt = tpl.format(ref=self.att["ref"])
        if self.bg_chk.isChecked():
            self.clear_attachment(); self.delegate(prompt); return
        self._send_text(prompt, shown=f"{label}: {self.att['label']}")

    def _compose_with_attachment(self, text: str) -> str:
        return f"{text}\n\nContexto anexado: {self.att['ref']}" if self.att else text

    # ---- modelo, Claude in Chrome e modo de permissao do chat
    MODELS = [("", "Padrão do Claude Code"), ("fable", "Fable"), ("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku")]
    MODES = [("", "Padrão do Claude Code", "segue a sua configuração do Claude Code"),
             ("manual", "Perguntar sempre", "pede a sua aprovação a cada ação"),
             ("acceptEdits", "Aceitar edições", "edita arquivos sem perguntar e pergunta o resto"),
             ("plan", "Só planejar", "lê e propõe um plano, sem alterar nada"),
             ("auto", "Automático", "o Claude decide o que é seguro e pergunta o resto"),
             ("dontAsk", "Não perguntar", "nega tudo o que não estiver liberado"),
             ("bypassPermissions", "Sem travas", "faz tudo sem perguntar: perigoso, vale só nesta conversa")]
    CYCLE = ["", "manual", "acceptEdits", "plan", "auto"]          # Shift+Tab, como no Claude Code

    def _apply_to_runner(self):
        st, r = self.settings, self.runner
        self.session_mode = getattr(self, "session_mode", "")            # 'Sem travas' nunca e salvo: vale so ate fechar o pet
        r.model, r.chrome, r.mode = st.model, st.chrome, (self.session_mode or st.perm_mode)
        r.computer = self.computer
        self.pc_b.setText("🖱 PC ligado" if self.computer else "🖱 PC")
        self.pc_b.setProperty("danger", "true" if self.computer else "false"); self.pc_b.style().unpolish(self.pc_b); self.pc_b.style().polish(self.pc_b)
        self.pc_b.setToolTip("O Claude está vendo a tela e pode mexer no mouse e no teclado, com a sua aprovação a cada ação. Clique para desligar." if self.computer
                             else "Deixar o Claude ver a tela e mexer no mouse e no teclado, com a sua aprovação a cada ação")
        names = dict(self.MODELS)
        short = lambda t: "Padrão" if t.startswith("Padrão") else t
        self.model_b.setText("Modelo: " + short(names.get(st.model) or st.model) + " ▾")
        eff = self.session_mode or st.perm_mode
        self.mode_b.setText("Modo: " + short({v: l for v, l, _ in self.MODES}.get(eff, eff)) + (" ⚠" if eff == "bypassPermissions" else "") + " ▾")
        self.mode_b.setProperty("danger", "true" if eff == "bypassPermissions" else "false"); self.mode_b.style().unpolish(self.mode_b); self.mode_b.style().polish(self.mode_b)
        self.mode_b.setToolTip({v: d for v, _, d in self.MODES}.get(eff, "") + "  (Shift+Tab alterna)")
        self.chrome_b.setText("● Chrome" if st.chrome else "○ Chrome")
        self.chrome_b.setProperty("on", "true" if st.chrome else "false"); self.chrome_b.style().unpolish(self.chrome_b); self.chrome_b.style().polish(self.chrome_b)
        self.chrome_b.setToolTip("Claude in Chrome ligado: ele pode abrir e pesquisar em abas do seu Chrome" if st.chrome else "Claude in Chrome desligado")

    def _changed_runtime(self):
        self.settings.save(); self._apply_to_runner(); self.runner.restart_next()

    def _model_menu(self):
        m = menu(self)
        for val, label in self.MODELS:
            m.addAction(mark(label, self.settings.model == val)).triggered.connect(lambda _=False, v=val: self._set_model(v))
        custom = self.settings.model not in dict(self.MODELS)
        m.addSeparator()
        m.addAction(mark("Outro modelo…" + (f" ({self.settings.model})" if custom else ""), custom)).triggered.connect(self._custom_model)
        m.exec(self.model_b.mapToGlobal(self.model_b.rect().topLeft() - self.model_b.rect().bottomLeft()))

    def _set_model(self, v: str):
        self.settings.model = v; self._changed_runtime()

    def _custom_model(self):
        txt, ok = QInputDialog.getText(self, "Modelo", "Nome completo do modelo:", text=self.settings.model)
        if ok:
            self._set_model(txt.strip())

    def _mode_menu(self):
        m = menu(self)
        eff = self.session_mode or self.settings.perm_mode
        for val, label, desc in self.MODES:
            m.addAction(mark(f"{label}  ·  {desc}", eff == val)).triggered.connect(lambda _=False, v=val: self._set_mode(v))
        m.exec(self.mode_b.mapToGlobal(self.mode_b.rect().topLeft() - self.mode_b.rect().bottomLeft()))

    def _set_mode(self, val: str, quiet: bool = False):
        if val == "bypassPermissions":
            if not self._confirm_bypass():
                return
            self.session_mode = val
        else:
            self.session_mode = ""; self.settings.perm_mode = val
        self._changed_runtime()
        if not quiet:
            self.toast.show_msg("Modo: " + {v: l for v, l, _ in self.MODES}.get(val, val) + (" (só nesta conversa)" if val == "bypassPermissions" else ""), ms=2200)

    def _confirm_bypass(self) -> bool:
        from PySide6.QtWidgets import QDialog
        d = QDialog(self); d.setWindowTitle("Sem travas")
        lay = QVBoxLayout(d); lay.setContentsMargins(20, 18, 20, 16); lay.setSpacing(10)
        t = QLabel("Ativar «Sem travas»?"); t.setStyleSheet(f"color:{render.TEXT};font-family:'Source Serif 4','Noto Serif',serif;font-size:18px;font-weight:600;")
        b = QLabel("Neste modo o Claude faz qualquer coisa sem perguntar: apagar arquivos, rodar comandos e mexer nos seus projetos. "
                   "Vale só até você fechar o pet e não fica salvo. Use apenas em pastas e tarefas em que você confia.")
        b.setWordWrap(True); b.setMinimumWidth(380)
        row = QHBoxLayout(); row.addStretch(); no = QPushButton("Cancelar"); yes = QPushButton("Ativar nesta conversa"); yes.setObjectName("warnbtn")
        for x in (no, yes): x.setCursor(Qt.CursorShape.PointingHandCursor); row.addWidget(x)
        lay.addWidget(t); lay.addWidget(b); lay.addLayout(row)
        no.clicked.connect(d.reject); yes.clicked.connect(d.accept); no.setDefault(True)
        return d.exec() == QDialog.DialogCode.Accepted

    def _cycle_mode(self):
        """Shift+Tab: alterna Padrao > Perguntar > Aceitar edicoes > Planejar > Automatico, como no Claude Code."""
        eff = self.session_mode or self.settings.perm_mode
        nxt = self.CYCLE[(self.CYCLE.index(eff) + 1) % len(self.CYCLE)] if eff in self.CYCLE else ""
        self._set_mode(nxt)

    def toggle_computer(self):
        if self.computer:
            self.set_computer(False); return
        from .computer import available
        ok, why = available()
        if not ok:
            self.toast.show_msg(why, ms=6000); return
        from PySide6.QtWidgets import QDialog
        d = QDialog(self); d.setWindowTitle("Controle do PC")
        lay = QVBoxLayout(d); lay.setContentsMargins(20, 18, 20, 16); lay.setSpacing(10)
        t = QLabel("Deixar o Claude controlar o seu PC?"); t.setStyleSheet(f"color:{render.TEXT};font-family:'Source Serif 4','Noto Serif',serif;font-size:18px;font-weight:600;")
        b = QLabel("Ele poderá ver a sua tela e mexer no mouse e no teclado, como o Claude no app desktop.\n\n"
                   "• Ver a tela não pede aprovação (cada print gasta tokens do seu plano).\n"
                   "• Clicar, arrastar, rolar, teclar e digitar pedem a sua aprovação no bichinho, a cada ação, ou na janela de minutos que você liberar.\n"
                   "• Um anel vermelho marca onde ele vai agir.\n"
                   "• Para tudo: desligue o botão «🖱 PC» ou feche o pet.\n\n"
                   "Ele só vale nesta conversa e começa desligado na próxima. Não use com senhas, bancos ou dados sensíveis na tela.")
        b.setWordWrap(True); b.setMinimumWidth(430)
        row = QHBoxLayout(); row.addStretch(); no = QPushButton("Cancelar"); yes = QPushButton("Ligar nesta conversa"); yes.setObjectName("warnbtn")
        for x in (no, yes): x.setCursor(Qt.CursorShape.PointingHandCursor); row.addWidget(x)
        lay.addWidget(t); lay.addWidget(b); lay.addLayout(row); no.clicked.connect(d.reject); yes.clicked.connect(d.accept); no.setDefault(True)
        if d.exec() == QDialog.DialogCode.Accepted:
            self.set_computer(True)

    def set_computer(self, on: bool):
        self.computer = on; self._apply_to_runner(); self.runner.restart_next(); self.computer_changed.emit(on)
        self.toast.show_msg("Controle do PC ligado: cada ação pede a sua aprovação" if on else "Controle do PC desligado", ms=3000)

    def _toggle_chrome(self):
        self.settings.chrome = not self.settings.chrome; self._changed_runtime()

    # ---- chats, projetos e memorias do Claude Code
    def toggle_history(self):
        if self._collapsed:
            self.toggle_minimize()
        if self.stack.currentIndex() == 1:
            self.stack.setCurrentIndex(0); return
        self.history.reload(); self.stack.setCurrentIndex(1)
        (self.history.tasks_panel.input if self.history.mode == "tasks" else self.history.search).setFocus()

    def _enter_chat(self):
        self.doc = None; self.stack.setCurrentIndex(0); self._stick = True

    def _label(self):
        proj = history.os.path.basename(self.runner.cwd.rstrip("/")) or self.runner.cwd
        if self.runner.busy:
            st = (self._activity or "Respondendo…") if not self._first or self._activity else "Pensando…"
        elif self._collapsed:
            draft = " · ✎ rascunho" if self.input.toPlainText().strip() else ""
            st = ("● resposta pronta" if self._unread else "clique para abrir") + draft
        else:
            st = self.runner.session_id[:8] if self.runner.session_id else ""
        bits = [proj] + ([st] if st else [])
        r = self.runner
        if r.ctx_window and r.ctx_tokens:
            bits.append(f"{100 * r.ctx_tokens / r.ctx_window:.0f}% do contexto")
        if r.cost_total >= 0.005:
            bits.append(f"US$ {r.cost_total:.2f}")
        self.sub.setText(" · ".join(bits))

    # ---- resultado que da para aprovar: o que o agente mudou
    def _hide_changes(self):
        self.chg_task = None; self.chg_box.hide()

    def _show_changes(self, t):
        if not t.changes:
            self._hide_changes(); return
        self.chg_task = t
        n, a, d = t.stat
        self.chg_head.setText(f"O agente mudou {n} arquivo{'s' if n != 1 else ''}  ·  +{a} −{d}")
        while self.chg_files.count():
            w_ = self.chg_files.takeAt(0).widget()
            if w_: w_.hide(); w_.setParent(None); w_.deleteLater()
        color = {"A": "#6fbf73", "M": "#e5b94e", "D": "#e5645c"}
        for c in t.changes[:7]:
            b_ = QPushButton(); b_.setObjectName("frow"); b_.setCursor(Qt.CursorShape.PointingHandCursor); b_.setToolTip("Ver o diff deste arquivo")
            path = c["path"] if len(c["path"]) < 42 else "…" + c["path"][-41:]
            b_.setText(f"{c['status']}  {path}   +{c['add']} −{c['del']}" + ("   🔒 ignorado no commit" if c["sensitive"] else ""))
            b_.setStyleSheet(f"QPushButton#frow{{color:{color.get(c['status'], render.SOFT)};}}")
            b_.clicked.connect(lambda _=False, p_=c["path"]: self._chg_diff(p_)); self.chg_files.addWidget(b_)
        if len(t.changes) > 7:
            more = QLabel(f"… e mais {len(t.changes) - 7}"); more.setObjectName("attsub"); self.chg_files.addWidget(more)
        self.chg_note.setText("Outro agente mexeu nesta pasta ao mesmo tempo; a lista pode incluir mudanças dele." if t.overlap else "")
        self.chg_note.setVisible(bool(t.overlap))
        done = bool(t.committed)
        self.chg_commit_b.setText(f"Commitado ✓ {t.committed}" if done else "Commitar"); self.chg_commit_b.setEnabled(not done)
        self.chg_box.show()

    def _chg_diff(self, path: str):
        t = self.chg_task
        if not t:
            return
        text = gitutil.diff_text(t.cwd, t.before, t.after, path)
        back = f'<p style="font-family:Inter;font-size:12px"><a style="color:{render.ACCENT}" href="pet:back">← voltar ao resultado</a><span style="color:{render.MUTED}">&nbsp;&nbsp;Diff · {path or "todos os arquivos"}</span></p>'
        self.doc = back + render.diff_html(text); self.stack.setCurrentIndex(0); self._stick = False; self._render(); self.view.verticalScrollBar().setValue(0)

    def _chg_copy(self):
        t = self.chg_task
        if t:
            QApplication.clipboard().setText(gitutil.diff_text(t.cwd, t.before, t.after)); self.toast.show_msg("Diff copiado", ms=1800)

    def _chg_commit(self):
        if self.chg_task:
            self.tasks.request_commit(self.chg_task)

    def open_task(self, t):
        self.runner.stop(); self.runner.cwd = t.cwd; self.runner.session_id = t.session_id or None
        self.messages = [{"role": "user", "text": t.prompt}]
        body = t.result or ("Ainda rodando…" if t.status in ("running", "waiting", "queued") else "(sem resultado)")
        self.messages.append({"role": "assistant", "parts": [("text", body)]})
        self.status = ""; self._enter_chat(); self._label(); self._render()
        self.input.setPlaceholderText("Continuar esta tarefa…" if t.session_id else "Responder ao Claude…")
        self._show_changes(t)

    def delegate(self, prompt: str):
        """Roda em segundo plano na pasta atual e mostra a aba Tarefas."""
        self.tasks.add(prompt, self.runner.cwd)
        self.history.set_mode("tasks"); self.history.reload()
        self.stack.setCurrentIndex(1)

    def open_session(self, project, session):
        self._hide_changes(); self.runner.stop()
        self.runner.cwd = project.cwd; self.runner.session_id = session.id
        self.messages = history.load_messages(session.path)
        self.status = ""; self._enter_chat(); self._label(); self._render(); self.input.setFocus()

    def terminal_in(self, project):
        self.runner.stop()
        self.runner.cwd = project.cwd; self.runner.session_id = None; self._label(); self.expand_terminal.emit()

    def new_chat_in(self, project):
        self._hide_changes(); self.runner.stop()
        self.runner.cwd = project.cwd; self.runner.session_id = None
        self.messages.clear(); self.status = ""; self._enter_chat(); self._label(); self._render(); self.input.setFocus()

    def open_memory(self, title: str, path: str):
        body = history.read_memory(path)
        self.doc = (f'<p style="font-family:Inter;font-size:12px"><a style="color:{render.ACCENT}" href="pet:back">← voltar ao chat</a>'
                    f'<span style="color:{render.MUTED}">&nbsp;&nbsp;Memória · {title}</span></p>'
                    f'<div style="font-family:{render.SERIF};font-size:14px;color:{render.SOFT}">{render.md_to_html(body)}</div>')
        self.stack.setCurrentIndex(0); self._stick = False; self._render(); self.view.verticalScrollBar().setValue(0)

    def _anchor(self, url: QUrl):
        if url.toString().startswith("pet:copy:"):
            self._copy_message(int(url.toString().split(":")[-1]))
        elif url.scheme() == "pet":
            self._enter_chat(); self._render()
        else:
            QDesktopServices.openUrl(url)

    # ---- teclado, foco e fixar
    def _composer_focus(self, on: bool):
        self.comp_box.setProperty("focus", "true" if on else "false")
        self.comp_box.style().unpolish(self.comp_box); self.comp_box.style().polish(self.comp_box)

    def _set_pin(self, on: bool):
        self._pinned = on
        self.pin_b.setProperty("on", "true" if on else "false"); self.pin_b.style().unpolish(self.pin_b); self.pin_b.style().polish(self.pin_b)
        self.pin_b.setToolTip("Fixado: não minimiza ao clicar fora (clique para soltar)" if on else "Fixar aberto: não minimiza ao clicar fora")
        self.toast.show_msg("Chat fixado: fica aberto ao clicar fora" if on else "Chat solto: minimiza ao clicar fora", ms=2600)

    def _escape(self):
        """Esc: fecha o painel; senao tira o anexo; senao minimiza."""
        if self.stack.currentIndex() == 1:
            self.toggle_history()
        elif self.att:
            self.clear_attachment()
        elif not self._collapsed:
            self.toggle_minimize()

    def _copy_message(self, i: int):
        if 0 <= i < len(self.messages) and self.messages[i]["role"] == "assistant":
            QApplication.clipboard().setText("\n\n".join(t for k, t in self.messages[i]["parts"] if k == "text").strip())
            self.toast.show_msg("Resposta copiada", ms=1800)

    # ---- clicar fora minimiza; clicar na barra restaura
    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange:
            if self.isActiveWindow():
                self._was_active = True
            elif self._was_active and self.settings.auto_minimize and not self._pinned and self.isVisible() and not self._collapsed:
                QTimer.singleShot(150, self._minimize_if_unfocused)
        super().changeEvent(e)

    def _minimize_if_unfocused(self):
        if self.isVisible() and not self._collapsed and not self.isActiveWindow() \
                and not (QApplication.activePopupWidget() or QApplication.activeModalWidget()):
            self.toggle_minimize()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and (self._collapsed or e.position().y() < 58):
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft(); self._drag_moved = False; return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
            pos = e.globalPosition().toPoint() - self._drag
            if (pos - self.frameGeometry().topLeft()).manhattanLength() > 3:
                self._drag_moved = True
            if self._drag_moved:
                self.move(pos)
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            moved, self._drag = self._drag_moved, None
            if self._collapsed and not moved:
                self.toggle_minimize(); self.activateWindow()          # clique na barra: restaura
            return
        super().mouseReleaseEvent(e)

    # ---- janela: minimizar / maximizar (a base fica no lugar, perto do bichinho)
    def _resize_anchored(self, w: int, h: int):
        bottom = self.y() + self.height()
        scr = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        w, h = min(w, g.width() - 20), min(h, g.height() - 20)
        self.setFixedSize(w, h)
        x = min(max(g.left(), self.x()), g.right() - w)
        self.move(x, min(max(g.top(), bottom - h), g.bottom() - h))

    def toggle_minimize(self):
        self._collapsed = not self._collapsed
        c = self._collapsed
        for w in (self.stack, self.composer_wrap, self.new_b, self.term_b, self.max_b):
            w.setVisible(not c)
        self.hist_b.setVisible(not c)
        self.min_b.setText("▭" if c else "—"); self.min_b.setToolTip("Restaurar" if c else "Minimizar  (Esc)")
        self.pin_b.setVisible(not c)
        if c:
            self.setFocus(Qt.FocusReason.OtherFocusReason)           # sem anel de foco no botao de restaurar
        if not c:
            self._unread = False
        self.layout().setSizeConstraint(self.layout().SizeConstraint.SetNoConstraint)
        self._resize_anchored(*(self._size_min if c else (self._size_big if self._big else self._size_n)))
        self._label()
        if not c:
            self._was_active = False; self.activateWindow()
            self._render(); self.input.setFocus()

    def dock(self, pet_geo):
        """Barra minimizada acompanha o bichinho (fica logo acima dele)."""
        scr = QApplication.screenAt(pet_geo.center()) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        x = min(max(g.left(), pet_geo.center().x() - self.width() // 2), g.right() - self.width())
        y = max(g.top(), pet_geo.top() + 40 - self.height())
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def toggle_maximize(self):
        if self._collapsed:
            self.toggle_minimize()
        self._big = not self._big
        self.max_b.setText("❐" if self._big else "▢"); self.max_b.setToolTip("Restaurar tamanho" if self._big else "Maximizar")
        self._resize_anchored(*(self._size_big if self._big else self._size_n))
        self._render()

    # ---- entrada
    def _on_text(self):
        doc_h = int(self.input.document().size().height()) + 14
        self.input.setFixedHeight(max(40, min(doc_h, 120)))
        self.send_b.setEnabled(self.runner.busy or bool(self.input.toPlainText().strip()))

    def _send_or_stop(self):
        self.runner.cancel() if self.runner.busy else self._send()

    def _send(self):
        text = self.input.toPlainText().strip()
        if not text or self.runner.busy:
            return
        self.input.clear()
        self._send_text(self._compose_with_attachment(text), shown=text + (f"  📎 {self.att['label']}" if self.att else ""))

    def _delegate_input(self):
        text = self.input.toPlainText().strip()
        if text:
            self.input.clear(); self.delegate(self._compose_with_attachment(text)); self.clear_attachment()

    def _send_text(self, prompt: str, shown: str):
        if self.runner.busy:
            return
        if self.doc is not None or self.stack.currentIndex() != 0:
            self._enter_chat()
        self._hide_changes(); self.clear_attachment()
        self.messages.append({"role": "user", "text": shown})
        self.messages.append({"role": "assistant", "parts": []})
        self._first = True; self._stick = True
        self.runner.ask(prompt)
        self._render()

    def new_chat(self):
        self._hide_changes(); self.runner.reset(); self.messages.clear(); self.status = ""; self.ctx_bar.set_pct(0); self._warned = 0; self.warn_box.hide(); self._enter_chat(); self._label(); self._render()

    # ---- eventos do claude
    def _cur(self):
        return self.messages[-1]["parts"] if self.messages and self.messages[-1]["role"] == "assistant" else None

    def _on_started(self):
        self.status = "Pensando…"
        self.send_b.setText("■"); self.send_b.setEnabled(True); self._activity = ""; self.ctx_bar.set_busy(True); self._label()
        self.typing_changed.emit("thinking")

    def _on_tool(self, text: str):
        parts = self._cur()
        if parts is not None:
            parts.append(("tool", text)); self.status = ""; self._activity = text; self._label(); self._schedule()

    def _on_delta(self, s: str):
        parts = self._cur()
        if parts is None:
            return
        if self._first:
            self._first = False; self.typing_changed.emit("typing"); self._label()
        self.status = ""; self._activity = "Respondendo…"
        if parts and parts[-1][0] == "text":
            parts[-1] = ("text", parts[-1][1] + s)
        else:
            parts.append(("text", s))
        self._schedule()

    def _on_finished(self, ok: bool):
        self.status = "" if ok else "Interrompido"; self._activity = ""; self.ctx_bar.set_busy(False)
        if ok and (self._collapsed or not self.isVisible()):
            self._unread = True
        self.send_b.setText("↑"); self._on_text()
        self._label()
        self._render()
        self.typing_changed.emit("idle" if ok else "error")
        if self._handoff:
            self._handoff = False
            if ok:
                QTimer.singleShot(200, self._finish_handoff)

    # ---- desenho
    def _schedule(self):
        if not self._render_timer.isActive():
            self._render_timer.start()

    def _on_scroll(self, v):
        sb = self.view.verticalScrollBar()
        self._stick = v >= sb.maximum() - 24

    LOGO_DIR = history.pathlib.Path(__file__).resolve().parent / "assets" / "logo"

    def _register_logo(self):
        """Entrega o logo ao QTextDocument (o HTML usa spark-big e spark-small)."""
        doc = self.view.document()
        dpr = max(1.0, self.devicePixelRatioF())
        for name, logical in (("spark-big", 64), ("spark-small", 14)):
            px = int(round(logical * dpr))                  # tamanho fisico exato: desenha 1:1, sem reamostrar
            img = QImage(str(self.LOGO_DIR / "claude-spark-1024.png")).scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio,
                                                                            Qt.TransformationMode.SmoothTransformation)
            img.setDevicePixelRatio(dpr)
            doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), img)

    def _render(self):
        self._register_logo()
        sb = self.view.verticalScrollBar(); pos = sb.value()
        if self.doc is not None:
            self.view.setHtml(f'<body style="background-color:{render.BG}">{self.doc}</body>'); return
        self.view.setHtml(render.conversation_html(self.messages, self.status, self.runner.busy) if self.messages else render.welcome_html())
        sb.setValue(sb.maximum() if self._stick else pos)
        self._place_suggestions(); QTimer.singleShot(0, self._place_suggestions)

    def eventFilter(self, obj, ev):
        if obj is self.view.viewport() and ev.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self._place_suggestions)
        return super().eventFilter(obj, ev)

    def _place_suggestions(self):
        show = not self.messages and self.doc is None and self.stack.currentIndex() == 0 and not self._collapsed
        self.sug_box.setVisible(show)
        if show:
            w = min(self.view.viewport().width() - 40, 360)
            self.sug_box.setGeometry((self.view.viewport().width() - w) // 2, 150, w, self.sug_box.sizeHint().height())
            self.sug_box.raise_()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, lambda: self.input.setFocus(Qt.FocusReason.OtherFocusReason) if not self._collapsed and self.stack.currentIndex() == 0 else None)

    def resizeEvent(self, e):
        super().resizeEvent(e); self._place_suggestions(); self.toast.place()

    def show_near(self, x: int, y: int):
        scr = QApplication.screenAt(self.mapToGlobal(self.rect().center())) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        px = min(max(g.left(), x), g.right() - self.width())
        py = max(g.top(), y - self.height() - 8)
        self.move(px, py)
        self._was_active = False
        self.show(); self.raise_(); self.activateWindow()
        if not self._collapsed:
            self.input.setFocus(Qt.FocusReason.OtherFocusReason)

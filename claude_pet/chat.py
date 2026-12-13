"""Chat no estilo do Claude: roda `claude -p` em streaming e renderiza markdown."""
import json, shutil
from PySide6.QtCore import QEvent, QObject, QProcess, QProcessEnvironment, QSize, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QKeyEvent, QPainter
from .settings import Settings
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QCheckBox, QComboBox, QGridLayout, QInputDialog, QMenu, QFrame, QLineEdit, QListWidget, QScrollArea, QSlider, QListWidgetItem, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

from . import history, render, sprites
from .hook import describe

class RunnerAsk:
    """Pedido de permissao de uma ferramenta, vindo do Claude que o chat esta rodando."""
    chat = True

    def __init__(self, runner, request_id: str, tool: str, tool_input: dict):
        self.runner, self.id, self.tool, self.input, self.done = runner, request_id, tool, tool_input, False

    def answer(self, decision: str):
        if self.done:
            return
        self.done = True
        if decision == "allow":
            body = {"behavior": "allow", "updatedInput": self.input}
        else:
            msg = "O usuário recusou no claude-pet." if decision == "deny" else "Sem resposta do usuário no claude-pet."
            body = {"behavior": "deny", "message": msg}
        self.runner._reply(self.id, body)

class ClaudeRunner(QObject):
    """Mantem um `claude` vivo em modo stream-json: respostas em streaming, permissoes respondidas pelo pet,
    troca de modelo, Claude in Chrome e retomada de sessoes antigas."""
    delta = Signal(str)
    tool = Signal(str)
    started = Signal()
    finished = Signal(bool)
    permission = Signal(dict, object)      # resumo para a caixa Sim/Nao, RunnerAsk
    permission_gone = Signal(str)

    def __init__(self, cwd: str):
        super().__init__()
        self.cwd = cwd
        self.session_id: str | None = None
        self.model = ""                    # "" = padrao do Claude Code
        self.chrome = False
        self.mode = ""                     # "" | manual | acceptEdits | plan
        self._proc: QProcess | None = None
        self._buf = ""
        self._err = ""
        self._turn = False
        self._got_text = False
        self._asks: dict[str, RunnerAsk] = {}

    @property
    def busy(self) -> bool:
        return self._turn

    # ---- processo
    def _spawn(self):
        args = ["--print", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--include-partial-messages", "--permission-prompts", "host", "--permission-prompt-tool", "stdio"]
        if self.model:
            args += ["--model", self.model]
        args += ["--chrome"] if self.chrome else ["--no-chrome"]
        if self.mode:
            args += ["--permission-mode", self.mode]
        if self.session_id:
            args += ["--resume", self.session_id]
        p = self._proc = QProcess(self)
        p.setWorkingDirectory(self.cwd)
        env = QProcessEnvironment.systemEnvironment(); env.insert("CLAUDE_PET_CHILD", "1"); p.setProcessEnvironment(env)
        p.readyReadStandardOutput.connect(self._read)
        p.readyReadStandardError.connect(lambda: setattr(self, "_err", (self._err + bytes(p.readAllStandardError()).decode("utf-8", "replace"))[-600:]))
        p.finished.connect(lambda code, _s, p=p: self._exited(p, code))
        self._buf = ""; self._err = ""
        p.start("claude", args)
        self._write({"type": "control_request", "request_id": "pet-init", "request": {"subtype": "initialize"}})

    def _write(self, obj: dict):
        if self._proc:
            self._proc.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())

    def _reply(self, request_id: str, body: dict):
        self._asks.pop(request_id, None)
        self._write({"type": "control_response", "response": {"subtype": "success", "request_id": request_id, "response": body}})

    def stop(self):
        """Encerra o processo (a sessao continua no disco e pode ser retomada)."""
        for a in list(self._asks.values()):
            a.done = True; self.permission_gone.emit(a.id)
        self._asks.clear()
        p, self._proc = self._proc, None
        if p:
            p.finished.disconnect(); p.kill()
        if self._turn:
            self._turn = False; self.finished.emit(False)

    def reset(self):
        self.stop(); self.session_id = None

    def restart_next(self):
        """Mudou modelo/Chrome/modo: o processo atual e descartado e o proximo envio retoma a sessao."""
        if not self._turn:
            self.stop()

    # ---- conversa
    def ask(self, prompt: str):
        if self._turn:
            return
        if not shutil.which("claude"):
            self.delta.emit("`claude` não foi encontrado no PATH."); self.finished.emit(False); return
        if self._proc is None:
            self._spawn()
        self._got_text = False; self._turn = True
        self._write({"type": "user", "message": {"role": "user", "content": prompt}, "parent_tool_use_id": None})
        self.started.emit()

    def cancel(self):
        if not self._turn:
            return
        self._write({"type": "control_request", "request_id": "pet-int", "request": {"subtype": "interrupt"}})
        QTimer.singleShot(2500, lambda: self._turn and self.stop())      # se nao parar, mata

    # ---- leitura
    def _read(self):
        self._buf += bytes(self._proc.readAllStandardOutput()).decode("utf-8", "replace")
        *lines, self._buf = self._buf.split("\n")
        for line in lines:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            t = ev.get("type")
            if t == "system" and ev.get("subtype") == "init" and ev.get("session_id"):
                self.session_id = ev["session_id"]
            elif t == "stream_event":
                d = ev.get("event", {}).get("delta", {})
                if d.get("type") == "text_delta":
                    self._got_text = True; self.delta.emit(d["text"])
            elif t == "assistant":
                for blk in ev.get("message", {}).get("content", []):
                    if isinstance(blk, dict) and blk.get("type") == "tool_use":
                        self.tool.emit(describe(blk.get("name", ""), blk.get("input") or {}))
            elif t == "control_request":
                self._control(ev)
            elif t == "control_cancel_request":
                a = self._asks.pop(ev.get("request_id", ""), None)
                if a:
                    a.done = True; self.permission_gone.emit(a.id)
            elif t == "result":
                self.session_id = ev.get("session_id", self.session_id)
                if not self._got_text and ev.get("result"):
                    self.delta.emit(ev["result"])
                self._turn = False
                self.finished.emit(not ev.get("is_error", False))

    def _control(self, ev: dict):
        rq = ev.get("request", {})
        rid = ev.get("request_id", "")
        if rq.get("subtype") == "can_use_tool":
            from .hook import ask_summary
            tool, inp = rq.get("tool_name", ""), rq.get("input") or {}
            q, detail, danger = ask_summary(tool, inp)
            ask = RunnerAsk(self, rid, tool, inp); self._asks[rid] = ask
            self.permission.emit({"question": q, "detail": detail, "danger": danger,
                                  "cwd": history.os.path.basename(self.cwd.rstrip("/")), "id": rid}, ask)
        else:
            self._write({"type": "control_response", "response": {"subtype": "error", "request_id": rid, "error": "nao suportado pelo claude-pet"}})

    def _exited(self, proc, code):
        if proc is not self._proc:
            return
        self._proc = None
        for a in list(self._asks.values()):
            a.done = True; self.permission_gone.emit(a.id)
        self._asks.clear()
        if self._turn:
            self._turn = False
            if self._err.strip():
                self.delta.emit("\n\n⚠ " + self._err.strip().splitlines()[-1])
            self.finished.emit(False)

ACTIONS = [
    ("Explicar", "Explique de forma clara e curta, em português: {ref}"),
    ("Resumir", "Resuma em poucos pontos objetivos: {ref}"),
    ("Revisar", "Revise e aponte problemas, riscos e correções concretas: {ref}"),
    ("Traduzir", "Traduza para o português (se já estiver em português, para o inglês): {ref}"),
    ("Salvar no cérebro", "Use o skill save para guardar no meu cérebro do Obsidian o que for importante de: {ref}"),
    ("Perguntar…", ""),
]

class Composer(QPlainTextEdit):
    submit = Signal()

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submit.emit(); return
        super().keyPressEvent(e)

QSS = f"""
QWidget#root {{ background:{render.BG}; }}
QLabel#title {{ color:{render.TEXT}; font-family:Inter; font-size:13px; font-weight:600; }}
QLabel#sub {{ color:{render.MUTED}; font-family:Inter; font-size:11px; }}
QPushButton.flat {{ background:transparent; color:{render.MUTED}; border:none; border-radius:8px; padding:4px 8px; font-size:13px; }}
QPushButton.flat:hover {{ background:{render.PANEL}; color:{render.TEXT}; }}
QTextBrowser {{ background:{render.BG}; border:none; color:{render.SOFT}; selection-background-color:{render.ACCENT}; }}
QScrollBar:vertical {{ background:transparent; width:8px; margin:2px; }}
QScrollBar::handle:vertical {{ background:#4a4945; border-radius:3px; min-height:28px; }}
QScrollBar::handle:vertical:hover {{ background:#5c5b56; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
QLineEdit#search {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:12px; padding:7px 12px; color:{render.TEXT}; font-family:Inter; font-size:12px; }}
QPushButton#tab {{ background:transparent; color:{render.MUTED}; border:none; border-radius:10px; padding:5px 12px; font-family:Inter; font-size:12px; }}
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
QPushButton#mchip[on="true"] {{ color:{render.ACCENT}; border-color:{render.ACCENT}; }}
QFrame#attach {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:14px; }}
QLabel#attname {{ color:{render.TEXT}; font-family:Inter; font-size:12px; font-weight:600; }}
QLabel#attsub {{ color:{render.MUTED}; font-family:Inter; font-size:10px; }}
QPushButton#act {{ background:#3a3936; color:{render.TEXT}; border:none; border-radius:9px; padding:6px 10px; font-family:Inter; font-size:11px; font-weight:600; }}
QPushButton#act:hover {{ background:{render.ACCENT}; color:#fff; }}
QPushButton#attx {{ background:transparent; color:{render.MUTED}; border:none; font-size:12px; padding:0 4px; }}
QPushButton#attx:hover {{ color:{render.TEXT}; }}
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

class Preview(QWidget):
    """Previa ao vivo do bichinho com as escolhas atuais."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(132); self.t = 0; self.pose = "idle"
        QTimer(self, interval=50, timeout=self._tick).start()

    def _tick(self):
        self.t += 50; self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(render.PANEL)); p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 16, 16)
        a = sprites.get(self.pose); sc = 2.9
        p.save(); p.translate((self.width() - a.w * sc) / 2, self.height() - a.h * sc + 2); a.paint(p, self.t, sc); p.restore()

class CustomizePanel(QScrollArea):
    changed = Signal()

    def __init__(self, st: Settings):
        super().__init__()
        self.st = st
        self.setWidgetResizable(True); self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget(); inner.setObjectName("inner"); self.setWidget(inner)
        self.setStyleSheet(f"QScrollArea{{background:{render.BG};border:none;}} QWidget#inner{{background:{render.BG};}}")
        self.preview = Preview()
        lay = QVBoxLayout(inner); lay.setContentsMargins(2, 6, 8, 10); lay.setSpacing(8)
        lay.addWidget(self.preview)
        sect = lambda t: (lambda l: (l.setObjectName("sect"), l)[1])(QLabel(t.upper()))

        lay.addWidget(sect("Acessório"))
        grid = QGridLayout(); grid.setSpacing(6); self.acc_b = {}
        for i, (key, label) in enumerate(sprites.ACCESSORIES.items()):
            b = QPushButton(label); b.setObjectName("chip"); b.setCheckable(True); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._set("accessory", k)); self.acc_b[key] = b; grid.addWidget(b, i // 2, i % 2)
        lay.addLayout(grid)

        lay.addWidget(sect("Cor"))
        row = QHBoxLayout(); row.setSpacing(8); self.col_b = {}
        for key, (label, pal) in sprites.THEMES.items():
            b = QPushButton(); b.setCheckable(True); b.setFixedSize(30, 30); b.setToolTip(label); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QPushButton{{background:{pal[1]};border:2px solid transparent;border-radius:15px;}}QPushButton:checked{{border:2px solid #fff;}}QPushButton:hover{{border:2px solid {render.MUTED};}}")
            b.clicked.connect(lambda _=False, k=key: self._set("theme", k)); self.col_b[key] = b; row.addWidget(b)
        row.addStretch(); lay.addLayout(row)

        lay.addWidget(sect("Tamanho"))
        row = QHBoxLayout(); self.size = QSlider(Qt.Orientation.Horizontal); self.size.setRange(2, 5); self.size.setPageStep(1)
        self.size_l = QLabel(); self.size_l.setObjectName("cardSub"); self.size_l.setFixedWidth(40)
        row.addWidget(self.size, 1); row.addWidget(self.size_l); lay.addLayout(row)
        self.size.valueChanged.connect(lambda v: self._set("scale", v))

        lay.addWidget(sect("Comportamento"))
        self.chk = {}
        for key, label in (("walk", "Andar pela tela"), ("follow", "Seguir o cursor do mouse"),
                           ("react", "Reagir ao Claude Code (animações e balão)"),
                           ("auto_minimize", "Minimizar o chat ao clicar fora"), ("shadow", "Sombra no chão"),
                           ("notify", "Notificar quando uma tarefa longa terminar ou eu precisar de você"),
                           ("night_sleep", "Dormir logo à noite (22h às 6h)"),
                           ("affection", "Carinho: reage quando o mouse para em cima"),
                           ("ask_box", "Perguntar Sim ou Não no bichinho quando o Claude pedir permissão")):
            c = QCheckBox(label); c.setCursor(Qt.CursorShape.PointingHandCursor)
            c.toggled.connect(lambda v, k=key: self._set(k, bool(v))); self.chk[key] = c; lay.addWidget(c)
        row = QHBoxLayout(); lb = QLabel("Dormir depois de ficar parado"); lb.setObjectName("cardSub")
        self.sleep = QComboBox()
        for m, t in ((1, "1 minuto"), (2, "2 minutos"), (5, "5 minutos"), (10, "10 minutos"), (0, "Nunca")):
            self.sleep.addItem(t, m)
        self.sleep.currentIndexChanged.connect(lambda _: self._set("sleep_min", self.sleep.currentData()))
        row.addWidget(lb, 1); row.addWidget(self.sleep); lay.addLayout(row)
        lay.addStretch()
        self.sync()

    def sync(self):
        self._lock = True
        st = self.st
        for k, b in self.acc_b.items(): b.setChecked(k == st.accessory)
        for k, b in self.col_b.items(): b.setChecked(k == st.theme)
        self.size.setValue(st.scale); self.size_l.setText(f"{st.scale}×")
        for k, c in self.chk.items(): c.setChecked(getattr(st, k))
        self.sleep.setCurrentIndex(max(0, self.sleep.findData(st.sleep_min)))
        self._lock = False

    def _set(self, key, value):
        if getattr(self, "_lock", False):
            return
        setattr(self.st, key, value); self.st.save()
        sprites.configure(self.st.accessory, self.st.theme, self.st.shadow)
        self.sync(); self.changed.emit()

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

    def __init__(self, settings: Settings):
        super().__init__()
        self.projects: list = []
        self.mem_filter = None
        self.custom = CustomizePanel(settings)
        self.mode = "recent"                # recent | projects | memory
        self.current = None                 # projeto aberto na aba Projetos
        self.search = QLineEdit(); self.search.setObjectName("search"); self.search.setPlaceholderText("Buscar…")
        self.tabs = {}
        tabs = QHBoxLayout()
        for key, label in (("recent", "Recentes"), ("projects", "Projetos"), ("memory", "Memória"), ("custom", "Personalizar")):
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
        lay.addWidget(self.search); lay.addLayout(tabs); lay.addWidget(self.back_b); lay.addWidget(self.detail); lay.addWidget(self.list, 1); lay.addWidget(self.custom, 1)
        self.search.textChanged.connect(self.populate); self.list.itemClicked.connect(self._clicked)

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
        is_custom = self.mode == "custom"
        self.custom.setVisible(is_custom); self.list.setVisible(not is_custom); self.search.setVisible(not is_custom)
        if is_custom:
            self.detail.hide(); self.back_b.hide(); self.custom.sync(); return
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
            b.setStyleSheet("")  # usa a regra de classe
            return b
        self.hist_b = flat("☰", "Chats, projetos e memórias")
        new_b, term_b = flat("＋", "Novo chat"), flat(">_", "Abrir no terminal")
        self.new_b, self.term_b = new_b, term_b
        self.min_b, self.max_b, close_b = flat("—", "Minimizar"), flat("▢", "Maximizar"), flat("✕", "Fechar")
        head = QHBoxLayout(); head.setContentsMargins(16, 12, 10, 4)
        head.addWidget(self.hist_b); head.addLayout(tcol); head.addStretch()
        for b in (new_b, term_b, self.min_b, self.max_b, close_b):
            head.addWidget(b)

        # conversa
        self.view = QTextBrowser(); self.view.setOpenLinks(False); self.view.anchorClicked.connect(self._anchor)
        self.doc: str | None = None
        self.view.document().setDocumentMargin(16)
        self.view.verticalScrollBar().valueChanged.connect(self._on_scroll)

        # caixa de texto
        from PySide6.QtWidgets import QFrame
        box = QFrame(); box.setObjectName("composer")
        self.input = Composer(); self.input.setPlaceholderText("Responder ao Claude…")
        self.input.setFixedHeight(40); self.input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.send_b = QPushButton("↑"); self.send_b.setObjectName("send"); self.send_b.setFixedSize(30, 30)
        self.send_b.setCursor(Qt.CursorShape.PointingHandCursor); self.send_b.setEnabled(False)
        row = QHBoxLayout(box); row.setContentsMargins(14, 6, 8, 6); row.addWidget(self.input, 1); row.addWidget(self.send_b, 0, Qt.AlignmentFlag.AlignBottom)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.settings = settings or Settings.load()
        self.history = HistoryPanel(self.settings)
        self.history.custom.changed.connect(self.settings_changed)
        self.stack = QStackedWidget(); self.stack.addWidget(self.view); self.stack.addWidget(self.history)
        lay.addLayout(head); lay.addWidget(self.stack, 1)
        self.composer_wrap = QWidget(); wrap = QVBoxLayout(self.composer_wrap); wrap.setContentsMargins(14, 6, 14, 14); wrap.setSpacing(6)
        self.model_b = QPushButton(); self.chrome_b = QPushButton("Chrome"); self.mode_b = QPushButton()
        for b in (self.model_b, self.chrome_b, self.mode_b):
            b.setObjectName("mchip"); b.setCursor(Qt.CursorShape.PointingHandCursor)
        chips = QHBoxLayout(); chips.setSpacing(6)
        for b in (self.model_b, self.chrome_b, self.mode_b):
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
        wrap.addWidget(self.att_box); wrap.addLayout(chips); wrap.addWidget(box)
        lay.addWidget(self.composer_wrap)
        self._collapsed = False; self._big = False
        self._was_active = False       # so minimiza ao perder o foco depois de ter tido
        self._size_n = (440, 600); self._size_big = (720, 840); self._size_min = (440, 54)

        new_b.clicked.connect(self.new_chat); term_b.clicked.connect(self.expand_terminal); close_b.clicked.connect(self.hide)
        self.model_b.clicked.connect(self._model_menu); self.mode_b.clicked.connect(self._mode_menu); self.chrome_b.clicked.connect(self._toggle_chrome)
        self._apply_to_runner()
        self.hist_b.clicked.connect(self.toggle_history)
        self.history.open_session.connect(self.open_session); self.history.new_chat_in.connect(self.new_chat_in)
        self.history.open_memory.connect(self.open_memory); self.history.open_terminal.connect(self.terminal_in)
        self.min_b.clicked.connect(self.toggle_minimize); self.max_b.clicked.connect(self.toggle_maximize)
        self.input.submit.connect(self._send); self.send_b.clicked.connect(self._send_or_stop)
        self.input.textChanged.connect(self._on_text)
        runner.delta.connect(self._on_delta); runner.tool.connect(self._on_tool)
        runner.started.connect(self._on_started); runner.finished.connect(self._on_finished)

        self._render_timer = QTimer(self, singleShot=True, interval=50); self._render_timer.timeout.connect(self._render)
        self._first = True
        self._label()
        self._render()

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
        self._send_text(tpl.format(ref=self.att["ref"]), shown=f"{label}: {self.att['label']}")

    def _compose_with_attachment(self, text: str) -> str:
        return f"{text}\n\nContexto anexado: {self.att['ref']}" if self.att else text

    # ---- modelo, Claude in Chrome e modo de permissao do chat
    MODELS = [("", "Padrão do Claude Code"), ("fable", "Fable"), ("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku")]
    MODES = [("", "Padrão do Claude Code"), ("manual", "Perguntar sempre"), ("acceptEdits", "Aceitar edições"), ("plan", "Só planejar")]

    def _apply_to_runner(self):
        st, r = self.settings, self.runner
        r.model, r.chrome, r.mode = st.model, st.chrome, st.perm_mode
        names = dict(self.MODELS)
        self.model_b.setText("Modelo: " + (names.get(st.model) or st.model) + " ▾")
        self.mode_b.setText("Modo: " + dict(self.MODES).get(st.perm_mode, st.perm_mode) + " ▾")
        self.chrome_b.setText("● Chrome" if st.chrome else "○ Chrome")
        self.chrome_b.setProperty("on", "true" if st.chrome else "false"); self.chrome_b.style().unpolish(self.chrome_b); self.chrome_b.style().polish(self.chrome_b)
        self.chrome_b.setToolTip("Claude in Chrome ligado: ele pode abrir e pesquisar em abas do seu Chrome" if st.chrome else "Claude in Chrome desligado")

    def _changed_runtime(self):
        self.settings.save(); self._apply_to_runner(); self.runner.restart_next()
        self.history.custom.sync()

    def _model_menu(self):
        m = QMenu(self)
        for val, label in self.MODELS:
            a = m.addAction(label); a.setCheckable(True); a.setChecked(self.settings.model == val)
            a.triggered.connect(lambda _=False, v=val: self._set_model(v))
        custom = self.settings.model not in dict(self.MODELS)
        o = m.addAction("Outro modelo…" + (f" ({self.settings.model})" if custom else "")); o.setCheckable(True); o.setChecked(custom)
        o.triggered.connect(self._custom_model)
        m.exec(self.model_b.mapToGlobal(self.model_b.rect().topLeft() - self.model_b.rect().bottomLeft() * 0))

    def _set_model(self, v: str):
        self.settings.model = v; self._changed_runtime()

    def _custom_model(self):
        txt, ok = QInputDialog.getText(self, "Modelo", "Nome completo do modelo:", text=self.settings.model)
        if ok:
            self._set_model(txt.strip())

    def _mode_menu(self):
        m = QMenu(self)
        for val, label in self.MODES:
            a = m.addAction(label); a.setCheckable(True); a.setChecked(self.settings.perm_mode == val)
            a.triggered.connect(lambda _=False, v=val: (setattr(self.settings, "perm_mode", v), self._changed_runtime()))
        m.exec(self.mode_b.mapToGlobal(self.mode_b.rect().topLeft()))

    def _toggle_chrome(self):
        self.settings.chrome = not self.settings.chrome; self._changed_runtime()

    # ---- chats, projetos e memorias do Claude Code
    def toggle_history(self):
        if self._collapsed:
            self.toggle_minimize()
        if self.stack.currentIndex() == 1:
            self.stack.setCurrentIndex(0); return
        self.history.reload(); self.stack.setCurrentIndex(1); self.history.search.setFocus()

    def _enter_chat(self):
        self.doc = None; self.stack.setCurrentIndex(0); self._stick = True

    def _label(self):
        proj = history.os.path.basename(self.runner.cwd.rstrip("/")) or self.runner.cwd
        if self.runner.busy:
            st = "Respondendo…" if not self._first else "Pensando…"
        elif self._collapsed:
            st = "pronto" if self.messages else "clique para abrir"
        else:
            st = self.runner.session_id[:8] if self.runner.session_id else ""
        self.sub.setText(f"{proj} · {st}" if st else proj)

    def open_session(self, project, session):
        self.runner.stop()
        self.runner.cwd = project.cwd; self.runner.session_id = session.id
        self.messages = history.load_messages(session.path)
        self.status = ""; self._enter_chat(); self._label(); self._render(); self.input.setFocus()

    def terminal_in(self, project):
        self.runner.stop()
        self.runner.cwd = project.cwd; self.runner.session_id = None; self._label(); self.expand_terminal.emit()

    def new_chat_in(self, project):
        self.runner.stop()
        self.runner.cwd = project.cwd; self.runner.session_id = None
        self.messages.clear(); self.status = ""; self._enter_chat(); self._label(); self._render(); self.input.setFocus()

    def open_memory(self, title: str, path: str):
        body = history.read_memory(path)
        self.doc = (f'<p style="font-family:Inter;font-size:12px"><a style="color:{render.ACCENT}" href="pet:back">← voltar ao chat</a>'
                    f'<span style="color:{render.MUTED}">&nbsp;&nbsp;Memória · {title}</span></p>'
                    f'<div style="font-family:{render.SERIF};font-size:14px;color:{render.SOFT}">{render.md_to_html(body)}</div>')
        self.stack.setCurrentIndex(0); self._stick = False; self._render(); self.view.verticalScrollBar().setValue(0)

    def _anchor(self, url: QUrl):
        if url.scheme() == "pet":
            self._enter_chat(); self._render()
        else:
            QDesktopServices.openUrl(url)

    # ---- clicar fora minimiza; clicar na barra restaura
    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange:
            if self.isActiveWindow():
                self._was_active = True
            elif self._was_active and self.settings.auto_minimize and self.isVisible() and not self._collapsed:
                QTimer.singleShot(150, self._minimize_if_unfocused)
        super().changeEvent(e)

    def _minimize_if_unfocused(self):
        if self.isVisible() and not self._collapsed and not self.isActiveWindow() \
                and not (QApplication.activePopupWidget() or QApplication.activeModalWidget()):
            self.toggle_minimize()

    def mousePressEvent(self, e):
        if self._collapsed and e.button() == Qt.MouseButton.LeftButton:
            self.toggle_minimize(); self.activateWindow(); return
        super().mousePressEvent(e)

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
        self.min_b.setText("▭" if c else "—"); self.min_b.setToolTip("Restaurar" if c else "Minimizar")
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

    def _send_text(self, prompt: str, shown: str):
        if self.runner.busy:
            return
        if self.doc is not None or self.stack.currentIndex() != 0:
            self._enter_chat()
        self.clear_attachment()
        self.messages.append({"role": "user", "text": shown})
        self.messages.append({"role": "assistant", "parts": []})
        self._first = True; self._stick = True
        self.runner.ask(prompt)
        self._render()

    def new_chat(self):
        self.runner.reset(); self.messages.clear(); self.status = ""; self._enter_chat(); self._label(); self._render()

    # ---- eventos do claude
    def _cur(self):
        return self.messages[-1]["parts"] if self.messages and self.messages[-1]["role"] == "assistant" else None

    def _on_started(self):
        self.status = "Pensando…"
        self.send_b.setText("■"); self.send_b.setEnabled(True); self._label()
        self.typing_changed.emit("thinking")

    def _on_tool(self, text: str):
        parts = self._cur()
        if parts is not None:
            parts.append(("tool", text)); self.status = ""; self._schedule()

    def _on_delta(self, s: str):
        parts = self._cur()
        if parts is None:
            return
        if self._first:
            self._first = False; self.typing_changed.emit("typing"); self._label()
        self.status = ""
        if parts and parts[-1][0] == "text":
            parts[-1] = ("text", parts[-1][1] + s)
        else:
            parts.append(("text", s))
        self._schedule()

    def _on_finished(self, ok: bool):
        self.status = "" if ok else "Interrompido"
        self.send_b.setText("↑"); self._on_text()
        self._label()
        self._render()
        self.typing_changed.emit("idle" if ok else "error")

    # ---- desenho
    def _schedule(self):
        if not self._render_timer.isActive():
            self._render_timer.start()

    def _on_scroll(self, v):
        sb = self.view.verticalScrollBar()
        self._stick = v >= sb.maximum() - 24

    def _render(self):
        sb = self.view.verticalScrollBar(); pos = sb.value()
        if self.doc is not None:
            self.view.setHtml(f'<body style="background-color:{render.BG}">{self.doc}</body>'); return
        self.view.setHtml(render.conversation_html(self.messages, self.status) if self.messages else render.welcome_html())
        sb.setValue(sb.maximum() if self._stick else pos)

    def show_near(self, x: int, y: int):
        scr = QApplication.screenAt(self.mapToGlobal(self.rect().center())) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        px = min(max(g.left(), x), g.right() - self.width())
        py = max(g.top(), y - self.height() - 8)
        self.move(px, py)
        self._was_active = False
        self.show(); self.raise_(); self.activateWindow()
        if not self._collapsed:
            self.input.setFocus()

"""Aba Agentes: o que esta rodando, o que esta agendado e um formulario para criar ou agendar novos."""
import datetime as dt, os, time
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QSizePolicy, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea,
                               QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from . import render
from .bgagents import BgService, is_trusted, waiting_label
from .schedules import DAYS, KINDS, Scheduler, describe, next_occurrence, valid_time, when_text
from .tasks import Task, TaskManager, templates
from .ui import Select, Switch, menu
from .widgets import EmptyState, SectionHeader, glyph_widget, icon_button
from . import icons
from .tasks import risk_flags as tasks_risk

MODELS = [("", "Padrão do Claude Code"), ("auto", "Automático (Haiku nos pedidos simples)"), ("fable", "Fable"), ("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku")]
STATUS = {"queued": ("◌", "#9c9a92", "na fila"), "running": ("●", "#d97757", "rodando"), "waiting": ("▲", "#e5b94e", "esperando você"),
          "done": ("✓", "#6fbf73", "pronto"), "failed": ("✕", "#e5645c", "falhou"), "canceled": ("–", "#9c9a92", "cancelada")}
SECT = f"color:{render.MUTED};font-family:Inter;font-size:10px;font-weight:700;letter-spacing:1px;"

def mmss(sec: float) -> str:
    sec = int(sec); return f"{sec // 60}:{sec % 60:02d}"

def ago(ms: float) -> str:
    s = max(0, time.time() - ms / 1000)
    return "agora" if s < 60 else f"{int(s // 60)} min" if s < 3600 else f"{int(s // 3600)} h" if s < 86400 else f"{int(s // 86400)} d"

class AgentRow(QWidget):
    clicked = Signal()

    def __init__(self, glyph, color, title, sub, actions=(), switch=None, dim=False, clickable=False):
        super().__init__(); self.setObjectName("trow"); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._clickable = clickable
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        ic = glyph_widget(glyph, color)
        t = QLabel(title if len(title) < 50 else title[:49] + "…"); t.setObjectName("cardTitle")
        s = QLabel(sub); s.setObjectName("cardSub"); s.setWordWrap(False)
        if dim:
            t.setStyleSheet(f"color:{render.MUTED};")
        for w in (ic, t, s):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        for w in (t, s):
            w.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred); w.setMinimumWidth(0)     # o texto se ajusta; nao empurra o interruptor para fora
        col = QVBoxLayout(); col.setSpacing(1); col.addWidget(t); col.addWidget(s)
        row = QHBoxLayout(self); row.setContentsMargins(10, 9, 8, 9); row.setSpacing(10)
        row.addWidget(ic); row.addLayout(col, 1)
        if switch is not None:
            sw = Switch(); sw.setChecked(switch[0]); sw.toggled.connect(switch[1]); row.addWidget(sw)
        if actions:
            more = icon_button("more", "Ações")
            more.clicked.connect(lambda _=False, b=more: self._menu(actions, b)); row.addWidget(more)

    def _menu(self, actions, btn):
        m = menu(self)
        for label, cb in actions:
            if label == "-":
                m.addSeparator()
            else:
                m.addAction(label).triggered.connect(lambda _=False, c=cb: c())
        m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def mousePressEvent(self, e):
        if self._clickable and e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

class AgentsPanel(QWidget):
    open_task = Signal(object)
    toast = Signal(str, str, object)

    def __init__(self, mgr: TaskManager, cwd_provider):
        super().__init__()
        self.mgr, self.cwd_provider = mgr, cwd_provider
        self.sched = Scheduler(); self.bg = BgService()
        self.projects: list = []
        self.form_open = False
        # --- entrada rapida
        self.input = QLineEdit(); self.input.setObjectName("search"); self.input.setPlaceholderText("Delegar agora ao Claude… (roda em segundo plano)")
        self.input.setAccessibleName("Delegar uma tarefa agora")
        self.run_b = QPushButton("Rodar"); self.run_b.setObjectName("run"); self.run_b.setCursor(Qt.CursorShape.PointingHandCursor)
        top = QHBoxLayout(); top.setSpacing(6); top.addWidget(self.input, 1); top.addWidget(self.run_b)
        self.new_b = QPushButton("  Novo agente ou agendamento"); self.new_b.setIcon(icons.icon("plus", render.SOFT, 16)); self.new_b.setObjectName("ghost"); self.new_b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.plan_b = QPushButton("  Planejar uma meta"); self.plan_b.setIcon(icons.icon("branch", render.SOFT, 16)); self.plan_b.setObjectName("ghost"); self.plan_b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.plan_b.setToolTip("Descreva uma meta grande: o Claude quebra em tarefas encadeadas e você aprova antes de rodar"); self.plan_b.clicked.connect(self.open_planner)
        self.day_b = QPushButton("  Preparar meu dia"); self.day_b.setIcon(icons.icon("calendar", render.SOFT, 16)); self.day_b.setObjectName("ghost"); self.day_b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.day_b.setToolTip("Um agente lê a sua agenda e e-mail (pelos conectores do Claude) e o que ficou pendente no projeto, e devolve as 3 prioridades de hoje"); self.day_b.clicked.connect(self.prepare_day)
        self.build_form()
        self.info = QTextBrowser(); self.info.setFixedHeight(150); self.info.hide()
        self.info.setStyleSheet(f"QTextBrowser{{background:{render.PANEL};border:1px solid {render.BORDER};border-radius:12px;padding:6px;font-family:'JetBrains Mono','Noto Sans Mono',monospace;font-size:10px;color:{render.SOFT};}}")
        self.stat = QLabel(); self.stat.setObjectName("stat")
        # --- lista
        self.body = QWidget(); self.body.setObjectName("inner"); self.bl = QVBoxLayout(self.body); self.bl.setContentsMargins(0, 0, 8, 8); self.bl.setSpacing(2)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.Shape.NoFrame); self.scroll.setWidget(self.body)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet(f"QScrollArea{{background:{render.BG};border:none;}} QWidget#inner{{background:{render.BG};}}")
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(8)
        self.form_scroll = QScrollArea(); self.form_scroll.setWidgetResizable(True); self.form_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.form_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.form_scroll.setWidget(self.form); self.form_scroll.hide()
        self.form_scroll.setStyleSheet(f"QScrollArea{{background:{render.BG};border:none;}}")
        lay.addLayout(top); brow = QHBoxLayout(); brow.setSpacing(6); brow.addWidget(self.new_b, 1); brow.addWidget(self.plan_b); lay.addLayout(brow); lay.addWidget(self.day_b); lay.addWidget(self.form_scroll, 1); lay.addWidget(self.info); lay.addWidget(self.stat); lay.addWidget(self.scroll, 1)
        self.run_b.clicked.connect(self.quick_run); self.input.returnPressed.connect(self.quick_run); self.new_b.clicked.connect(self.toggle_form)
        self._pending = QTimer(self, singleShot=True, interval=60); self._pending.timeout.connect(self.refresh)
        for sig in (mgr.changed, self.sched.changed, self.bg.changed):
            sig.connect(lambda: self._pending.start())
        self.sched.fire.connect(self.run_schedule)

    # ---------------- formulario
    def build_form(self):
        self.editing = None            # Schedule em edicao (None = criando um novo)
        f = self.form = QFrame(); f.setObjectName("attach")
        l = QVBoxLayout(f); l.setContentsMargins(12, 10, 12, 12); l.setSpacing(8)
        lab = lambda t: (lambda x: (x.setObjectName("cardSub"), x)[1])(QLabel(t))
        self.f_name = QLineEdit(); self.f_name.setObjectName("search"); self.f_name.setPlaceholderText("Nome (opcional)…")
        self.f_prompt = QPlainTextEdit(); self.f_prompt.setPlaceholderText("O que o agente deve fazer…"); self.f_prompt.setFixedHeight(66)
        self.f_prompt.setStyleSheet(f"QPlainTextEdit{{background:{render.PANEL};color:{render.TEXT};border:1px solid {render.BORDER};border-radius:10px;padding:6px 8px;font-family:Inter;font-size:12px;}}QPlainTextEdit:focus{{border-color:{render.ACCENT};}}")
        self.f_tpl = Select(); self.f_tpl.addItem("Modelo pronto…", None)
        for t in templates():
            self.f_tpl.addItem(t["label"], t["prompt"])
        self.f_tpl.currentIndexChanged.connect(lambda _: self.f_tpl.currentData() and (self.f_prompt.setPlainText(self.f_tpl.currentData()), self.f_tpl.setCurrentIndex(0)))
        self.f_proj = Select(); self.f_model = Select()
        for v, t in MODELS: self.f_model.addItem(t, v)
        self.f_when = Select(); self.f_when.addItem("Agora", "now")
        for k, t in KINDS.items(): self.f_when.addItem(t, k)
        self.f_time = QLineEdit("08:00"); self.f_time.setObjectName("search"); self.f_time.setPlaceholderText("HH:MM…"); self.f_time.setFixedWidth(84)
        self.f_date = QLineEdit((dt.date.today() + dt.timedelta(days=1)).isoformat()); self.f_date.setObjectName("search"); self.f_date.setPlaceholderText("AAAA-MM-DD…"); self.f_date.setFixedWidth(112)
        self.f_days = []
        dr = QHBoxLayout(); dr.setSpacing(4)
        for i, d in enumerate(DAYS):
            b = QPushButton(d); b.setObjectName("chip"); b.setCheckable(True); b.setCursor(Qt.CursorShape.PointingHandCursor); b.setFixedWidth(46); self.f_days.append(b); dr.addWidget(b)
        self.days_w = QWidget(); self.days_w.setLayout(dr); self.days_w.hide()
        self.f_where = Select(); self.f_where.addItem("No pet · aprovações pela caixa Sim/Não", "pet"); self.f_where.addItem("Em segundo plano do Claude · sobrevive ao pet", "bg")
        self.f_min = QLineEdit(); self.f_min.setObjectName("search"); self.f_min.setPlaceholderText("Limite de tempo (min)…"); self.f_min.setToolTip("O agente é parado ao passar disso. Vazio = sem limite.")
        self.f_usd = QLineEdit(); self.f_usd.setObjectName("search"); self.f_usd.setPlaceholderText("Limite de custo (US$)…"); self.f_usd.setToolTip("O agente é parado ao passar disso. Vazio = sem limite.")
        self.f_idle = Switch("Só quando eu estiver parado (pausa se eu voltar)"); self.f_idle.setToolTip("Começa quando o computador fica ocioso e pausa quando você volta. No Linux/KDE a ociosidade vem do sistema e só marca depois que a tela escurece ou bloqueia.")
        self.f_prio = Switch("Prioridade alta: passa na frente na fila"); self.f_retry = Select()
        for n, lbl in ((0, "Não repetir se falhar"), (1, "Tentar de novo 1 vez se falhar"), (2, "Tentar de novo até 2 vezes"), (3, "Tentar de novo até 3 vezes")): self.f_retry.addItem(lbl, n)
        self.f_after = Select(); self.f_after.addItem("Rodar assim que houver vaga", None)
        self.f_iso = Switch("Cópia isolada (git worktree): não mexe no seu projeto até você mesclar"); self.f_iso.setToolTip("Automático quando outro agente já está no mesmo repositório. Parte do último commit: mudanças ainda não commitadas não aparecem lá.")
        self.f_err = QLabel(); self.f_err.setWordWrap(True); self.f_err.setStyleSheet("color:#ff8a80;font-family:Inter;font-size:11px;"); self.f_err.hide()
        self.f_go = QPushButton("Rodar agora"); self.f_go.setObjectName("run"); self.f_cancel = QPushButton("Cancelar"); self.f_cancel.setObjectName("ghost")
        for b in (self.f_go, self.f_cancel): b.setCursor(Qt.CursorShape.PointingHandCursor)
        when_row = QHBoxLayout(); when_row.setSpacing(6); when_row.addWidget(self.f_when, 1); when_row.addWidget(self.f_time); when_row.addWidget(self.f_date)
        btns = QHBoxLayout(); btns.addStretch(); btns.addWidget(self.f_cancel); btns.addWidget(self.f_go)
        l.addWidget(self.f_name); l.addWidget(self.f_prompt); l.addWidget(self.f_tpl)
        l.addWidget(lab("Projeto")); l.addWidget(self.f_proj); l.addWidget(lab("Quando")); l.addLayout(when_row); l.addWidget(self.days_w)
        lim = QHBoxLayout(); lim.setSpacing(6); lim.addWidget(self.f_min); lim.addWidget(self.f_usd)
        l.addWidget(lab("Modelo")); l.addWidget(self.f_model); l.addWidget(lab("Onde roda")); l.addWidget(self.f_where); l.addWidget(lab("Limites (opcional)")); l.addLayout(lim); l.addWidget(lab("Fila")); l.addWidget(self.f_after); l.addWidget(self.f_prio); l.addWidget(self.f_idle); l.addWidget(self.f_retry); l.addWidget(self.f_iso); l.addWidget(self.f_err); l.addLayout(btns)
        self.f_when.currentIndexChanged.connect(self._when_changed); self.f_cancel.clicked.connect(self.toggle_form); self.f_go.clicked.connect(self.submit_form)
        self._when_changed()

    def _when_changed(self, *_):
        k = self.f_when.currentData()
        self.f_time.setVisible(k != "now"); self.f_date.setVisible(k == "once"); self.days_w.setVisible(k == "weekly")
        self.f_go.setText("Rodar agora" if k == "now" else "Salvar alterações" if self.editing else "Agendar")

    def toggle_form(self):
        self.form_open = not self.form_open
        self.form_scroll.setVisible(self.form_open); self.scroll.setVisible(not self.form_open); self.stat.setVisible(not self.form_open)
        if self.form_open: self.info.hide()
        self.new_b.setText("  Fechar" if self.form_open else "  Novo agente ou agendamento"); self.new_b.setIcon(icons.icon("close" if self.form_open else "plus", render.SOFT, 16))
        if self.form_open:
            self.f_err.hide(); self.f_prompt.setFocus(); self._fill_after()
        else:
            self.editing = None; self._when_changed()

    def submit_form(self):
        prompt = self.f_prompt.toPlainText().strip(); k = self.f_when.currentData(); where = self.f_where.currentData()
        cwd = self.f_proj.currentData() or self.cwd_provider(); model = self.f_model.currentData()
        err = ""
        mins, usd = self.f_min.text().strip(), self.f_usd.text().strip().replace(",", ".")
        try:
            lim_min = int(mins) if mins else 0; lim_usd = float(usd) if usd else 0.0
            if lim_min < 0 or lim_usd < 0: raise ValueError
        except ValueError:
            lim_min, lim_usd, err = 0, 0.0, "Os limites precisam ser números positivos (minutos e dólares), ou ficar vazios."
        if not err and not prompt: err = "Escreva o que o agente deve fazer."
        if err: pass
        elif k != "now" and not valid_time(self.f_time.text().strip()): err = "Use a hora no formato HH:MM, por exemplo 08:00."
        elif k == "once":
            try:
                if dt.datetime.fromisoformat(f"{self.f_date.text().strip()} {self.f_time.text().strip()}") <= dt.datetime.now(): err = "Essa data e hora já passaram. Escolha um horário futuro."
            except ValueError: err = "Use a data no formato AAAA-MM-DD, por exemplo 2026-12-20."
        elif k == "weekly" and not any(b.isChecked() for b in self.f_days): err = "Marque pelo menos um dia da semana."
        if not err and self.editing and k == "now": err = "Para editar um agendamento, escolha quando ele roda (todo dia, uma vez…)."
        if not err and where == "bg" and not is_trusted(cwd):
            err = "O modo em segundo plano só roda na pasta (ou raiz do repositório) que você já aceitou como confiável no Claude. Abra o Claude nela uma vez, ou use «No pet»."
        if err:
            self.f_err.setText(err); self.f_err.show(); return
        name = self.f_name.text().strip() or " ".join(prompt.split())[:40]
        if self.editing:
            s = self.editing
            s.name, s.prompt, s.cwd, s.project, s.kind, s.time = name, prompt, cwd, os.path.basename(cwd.rstrip("/")) or cwd, k, self.f_time.text().strip()
            s.date = self.f_date.text().strip() if k == "once" else ""; s.days = [i for i, b in enumerate(self.f_days) if b.isChecked()]; s.where, s.model = where, model; s.max_minutes, s.max_cost, s.isolate = lim_min, lim_usd, self.f_iso.isChecked()
            self.sched.save(); self.sched.changed.emit()
            n = next_occurrence(s, dt.datetime.now())
            self.toast.emit(f"Agendamento atualizado: {name}" + (f" · próxima: {when_text(n, dt.datetime.now())}" if n else ""), "", None)
            self.f_prompt.clear(); self.f_name.clear(); self.toggle_form(); return
        if k == "now":
            self.start(prompt, cwd, name, model, where, "", self.f_iso.isChecked(), lim_min, lim_usd, 1 if self.f_prio.isChecked() else 0, [self.f_after.currentData()] if self.f_after.currentData() else [], self.f_retry.currentData() or 0, self.f_idle.isChecked())
            if where != "bg":
                self.toast.emit(f"Agente iniciado: {name}", "", None)      # em segundo plano o aviso vem depois, com o resultado do --bg
        else:
            s = self.sched.add(name=name, prompt=prompt, cwd=cwd, project=os.path.basename(cwd.rstrip("/")) or cwd, kind=k, time=self.f_time.text().strip(),
                               date=self.f_date.text().strip() if k == "once" else "", days=[i for i, b in enumerate(self.f_days) if b.isChecked()],
                               where=where, model=model, max_minutes=lim_min, max_cost=lim_usd, isolate=self.f_iso.isChecked())
            n = next_occurrence(s, dt.datetime.now())
            self.toast.emit(f"Agendado: {name}" + (f" · próxima: {when_text(n, dt.datetime.now())}" if n else ""), "", None)
        self.f_prompt.clear(); self.f_name.clear(); self.f_min.clear(); self.f_usd.clear(); self.f_iso.setChecked(False); self.f_prio.setChecked(False); self.f_idle.setChecked(False); self.f_retry.setCurrentIndex(0); self.toggle_form()

    # ---------------- execucao
    def start(self, prompt, cwd, name, model, where, origin, isolate=False, max_minutes=0, max_cost=0.0, priority=0, deps=None, retries=0, idle_only=False):
        if where == "bg":
            self.bg.start_bg(prompt, cwd, name, model, lambda ok, info: self.toast.emit(
                f"Agente em segundo plano: {name} ({info})" if ok else f"Não consegui iniciar «{name}»: {info}", "", None))
        else:
            self.mgr.add(prompt, cwd, model=model, title=name, origin=origin, isolate=isolate, max_minutes=max_minutes, max_cost=max_cost, priority=priority, deps=deps, max_retries=retries, idle_only=idle_only)

    def _fill_after(self):
        """Lista as tarefas que ainda nao terminaram, para encadear: 'rodar so depois de…'."""
        cur = self.f_after.currentData()
        self.f_after.clear(); self.f_after.addItem("Rodar assim que houver vaga", None)
        for t in self.mgr.tasks:
            if t.status in ("queued", "running", "waiting"):
                self.f_after.addItem("Depois de: " + t.title[:50], t.id)
        i = self.f_after.findData(cur); self.f_after.setCurrentIndex(max(i, 0))

    def edit_schedule(self, s):
        """Abre o formulario com os dados do agendamento; salvar atualiza o mesmo (nao cria outro)."""
        if not self.form_open:
            self.toggle_form()
        self.editing = s
        self.f_name.setText(s.name); self.f_prompt.setPlainText(s.prompt)
        i = self.f_proj.findData(s.cwd)
        if i < 0:
            self.f_proj.addItem(s.project or s.cwd, s.cwd); i = self.f_proj.count() - 1
        self.f_proj.setCurrentIndex(i)
        self.f_model.setCurrentIndex(max(0, self.f_model.findData(s.model))); self.f_where.setCurrentIndex(max(0, self.f_where.findData(s.where)))
        self.f_when.setCurrentIndex(max(0, self.f_when.findData(s.kind))); self.f_time.setText(s.time)
        if s.date: self.f_date.setText(s.date)
        for j, b in enumerate(self.f_days): b.setChecked(j in s.days)
        self.f_min.setText(str(s.max_minutes) if s.max_minutes else ""); self.f_usd.setText(f"{s.max_cost:g}" if s.max_cost else ""); self.f_iso.setChecked(s.isolate)
        self._when_changed(); self.f_err.hide()
        self.new_b.setText("  Cancelar edição"); self.new_b.setIcon(icons.icon("close", render.SOFT, 16))

    def run_schedule(self, s):
        self.start(s.prompt, s.cwd, s.name, s.model, s.where, "agendado", s.isolate, s.max_minutes, s.max_cost)
        self.toast.emit(f"Rodando agendado: {s.name}", "", None)

    def quick_run(self):
        text = self.input.text().strip()
        if text:
            self.mgr.add(text, self.proj_default()); self.input.clear()

    def proj_default(self):
        return self.cwd_provider()

    # ---------------- exibicao
    def reload(self, projects):
        self.projects = projects
        cur = self.cwd_provider(); keep = self.f_proj.currentData()
        self.f_proj.clear(); self.f_proj.addItem(f"Pasta atual · {os.path.basename(cur.rstrip('/')) or cur}", cur)
        for pr in projects:
            if pr.cwd != cur: self.f_proj.addItem(pr.name, pr.cwd)
        self.refresh()

    def showEvent(self, e):
        super().showEvent(e); self.bg.start_polling(); self.refresh()

    def hideEvent(self, e):
        super().hideEvent(e)
        try:
            self.bg.stop_polling()
        except RuntimeError:
            pass                       # fechando o app

    def _sect(self, text, n=None):
        self.bl.addWidget(SectionHeader(text, n))

    def _empty(self, text, scene=None, title=""):
        if scene:
            self.bl.addWidget(EmptyState(scene, title or text, text if title else "", compact=True)); return
        l = QLabel(text); l.setObjectName("cardSub"); l.setWordWrap(True); l.setStyleSheet(l.styleSheet() + "margin-left:8px;"); self.bl.addWidget(l)

    def refresh(self):
        sb = self.scroll.verticalScrollBar(); pos = sb.value()
        while self.bl.count():
            it = self.bl.takeAt(0)
            w_ = it.widget()
            if w_:
                w_.hide(); w_.setParent(None); w_.deleteLater()      # some na hora (nao fica desenhado por baixo do novo)
        now = dt.datetime.now()
        n_ok, secs = self.mgr.today_stats(); cost = self.mgr.today_cost()
        self.stat.setText(f"Hoje: {n_ok} concluída{'s' if n_ok != 1 else ''} · {int(secs // 60)} min delegados" + (f" · US$ {cost:.2f}" if cost >= 0.005 else ""))
        # --- rodando agora
        running = [t for t in self.mgr.tasks if t.status in ("running", "waiting", "queued")]
        sess = [s for s in self.bg.sessions if s.get("state") != "done"]
        self._sect("RODANDO AGORA", len(running) + len(sess))
        for t in sorted(running, key=lambda t: {"waiting": 0, "running": 1}.get(t.status, 2)):
            g, c, lb = STATUS[t.status]
            if t.status == "queued" and t.deps:
                names = [x.title[:24] for x in self.mgr.tasks if x.id in t.deps and x.status != "done"]
                lb = "espera " + ", ".join(f"«{n}»" for n in names) if names else lb
            sub = f"{t.project} · no pet · {lb} · {mmss(t.elapsed)}" + (f" · {t.tools} ações" if t.tools else "") + (" · agendado" if t.origin else "") + (" · prioridade alta" if t.priority else "") + (f" · {t.note}" if t.note and t.status != "done" else "")
            r = AgentRow(g, c, t.title, sub, actions=[("Ver conversa", lambda t=t: self.open_task.emit(t)), ("-", None), ("Cancelar", lambda t=t: self.mgr.cancel(t.id))], clickable=True)
            r.clicked.connect(lambda t=t: self.open_task.emit(t)); self.bl.addWidget(r)
        for s in sess:
            kind = s.get("kind"); st = s.get("status", "")
            lbl = {"busy": "trabalhando", "idle": "parado", "waiting": waiting_label(s)}.get(st, st)
            col = {"busy": "#d97757", "waiting": "#e5b94e"}.get(st, "#6fbf73" if kind == "interactive" else "#9c9a92")
            where = "terminal" if kind == "interactive" else "segundo plano"
            sub = f"{os.path.basename(s.get('cwd', '').rstrip('/')) or s.get('cwd', '')} · {where} · {lbl} · há {ago(s.get('startedAt', 0))}"
            acts = []
            if kind != "interactive":
                sid = s.get("id", "")
                acts = [("Responder no terminal" if st == "waiting" else "Abrir no terminal", lambda sid=sid: self.bg.attach_in_terminal(sid)), ("Ver log", lambda sid=sid: self.show_log(sid)), ("-", None),
                        ("Parar", lambda sid=sid: self.bg.stop(sid)), ("Remover", lambda sid=sid: self.bg.remove(sid))]
            self.bl.addWidget(AgentRow("●" if st == "busy" else "○", col, s.get("name") or s.get("id", "agente"), sub, actions=acts))
        if not running and not sess:
            self._empty("Delegue uma tarefa ou agende um agente em «Novo agente ou agendamento».", "vazio-agentes", "Nenhum agente rodando")
        if self.bg.error and not self.bg.sessions:
            self._empty("Não consegui listar os agentes do Claude: " + self.bg.error)
        # --- caixa de revisao: terminou com mudancas que ninguem aprovou
        review = sorted([t for t in self.mgr.tasks if t.pending_review], key=lambda t: -(t.finished or 0))
        if not review and any(t.status == "done" for t in self.mgr.tasks):
            self._sect("PARA REVISAR", 0); self._empty("Quando um agente terminar com mudanças, elas aparecem aqui para você aprovar.", "vazio-revisar", "Nada para revisar")
        if review:
            self._sect("PARA REVISAR", len(review))
            for t in review:
                nf, ad, de = t.stat; iso = bool(t.worktree) and os.path.isdir(t.worktree) and not t.merged
                flags = tasks_risk(t)
                sub = f"{t.project} · {nf} arquivo{'s' if nf != 1 else ''} +{ad} −{de}" + (" · cópia isolada" if iso else "") + (f" · {t.note}" if t.note else "") + (" · atenção: " + flags[0] if flags else "") + (f" · {t.review.splitlines()[0][:70]}" if t.review and t.review != "Revisando…" else " · revisando…" if t.review else "")
                acts = [("Ver mudanças", lambda t=t: self.open_task.emit(t)),
                        (("Mesclar no projeto…", lambda t=t: self.mgr.request_merge(t)) if iso else ("Commitar…", lambda t=t: self.mgr.request_commit(t))),
                        ("Revisar com o Haiku", lambda t=t: self.mgr.request_review(t)), ("Desfazer tudo…", lambda t=t: self.mgr.request_undo(t)),
                        ("Dispensar", lambda t=t: self.mgr.dismiss(t))] + ([("Descartar…", lambda t=t: self.mgr.request_discard(t))] if iso else [])
                r = AgentRow("◆", "#d97757", t.title, sub, actions=acts, clickable=True); r.clicked.connect(lambda t=t: self.open_task.emit(t)); self.bl.addWidget(r)
            if len(review) > 1:
                b = QPushButton(f"Aprovar os {len(review)} (um a um, com confirmação)"); b.setObjectName("back"); b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _=False, rv=list(review): self.approve_all(rv)); self.bl.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        # --- receitas
        from . import recipes
        self._sect("RECEITAS", len(recipes.load()))
        for r in recipes.load():
            self.bl.addWidget(AgentRow("▶", "#d97757", r["name"], f"{len(r['steps'])} passos em sequência" + (" · pergunta um texto" if recipes.needs_text(r) else ""),
                                       actions=[("Rodar", lambda r=r: self.run_recipe(r)), ("Editar", lambda r=r: self.edit_recipe(r)), ("-", None), ("Apagar", lambda r=r: (recipes.remove(r["name"]), self.refresh()))]))
        nb = QPushButton("Nova receita"); nb.setObjectName("back"); nb.setIcon(icons.icon("plus", render.MUTED, 15)); nb.setCursor(Qt.CursorShape.PointingHandCursor); nb.clicked.connect(lambda: self.edit_recipe(None)); self.bl.addWidget(nb, 0, Qt.AlignmentFlag.AlignLeft)
        # --- agendados
        self._sect("AGENDADOS", len(self.sched.items))
        for s in sorted(self.sched.items, key=lambda s: (not s.enabled, next_occurrence(s, now) or dt.datetime.max)):
            n = next_occurrence(s, now)
            nxt = ("próxima: " + when_text(n, now)) if (s.enabled and n) else ("desligado" if not s.enabled else "concluído")
            sub = f"{nxt} · {describe(s)} · {s.project} · {'no pet' if s.where == 'pet' else 'segundo plano'}"
            r = AgentRow("⏱" if s.enabled else "⏸", "#d97757" if s.enabled else "#9c9a92", s.name, sub, dim=not s.enabled,
                         switch=(s.enabled, lambda v, sid=s.id: self.sched.set_enabled(sid, v)),
                         actions=[("Rodar agora", lambda s=s: self.run_schedule(s)), ("Editar", lambda s=s: self.edit_schedule(s)), ("-", None), ("Excluir", lambda s=s: self.delete_schedule(s))])
            self.bl.addWidget(r)
        if not self.sched.items:
            self._empty("Em «Novo agente ou agendamento», escolha quando rodar: uma vez, todo dia, dias úteis ou dias da semana.", "vazio-agendados", "Nada agendado")
        # --- concluidos
        done = sorted([t for t in self.mgr.tasks if t.status in ("done", "failed", "canceled") and not t.pending_review], key=lambda t: -(t.finished or 0))[:6]
        bgdone = [s for s in self.bg.sessions if s.get("state") == "done"][:4]
        if done or bgdone:
            self._sect("CONCLUÍDOS", len(done) + len(bgdone))
            for t in done:
                g, c, lb = STATUS[t.status]
                price = f" · US$ {t.cost:.2f}" if t.cost >= 0.005 else ""
                snip = " ".join(t.result.split())[:60]
                nf, ad, de = t.stat
                files = (f" · {nf} arquivo{'s' if nf != 1 else ''} +{ad} −{de}" + (f" · mesclado em {t.merged}" if t.merged else " · commitado" if t.committed else " · dispensado" if t.reviewed else "")) if nf else ""
                files += f" · {t.note}" if t.note else ""
                sub = f"{t.project} · {mmss(t.elapsed)}{price}{files}" + (f" · {snip}" if snip and t.status == "done" and not nf else f" · {lb}" if t.status != "done" else "")
                r = AgentRow(g, c, t.title, sub, actions=[("Ver resultado e continuar", lambda t=t: self.open_task.emit(t)), ("-", None), ("Remover", lambda t=t: self.remove_task(t))], clickable=True)
                r.clicked.connect(lambda t=t: self.open_task.emit(t)); self.bl.addWidget(r)
            for s in bgdone:
                sid = s.get("id", "")
                self.bl.addWidget(AgentRow("✓", "#6fbf73", s.get("name") or sid, f"{os.path.basename(s.get('cwd', '').rstrip('/'))} · segundo plano · há {ago(s.get('startedAt', 0))}",
                                           actions=[("Ver log", lambda sid=sid: self.show_log(sid)), ("Abrir no terminal", lambda sid=sid: self.bg.attach_in_terminal(sid)), ("-", None), ("Remover", lambda sid=sid: self.bg.remove(sid))]))
            if any(t.status in ("done", "failed", "canceled") for t in self.mgr.tasks):
                b = QPushButton("Limpar concluídas"); b.setObjectName("back"); b.setCursor(Qt.CursorShape.PointingHandCursor); b.clicked.connect(self.clear_done); self.bl.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        self.bl.addStretch(); sb.setValue(pos)

    # ---------------- acoes
    def prepare_day(self):
        """Confere quais conexoes (agenda, e-mail, chat) estao ligadas e roda o agente do dia. So leitura."""
        from . import dayplan
        from .mcpui import McpService
        self.day_b.setEnabled(False); self.toast.emit("Verificando as suas conexões…", "", None)
        svc = self._day_svc = McpService()
        def ready():
            if svc.loading:
                return
            svc.changed.disconnect(ready); self.day_b.setEnabled(True)
            found = dayplan.find(svc.items)
            if not found:
                from PySide6.QtWidgets import QMessageBox
                box = QMessageBox(self); box.setWindowTitle("Preparar meu dia"); box.setIcon(QMessageBox.Icon.Information)
                box.setText("Não achei agenda nem e-mail conectados.\n\nConecte o Google Calendar, o Gmail ou o Slack em claude.ai/settings/connectors (eles aparecem na aba Conexões) para o agente ler sua agenda e caixa de entrada.\n\nQuer rodar mesmo assim, só com o que ficou pendente no projeto?")
                ok = box.addButton("Rodar mesmo assim", QMessageBox.ButtonRole.AcceptRole); box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole); box.exec()
                if box.clickedButton() is not ok:
                    return
            self.mgr.add(dayplan.prompt(found), self.cwd_provider(), title="Preparar meu dia")
            self.toast.emit("Agente preparando o seu dia" + (f" ({', '.join(m.title for m in found[:3])})" if found else ""), "", None); self.refresh()
        svc.changed.connect(ready); svc.refresh()

    def open_planner(self):
        from .planui import PlanDialog
        d = PlanDialog(self, self.cwd_provider(), self.mgr)
        if d.exec() and getattr(d, "made", None):
            self.toast.emit(f"Plano: {len(d.made)} tarefas na fila", "", None); self.refresh()

    def run_recipe(self, r: dict):
        from PySide6.QtWidgets import QInputDialog
        from . import recipes
        text = ""
        if recipes.needs_text(r):
            text, ok = QInputDialog.getText(self, r["name"], "Sobre o quê? (entra onde a receita usa {texto})")
            if not ok:
                return
        tasks = recipes.run(r, self.cwd_provider(), self.mgr, text)
        self.toast.emit(f"Receita «{r['name']}»: {len(tasks)} passos na fila", "", None)

    def edit_recipe(self, r):
        from .recipeui import RecipeDialog
        if RecipeDialog(self, r).exec():
            self.refresh()

    def approve_all(self, tasks: list):
        """Pede a confirmacao de cada resultado, na ordem: nada e commitado nem mesclado sem o seu Sim."""
        for t in tasks:
            iso = bool(t.worktree) and os.path.isdir(t.worktree) and not t.merged
            self.mgr.request_merge(t) if iso else self.mgr.request_commit(t)

    def show_log(self, sid: str):
        self.info.show(); self.info.setPlainText("Carregando o log…")
        self.bg.logs(sid, lambda text: self.info.setPlainText(text or "(sem saída ainda)"))

    def delete_schedule(self, s):
        self.sched.remove(s.id)
        self.toast.emit(f"Agendamento excluído: {s.name}", "Desfazer", lambda: (self.sched.items.append(s), self.sched.save(), self.sched.changed.emit()))

    def remove_task(self, t: Task):
        self.mgr.remove(t.id)
        self.toast.emit("Tarefa removida", "Desfazer", lambda: self.mgr.restore([t]))

    def clear_done(self):
        gone = self.mgr.clear_finished()
        if gone:
            self.toast.emit(f"{len(gone)} removida{'s' if len(gone) != 1 else ''}", "Desfazer", lambda: self.mgr.restore(gone))

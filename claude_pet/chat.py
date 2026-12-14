"""Chat no estilo do Claude: roda `claude -p` em streaming e renderiza markdown."""
import os
from PySide6.QtCore import QEvent, QPoint, QRect, QSize, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QPainter, QDesktopServices, QImage, QTextDocument, QKeySequence, QShortcut
from .settings import Settings
from PySide6.QtWidgets import QStyle, QStyleOption, QApplication, QHBoxLayout, QLabel, QPushButton, QGridLayout, QInputDialog, QFrame, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget
from . import decisions, history, icons, profiles, render
from .runner import ClaudeRunner
from .chatwidgets import Composer, CtxBar
from .chatstyle import QSS
from .historyui import HistoryPanel
from .tasks import TaskManager, risk_flags
from .ui import Switch, mark, menu
from .ux import Toast
from . import gitutil, llm


ACTIONS = [
    ("Explicar", "Explique de forma clara e curta, em português: {ref}"),
    ("Resumir", "Resuma em poucos pontos objetivos: {ref}"),
    ("Revisar", "Revise e aponte problemas, riscos e correções concretas: {ref}"),
    ("Traduzir", "Traduza para o português (se já estiver em português, para o inglês): {ref}"),
    ("Salvar no cérebro", "Use o skill save para guardar no meu cérebro do Obsidian o que for importante de: {ref}"),
    ("Resolver com um agente", "__gh_resolve__"),
    ("Revisar o PR com um agente", "__gh_review__"),
    ("Perguntar…", ""),
]
GH_ACTIONS = {"Resolver com um agente": "issue", "Revisar o PR com um agente": "pr"}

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

class ChatWindow(QWidget):
    expand_terminal = Signal()
    typing_changed = Signal(str)  # "thinking" | "typing" | "idle" | "error"

    settings_changed = Signal()
    context_warning = Signal(float)
    computer_changed = Signal(bool)
    capture_requested = Signal()

    def __init__(self, runner: ClaudeRunner, settings: Settings | None = None):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("root"); self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)    # cantos redondos de verdade
        self.runner = runner
        self.messages: list[dict] = []
        self.status = ""
        self._stick = True
        self._detached = False; self._undo = {}; self._ckpt_before = ""; self._resume = None; self._auto_handoff_pending = False
        self.setFixedSize(440, 600)
        self.setStyleSheet(QSS)
        self.setAcceptDrops(True)                                  # solte uma pasta para trocar de projeto, ou um arquivo para anexar

        # cabecalho
        title = QLabel("Claude"); title.setObjectName("title")
        self.sub = QLabel(""); self.sub.setObjectName("sub")
        tcol = QVBoxLayout(); tcol.setSpacing(0); tcol.addWidget(title); tcol.addWidget(self.sub)
        def flat(txt, tip):
            ICONS = {"☰": "menu", "＋": "plus", ">_": "terminal", "—": "minimize", "▢": "maximize", "✕": "close", "⊙": "pin"}
            b = QPushButton("" if txt in ICONS else txt); b.setProperty("class", "flat"); b.setToolTip(tip); b.setCursor(Qt.CursorShape.PointingHandCursor)
            if txt in ICONS:
                b.setIcon(icons.icon(ICONS[txt], render.SOFT, 17)); b.setIconSize(QSize(17, 17))
            b.setAccessibleName(tip.split("  (")[0]); b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setStyleSheet("")  # usa a regra de classe
            return b
        self.hist_b = flat("☰", "Chats, tarefas, projetos e plugins  (Ctrl+K)")
        new_b, term_b = flat("＋", "Novo chat  (Ctrl+N)"), flat(">_", "Continuar no terminal")
        self.new_b, self.term_b = new_b, term_b
        self.min_b, self.max_b, close_b = flat("—", "Minimizar  (Esc)"), flat("▢", "Maximizar"), flat("✕", "Fechar")
        self.pin_b = flat("⊙", "Fixar aberto: não minimiza ao clicar fora"); self.pin_b.setCheckable(True)
        head = self.head_lay = QHBoxLayout(); head.setContentsMargins(12, 10, 10, 4); head.setSpacing(2)
        head.addWidget(self.hist_b); head.addLayout(tcol); head.addStretch()
        self.usage_b = QPushButton(); self.usage_b.setObjectName("usagepill"); self.usage_b.setCursor(Qt.CursorShape.PointingHandCursor); self.usage_b.hide()
        self.usage_b.clicked.connect(lambda: (self.stack.setCurrentIndex(1), self.history.set_mode("dash")))
        head.addWidget(self.usage_b)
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
        self.input.setAcceptDrops(False)                          # o drop sobe para a janela (o campo colaria o caminho como texto)
        self.input.setFixedHeight(40); self.input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.send_b = QPushButton(); self.send_b.setIcon(icons.icon("send", "#ffffff", 17, 2.2)); self.send_b.setIconSize(QSize(17, 17)); self.send_b.setObjectName("send"); self.send_b.setFixedSize(30, 30)
        self.send_b.setCursor(Qt.CursorShape.PointingHandCursor); self.send_b.setEnabled(False)
        self.spark_b = QPushButton(); self.spark_b.setIcon(icons.icon("sparkle", render.MUTED, 17)); self.spark_b.setIconSize(QSize(17, 17)); self.spark_b.setObjectName("spark"); self.spark_b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.spark_b.setToolTip("Melhorar o prompt (reescreve de forma clara e específica antes de enviar)")
        row = QHBoxLayout(box); row.setContentsMargins(14, 6, 8, 6); row.addWidget(self.input, 1)
        row.addWidget(self.spark_b, 0, Qt.AlignmentFlag.AlignBottom); row.addWidget(self.send_b, 0, Qt.AlignmentFlag.AlignBottom)
        lay = QVBoxLayout(self); lay.setContentsMargins(1, 1, 1, 1); lay.setSpacing(0)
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
        self.history.open_profile.connect(self.edit_profile); self.history.open_decisions.connect(self.edit_decisions)
        self.tasks.notice.connect(lambda m: self.toast.show_msg(m, ms=5000))
        self.tasks.changed.connect(lambda: self.chg_task and self._show_changes(self.chg_task))
        self.history.tasks_panel.toast.connect(lambda t, a, cb: self.toast.show_msg(t, a, cb))
        self.history.plugins_panel.changed.connect(self.runner.restart_next)
        self.history.mcp_panel.changed.connect(lambda: (self._apply_to_runner(), self.runner.restart_next()))
        self.history.mcp_panel.toast.connect(lambda t: self.toast.show_msg(t, ms=3200))
        self.history.economy_panel.plugin_changed.connect(self.runner.restart_next)
        QTimer.singleShot(2500, self.history.plugins_panel.preload)      # catalogo pronto antes de voce abrir a aba
        self.stack = QStackedWidget(); self.stack.addWidget(self.view); self.stack.addWidget(self.history)
        self.ctx_bar = CtxBar()
        lay.addLayout(head); lay.addWidget(self.ctx_bar); lay.addWidget(self.stack, 1)
        self.composer_wrap = QWidget(); wrap = QVBoxLayout(self.composer_wrap); wrap.setContentsMargins(14, 6, 14, 14); wrap.setSpacing(6)
        self.model_b = QPushButton(); self.chrome_b = QPushButton("Chrome"); self.mode_b = QPushButton(); self.pc_b = QPushButton("PC"); self.cap_b = QPushButton()
        self.cap_b.setIcon(icons.icon("camera", render.MUTED, 16)); self.cap_b.setIconSize(QSize(16, 16)); self.pc_b.setIconSize(QSize(15, 15))
        self.cap_b.setToolTip("Capturar uma região da tela e anexar"); self.cap_b.clicked.connect(self.capture_requested.emit)
        self.computer = False                      # controle do PC: so por conversa, sempre comeca desligado
        for b in (self.model_b, self.chrome_b, self.mode_b, self.pc_b, self.cap_b):
            b.setObjectName("mchip"); b.setCursor(Qt.CursorShape.PointingHandCursor)
        chips = QHBoxLayout(); chips.setSpacing(6)
        for b in (self.model_b, self.chrome_b, self.mode_b, self.pc_b, self.cap_b):
            chips.addWidget(b)
        chips.addStretch()
        self.att = None                                    # anexo atual: {"kind","ref","label","sub"}
        self.att_box = QFrame(); self.att_box.setObjectName("attach"); self.att_box.hide()
        al = QVBoxLayout(self.att_box); al.setContentsMargins(12, 8, 8, 10); al.setSpacing(6)
        top = QHBoxLayout(); self.att_name = QLabel(); self.att_name.setObjectName("attname"); self.att_sub = QLabel(); self.att_sub.setObjectName("attsub")
        col = QVBoxLayout(); col.setSpacing(0); col.addWidget(self.att_name); col.addWidget(self.att_sub)
        x = QPushButton(); x.setIcon(icons.icon("close", render.MUTED, 14)); x.setObjectName("attx"); x.setCursor(Qt.CursorShape.PointingHandCursor); x.clicked.connect(self.clear_attachment)
        self.att_thumb = QLabel(); self.att_thumb.setFixedSize(56, 56); self.att_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter); self.att_thumb.hide()
        self.att_thumb.setStyleSheet(f"background:{render.PANEL};border:1px solid {render.BORDER};border-radius:8px;")
        top.addWidget(self.att_thumb); top.addLayout(col, 1); top.addWidget(x, 0, Qt.AlignmentFlag.AlignTop); al.addLayout(top)
        grid = QGridLayout(); grid.setSpacing(6); self.act_btns = {}
        for i, (label, _tpl) in enumerate(ACTIONS):
            b = QPushButton(label); b.setObjectName("act"); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, l=label: self.run_action(l)); grid.addWidget(b, i // 3, i % 3); self.act_btns[label] = b
        al.addLayout(grid)
        self.bg_chk = Switch("Rodar em segundo plano"); al.addWidget(self.bg_chk)
        self.warn_box = QFrame(); self.warn_box.setObjectName("warnbar"); self.warn_box.hide()
        wl = QHBoxLayout(self.warn_box); wl.setContentsMargins(12, 8, 8, 8); wl.setSpacing(8)
        self.warn_txt = QLabel(); self.warn_txt.setObjectName("warntxt"); self.warn_txt.setWordWrap(True)
        self.warn_btn = QPushButton("Passar o bastão"); self.warn_btn.setObjectName("warnbtn"); self.warn_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.compact_btn = QPushButton("Compactar"); self.compact_btn.setObjectName("warnbtn"); self.compact_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.compact_btn.setToolTip("Resume a conversa por dentro e continua nela (comando /compact do Claude Code)"); self.warn_btn.setToolTip("Escreve uma nota e continua num chat novo, com o contexto limpo")
        wx = QPushButton(); wx.setIcon(icons.icon("close", render.MUTED, 14)); wx.setObjectName("attx"); wx.setCursor(Qt.CursorShape.PointingHandCursor)
        wl.addWidget(self.warn_txt, 1); wl.addWidget(self.compact_btn); wl.addWidget(self.warn_btn); wl.addWidget(wx)
        wx.clicked.connect(self._dismiss_warn); self.warn_btn.clicked.connect(self.handoff); self.compact_btn.clicked.connect(self.compact)
        self._warned = 0; self._handoff = False; self._compacting = False
        self._pinned = False; self._unread = False; self._activity = ""; self._drag = None; self._drag_moved = False
        self.chg_task = None
        self.chg_box = QFrame(); self.chg_box.setObjectName("attach"); self.chg_box.hide()
        cl = QVBoxLayout(self.chg_box); cl.setContentsMargins(12, 9, 10, 10); cl.setSpacing(4)
        self.chg_head = QLabel(); self.chg_head.setObjectName("attname")
        self.chg_note = QLabel(); self.chg_note.setObjectName("attsub"); self.chg_note.setWordWrap(True)
        self.chg_files = QVBoxLayout(); self.chg_files.setSpacing(0)
        self.chg_diff_b = QPushButton("Ver diff"); self.chg_copy_b = QPushButton("Copiar"); self.chg_commit_b = QPushButton("Commitar")
        self.chg_merge_b = QPushButton("Mesclar no projeto"); self.chg_drop_b = QPushButton("Descartar")
        self.chg_undo_b = QPushButton("Desfazer"); self.chg_rev_b = QPushButton("Revisar"); self.chg_pr_b = QPushButton("Abrir PR")
        self.chg_pr_b.setToolTip("Envia a branch do agente ao GitHub e abre um pull request, depois de você confirmar")
        self.chg_undo_b.setToolTip("Reverte só o que o agente mexeu e você não alterou depois, depois de confirmar"); self.chg_rev_b.setToolTip("Um revisor barato (Haiku) olha o diff e aponta riscos")
        for b_ in (self.chg_diff_b, self.chg_copy_b, self.chg_commit_b, self.chg_merge_b, self.chg_drop_b, self.chg_undo_b, self.chg_rev_b, self.chg_pr_b):
            b_.setObjectName("act"); b_.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chg_commit_b.setToolTip("Commita só os arquivos que o agente mudou, depois de você confirmar na caixa Sim/Não")
        rowb = QHBoxLayout(); rowb.setSpacing(6); rowb.addWidget(self.chg_diff_b); rowb.addWidget(self.chg_copy_b); rowb.addWidget(self.chg_commit_b); rowb.addWidget(self.chg_merge_b); rowb.addWidget(self.chg_drop_b); rowb.addWidget(self.chg_undo_b); rowb.addWidget(self.chg_rev_b); rowb.addWidget(self.chg_pr_b); rowb.addStretch()
        cl.addWidget(self.chg_head); cl.addLayout(self.chg_files); cl.addWidget(self.chg_note); cl.addLayout(rowb)
        self.chg_diff_b.clicked.connect(lambda: self._chg_diff("")); self.chg_copy_b.clicked.connect(self._chg_copy); self.chg_commit_b.clicked.connect(self._chg_commit)
        self.chg_merge_b.clicked.connect(lambda: self.chg_task and self.tasks.request_merge(self.chg_task)); self.chg_drop_b.clicked.connect(lambda: self.chg_task and self.tasks.request_discard(self.chg_task))
        self.chg_undo_b.clicked.connect(lambda: self.chg_task and self.tasks.request_undo(self.chg_task)); self.chg_rev_b.clicked.connect(lambda: self.chg_task and self.tasks.request_review(self.chg_task))
        self.chg_pr_b.clicked.connect(lambda: self.chg_task and (self.tasks.request_pr(self.chg_task) if not self.chg_task.pr_url else QDesktopServices.openUrl(QUrl(self.chg_task.pr_url))))
        wrap.addWidget(self.chg_box); wrap.addWidget(self.warn_box); wrap.addWidget(self.att_box); wrap.addLayout(chips); wrap.addWidget(box)
        lay.addWidget(self.composer_wrap)
        self._collapsed = False; self._big = False
        self._was_active = False       # so minimiza ao perder o foco depois de ter tido
        self._size_n = (440, 600); self._size_big = (720, 840); self._size_min = (330, 48)

        new_b.clicked.connect(self.new_chat); term_b.clicked.connect(self.expand_terminal); close_b.clicked.connect(self.hide)
        self.spark_b.clicked.connect(self.improve_prompt); runner.usage.connect(self._on_usage)
        self.pc_b.clicked.connect(self.toggle_computer)
        for b_ in (self.model_b, self.chrome_b, self.mode_b, self.pc_b, self.cap_b, self.spark_b, self.send_b):
            b_.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.model_b.clicked.connect(self._model_menu); self.mode_b.clicked.connect(self._mode_menu); self.chrome_b.clicked.connect(self._toggle_chrome)
        self._apply_to_runner()
        self.hist_b.clicked.connect(self.toggle_history)
        self.history.open_session.connect(self.open_session); self.history.new_chat_in.connect(self.new_chat_in)
        self.history.open_memory.connect(self.open_memory); self.history.open_terminal.connect(self.terminal_in)
        self.min_b.clicked.connect(self.toggle_minimize); self.max_b.clicked.connect(self.toggle_maximize)
        self.comp_box = box
        self.input.recipe_picked.connect(self.run_recipe); self.input.attach_mime.connect(self._pasted); self.input.focus_changed.connect(self._composer_focus); self.input.cycle_mode.connect(self._cycle_mode)
        self.input.setAccessibleName("Mensagem para o Claude"); self.send_b.setAccessibleName("Enviar"); self.spark_b.setAccessibleName("Melhorar o prompt")
        self.pin_b.toggled.connect(self._set_pin)
        for seq, fn in (("Esc", self._escape), ("Ctrl+K", self.toggle_history), ("Ctrl+N", self.new_chat), ("Ctrl+L", lambda: self.input.setFocus())):
            sc = QShortcut(QKeySequence(seq), self); sc.setContext(Qt.ShortcutContext.WindowShortcut); sc.activated.connect(fn)
        self.input.delegate.connect(self._delegate_input); self.input.submit.connect(self._send); self.send_b.clicked.connect(self._send_or_stop)
        self.input.textChanged.connect(self._on_text)
        from . import drafts
        self._draft_t = QTimer(self, singleShot=True, interval=700); self._draft_t.timeout.connect(lambda: drafts.save(self.runner.cwd, self.input.toPlainText()))
        self.input.textChanged.connect(self._draft_t.start)
        QTimer.singleShot(0, lambda: (not self.input.toPlainText()) and self.input.setPlainText(drafts.load(self.runner.cwd)))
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
            if self.settings.auto_handoff:
                self._auto_handoff_pending = True
        elif pct >= 70 and self._warned < 1:
            self._warned = 1; self._show_warn(pct, urgent=False)

    def _show_warn(self, pct: float, urgent: bool):
        self.warn_txt.setText(f"Contexto em {pct:.0f}%. " + ("Está quase cheio: o Claude fica mais lento, mais caro e perde detalhes. " if urgent
                              else "Conversas muito longas ficam mais caras e menos precisas. ") + "Compactar (continua nesta conversa, resumida) ou passar o bastão (chat novo)?")
        self.warn_box.show(); self.context_warning.emit(pct)

    def _dismiss_warn(self):
        self.warn_box.hide()

    def compact(self):
        """Compacta a conversa por dentro (/compact): mantem o fio, libera contexto."""
        if self.runner.busy:
            return
        self.warn_box.hide(); self._compacting = True
        self._send_text("/compact", shown="Compactando a conversa para liberar contexto…")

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
        self._scan_attachment(kind, ref)
        self.att_name.setText(label if len(label) <= 46 else label[:45] + "…"); self.att_sub.setText(sub)
        self._thumb(kind, ref)
        for lab, k in GH_ACTIONS.items():                 # botoes do GitHub so aparecem para issue/PR
            self.act_btns[lab].setVisible(kind == k)
        self.att_box.show(); self._enter_chat()
        if self._collapsed:
            self.toggle_minimize()
        self.input.setFocus()

    def _thumb(self, kind: str, ref: str):
        """Miniatura da imagem anexada (o caminho vem entre crases na referencia)."""
        self.att_thumb.hide()
        if kind != "imagem":
            return
        import re
        from PySide6.QtGui import QPixmap
        m = re.search(r"`([^`]+)`", ref)
        pm = QPixmap(m.group(1)) if m else QPixmap()
        if not pm.isNull():
            self.att_thumb.setPixmap(pm.scaled(52, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)); self.att_thumb.show()

    def _pasted(self, mime):
        """Ctrl+V com imagem ou arquivo copiado: vira anexo (o texto colado continua indo para a caixa)."""
        from .quick import from_mime
        att = from_mime(mime)
        if att:
            self.attach(*att)
        else:
            self.toast.show_msg("Não consegui ler o que foi colado", ms=2500)

    def clear_attachment(self):
        self.att = None; self.att_box.hide(); self.att_thumb.hide()

    def run_action(self, label: str):
        if self.runner.busy or not self.att:
            return
        tpl = dict(ACTIONS)[label]
        if tpl in ("__gh_resolve__", "__gh_review__"):
            self._gh_agent(tpl); return
        if not tpl:                                  # "Perguntar…": so foca a caixa; o anexo vai junto
            self.input.setFocus(); return
        prompt = tpl.format(ref=self.att["ref"])
        if self.bg_chk.isChecked():
            self.clear_attachment(); self.delegate(prompt); return
        self._send_text(prompt, shown=f"{label}: {self.att['label']}")

    def _gh_agent(self, which: str):
        """Issue colada -> agente que resolve numa copia isolada; PR colado -> agente que so revisa. Nada vai ao GitHub sem voce confirmar depois."""
        import re as _re
        from . import github
        m = _re.search(r"https://github\.com/\S+", self.att["ref"]); ref = github.parse_ref(m.group(0) if m else "")
        if not ref:
            return
        if which == "__gh_resolve__":
            if not github.remote_matches(self.runner.cwd, ref["repo"]):
                self.toast.show_msg(f"Esta pasta não é um clone de {ref['repo']}. Abra o chat na pasta certa (Projetos).", ms=5000); return
            t = self.tasks.add(github.resolve_prompt(ref), self.runner.cwd, title=f"Issue #{ref['number']} · {ref['repo']}", isolate=True)
            self.toast.show_msg("Agente resolvendo a issue numa cópia isolada. Quando terminar: revise e use «Abrir PR».", ms=4500)
        else:
            self.tasks.add(github.review_prompt(ref), self.runner.cwd, title=f"Revisar PR #{ref['number']} · {ref['repo']}")
            self.toast.show_msg("Agente revisando o PR (não comenta no GitHub).", ms=3500)
        self.clear_attachment(); self.history.set_mode("tasks"); self.history.reload(); self.stack.setCurrentIndex(1)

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
        cwd = r.cwd; self._applied_cwd = cwd
        pref = lambda k: profiles.get_pref(st, cwd, k)                   # o perfil do projeto manda; o que ele nao define herda do geral
        self.session_mode = getattr(self, "session_mode", "")            # 'Sem travas' nunca e salvo: vale so ate fechar o pet
        r.model, r.chrome, r.mode = pref("model"), pref("chrome"), (self.session_mode or pref("perm_mode"))
        r.mcp_off = list(pref("mcp_off") or [])
        r.prompt = "\n\n".join(x for x in (profiles.prompt_of(cwd), decisions.block(cwd) if st.use_decisions else "") if x)
        r.computer = self.computer
        self.pc_b.setText("PC ligado" if self.computer else "PC"); self.pc_b.setIcon(icons.icon("pointer", "#ff8a80" if self.computer else render.MUTED, 15))
        self.pc_b.setProperty("danger", "true" if self.computer else "false"); self.pc_b.style().unpolish(self.pc_b); self.pc_b.style().polish(self.pc_b)
        self.pc_b.setToolTip("O Claude está vendo a tela e pode mexer no mouse e no teclado, com a sua aprovação a cada ação. Clique para desligar." if self.computer
                             else "Deixar o Claude ver a tela e mexer no mouse e no teclado, com a sua aprovação a cada ação")
        names = dict(self.MODELS)
        short = lambda t: "Padrão" if t.startswith("Padrão") else t
        self.model_b.setText(short(names.get(r.model) or r.model) + " ▾"); self.model_b.setIcon(icons.icon("sparkle", render.MUTED, 15)); self.model_b.setIconSize(QSize(15, 15)); self.model_b.setToolTip("Modelo do Claude neste chat")
        eff = self.session_mode or r.mode or ""
        self.mode_b.setIcon(icons.icon("review", render.MUTED, 15)); self.mode_b.setIconSize(QSize(15, 15))
        self.mode_b.setText(short({v: l for v, l, _ in self.MODES}.get(eff, eff)) + (" ⚠" if eff == "bypassPermissions" else "") + " ▾")
        self.mode_b.setProperty("danger", "true" if eff == "bypassPermissions" else "false"); self.mode_b.style().unpolish(self.mode_b); self.mode_b.style().polish(self.mode_b)
        self.mode_b.setToolTip("Modo de aprovação: " + {v: d for v, _, d in self.MODES}.get(eff, "") + "  (Shift+Tab alterna)")
        self.chrome_b.setText("Chrome"); self.chrome_b.setIcon(icons.icon("globe", render.ACCENT if r.chrome else render.MUTED, 15)); self.chrome_b.setIconSize(QSize(15, 15))
        self.chrome_b.setProperty("on", "true" if r.chrome else "false"); self.chrome_b.style().unpolish(self.chrome_b); self.chrome_b.style().polish(self.chrome_b)
        self.chrome_b.setToolTip("Claude in Chrome ligado: ele pode abrir e pesquisar em abas do seu Chrome" if r.chrome else "Claude in Chrome desligado")

    def _changed_runtime(self):
        self.settings.save(); self._apply_to_runner(); self.runner.restart_next()

    def _pref(self, key: str, value):
        """Muda uma preferencia no perfil do projeto (se ele ja define essa chave) ou no geral."""
        profiles.set_pref(self.settings, self.runner.cwd, key, value); self._apply_to_runner(); self.runner.restart_next()

    def _model_menu(self):
        m = menu(self)
        for val, label in self.MODELS:
            m.addAction(mark(label, self.runner.model == val)).triggered.connect(lambda _=False, v=val: self._set_model(v))
        custom = self.runner.model not in dict(self.MODELS)
        m.addSeparator()
        m.addAction(mark("Outro modelo…" + (f" ({self.runner.model})" if custom else ""), custom)).triggered.connect(self._custom_model)
        m.addSeparator()
        m.addAction("Perfil deste projeto…").triggered.connect(lambda: self.edit_profile(self.runner.cwd))
        m.addAction("Decisões do projeto…").triggered.connect(lambda: self.edit_decisions(self.runner.cwd))
        m.exec(self.model_b.mapToGlobal(self.model_b.rect().topLeft() - self.model_b.rect().bottomLeft()))

    def edit_profile(self, cwd: str):
        from .profileui import ProfileDialog
        names = [m.name for m in self.history.mcp_panel.svc.items if m.configured] or list(self.settings.mcp_off)
        d = ProfileDialog(self, cwd, self.MODELS, self.MODES, names)
        if d.exec():
            self._apply_to_runner(); self.runner.restart_next(); self.toast.show_msg("Perfil salvo" if profiles.find_key(cwd) else "Perfil removido", ms=2000)

    def _set_model(self, v: str):
        self._pref("model", v)

    def _custom_model(self):
        txt, ok = QInputDialog.getText(self, "Modelo", "Nome completo do modelo:", text=self.runner.model)
        if ok:
            self._set_model(txt.strip())

    def _mode_menu(self):
        m = menu(self)
        eff = self.session_mode or self.runner.mode or ""
        for val, label, desc in self.MODES:
            m.addAction(mark(f"{label}  ·  {desc}", eff == val)).triggered.connect(lambda _=False, v=val: self._set_mode(v))
        m.exec(self.mode_b.mapToGlobal(self.mode_b.rect().topLeft() - self.mode_b.rect().bottomLeft()))

    def _set_mode(self, val: str, quiet: bool = False):
        if val == "bypassPermissions":
            if not self._confirm_bypass():
                return
            self.session_mode = val
        else:
            self.session_mode = ""; profiles.set_pref(self.settings, self.runner.cwd, "perm_mode", val)
        self._apply_to_runner(); self.runner.restart_next()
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
        eff = self.session_mode or self.runner.mode or ""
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
                   "• Para tudo: desligue o botão «PC» ou feche o pet.\n\n"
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
        self._pref("chrome", not self.runner.chrome)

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
        if getattr(self, "_applied_cwd", None) != self.runner.cwd:
            self._apply_to_runner()                              # mudou de projeto: aplica o perfil dele
            if profiles.find_key(self.runner.cwd):
                self.toast.show_msg("Perfil do projeto aplicado", ms=1800)
        proj = history.os.path.basename(self.runner.cwd.rstrip("/")) or self.runner.cwd
        if self.runner.busy:
            st = (self._activity or "Respondendo…") if not self._first or self._activity else "Pensando…"
        elif self._collapsed:
            draft = " · ✎ rascunho" if self.input.toPlainText().strip() else ""
            st = ("resposta pronta" if self._unread else "clique para abrir") + draft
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
            b_.setText(f"{c['status']}  {path}   +{c['add']} −{c['del']}" + ("   protegido: fora do commit" if c["sensitive"] else ""))
            b_.setStyleSheet(f"QPushButton#frow{{color:{color.get(c['status'], render.SOFT)};}}")
            b_.clicked.connect(lambda _=False, p_=c["path"]: self._chg_diff(p_)); self.chg_files.addWidget(b_)
        if len(t.changes) > 7:
            more = QLabel(f"… e mais {len(t.changes) - 7}"); more.setObjectName("attsub"); self.chg_files.addWidget(more)
        notes = (["Outro agente mexeu nesta pasta ao mesmo tempo; a lista pode incluir mudanças dele."] if t.overlap else []) + ["Atenção: " + f for f in risk_flags(t)] + ([t.review] if t.review else [])
        self.chg_note.setText("\n".join(notes)); self.chg_note.setVisible(bool(notes))
        self.chg_undo_b.setEnabled(not t.reverted); self.chg_undo_b.setText(f"Desfeito {t.reverted}" if t.reverted else "Desfazer")
        iso = bool(t.worktree) and os.path.isdir(t.worktree) and not t.merged
        done = bool(t.committed) or bool(t.merged)
        self.chg_commit_b.setText(f"Mesclado ✓ {t.merged}" if t.merged else f"Commitado ✓ {t.committed}" if done else "Commitar"); self.chg_commit_b.setEnabled(not done)
        self.chg_commit_b.setVisible(not iso); self.chg_merge_b.setVisible(iso); self.chg_drop_b.setVisible(iso)
        self.chg_pr_b.setVisible(bool(t.worktree) and (iso or bool(t.pr_url))); self.chg_pr_b.setText("Ver PR" if t.pr_url else "Abrir PR")
        if iso:
            self.chg_note.setText((self.chg_note.text() + "\n" if self.chg_note.text() else "") + f"Este agente trabalhou numa cópia isolada (branch {t.branch}), sem mexer no seu projeto. Mescle quando aprovar."); self.chg_note.setVisible(True)
        self.chg_box.show()

    def _chg_diff(self, path: str):
        t = self.chg_task
        if not t:
            return
        text = gitutil.diff_text(t.repo_cwd, t.before, t.after, path)
        back = f'<p style="font-family:Inter;font-size:12px"><a style="color:{render.ACCENT}" href="pet:back">← voltar ao resultado</a><span style="color:{render.MUTED}">&nbsp;&nbsp;Diff · {path or "todos os arquivos"}</span></p>'
        self.doc = back + render.diff_html(text); self.stack.setCurrentIndex(0); self._stick = False; self._render(); self.view.verticalScrollBar().setValue(0)

    def _chg_copy(self):
        t = self.chg_task
        if t:
            QApplication.clipboard().setText(gitutil.diff_text(t.repo_cwd, t.before, t.after)); self.toast.show_msg("Diff copiado", ms=1800)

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
        self.messages = history.load_messages(session.path); self._undo = {}
        self.status = ""; self._enter_chat(); self._label(); self._render(); self.input.setFocus()

    def terminal_in(self, project):
        self.runner.stop()
        self.runner.cwd = project.cwd; self.runner.session_id = None; self._label(); self.expand_terminal.emit()

    def new_chat_in(self, project):
        self._hide_changes(); self.runner.stop()
        self.runner.cwd = project.cwd; self.runner.session_id = None
        self.messages.clear(); self._undo = {}; self.status = ""; self._enter_chat(); self._label(); self._render(); self.input.setFocus()

    def open_memory(self, title: str, path: str):
        body = history.read_memory(path)
        self.doc = (f'<p style="font-family:Inter;font-size:12px"><a style="color:{render.ACCENT}" href="pet:back">← voltar ao chat</a>'
                    f'<span style="color:{render.MUTED}">&nbsp;&nbsp;Memória · {title}</span></p>'
                    f'<div style="font-family:{render.SERIF};font-size:14px;color:{render.SOFT}">{render.md_to_html(body)}</div>')
        self.stack.setCurrentIndex(0); self._stick = False; self._render(); self.view.verticalScrollBar().setValue(0)

    def _anchor(self, url: QUrl):
        u = url.toString()
        if u.startswith("pet:copy:"):
            self._copy_message(int(u.split(":")[-1]))
        elif u.startswith("pet:copyu:"):
            self._copy_message(int(u.split(":")[-1]))
        elif u.startswith("pet:undo:"):
            self._undo_turn(int(u.split(":")[-1]))
        elif u == "pet:resume":
            self._resume_open()
        elif u.startswith("pet:edit:"):
            self._edit_message(int(u.split(":")[-1]))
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

    def _edit_message(self, i: int):
        """Poe o texto da sua mensagem de volta na caixa para voce ajustar e reenviar (a conversa nao e apagada)."""
        if 0 <= i < len(self.messages) and self.messages[i]["role"] == "user":
            self.input.setPlainText(self.messages[i]["text"]); self.input.setFocus()
            cur = self.input.textCursor(); cur.movePosition(cur.MoveOperation.End); self.input.setTextCursor(cur)
            self.toast.show_msg("Ajuste e envie de novo", ms=1800)

    def _copy_message(self, i: int):
        if 0 <= i < len(self.messages) and self.messages[i]["role"] == "user":
            QApplication.clipboard().setText(self.messages[i]["text"]); self.toast.show_msg("Mensagem copiada", ms=1800); return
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
        if self._detached:
            return                                      # janela comum: o tamanho e da pessoa (e do sistema)
        bottom = self.y() + self.height()
        scr = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        g = scr.availableGeometry()
        w, h = min(w, g.width() - 20), min(h, g.height() - 20)
        self.setFixedSize(w, h)
        x = min(max(g.left(), self.x()), g.right() - w)
        self.move(x, min(max(g.top(), bottom - h), g.bottom() - h))

    def bind_usage(self, svc):
        """Liga o servico de uso do plano: selo no cabecalho e cartao no Painel, com os mesmos numeros do /usage do Claude."""
        self.usage = svc; svc.changed.connect(self._show_usage); self.history.dash_panel.bind_usage(svc); self._show_usage()

    def _show_usage(self):
        from . import usage as U
        s = self.usage.data.session
        if s is None:
            self.usage_b.hide(); return
        self.usage_b.setText(f"{s.pct}%"); self.usage_b.setToolTip(self.usage.data.session.line + "\n(o mesmo do /usage do Claude Code; clique para ver o painel)")
        c = U.level(s.pct); self.usage_b.setStyleSheet(f"QPushButton#usagepill{{background:transparent;color:{c};border:1.5px solid {c};border-radius:11px;padding:2px 9px;font-family:Inter;font-size:11px;font-weight:700;}}")
        self.usage_b.setVisible(not self._collapsed)

    def paintEvent(self, e):
        """Desenha o fundo arredondado do QSS (janela translucida: sem isto os cantos ficam transparentes e o resto vazio)."""
        opt = QStyleOption(); opt.initFrom(self); p = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    def toggle_minimize(self):
        self._collapsed = not self._collapsed
        c = self._collapsed
        for w in (self.stack, self.composer_wrap, self.new_b, self.term_b, self.max_b):
            w.setVisible(not c)
        self.hist_b.setVisible(not c)
        self.min_b.setIcon(icons.icon("maximize" if c else "minimize", render.SOFT, 17)); self.min_b.setToolTip("Restaurar" if c else "Minimizar  (Esc)")
        self.head_lay.setContentsMargins(*((16, 4, 8, 4) if c else (12, 10, 10, 4))); self.ctx_bar.setVisible(not c)
        self.setProperty("collapsed", "true" if c else "false"); self.style().unpolish(self); self.style().polish(self)       # barra minimizada vira uma pilula
        self.pin_b.setVisible(not c); self.usage_b.setVisible(not c and getattr(self, "usage", None) is not None and self.usage.data.session is not None)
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
        self.max_b.setIcon(icons.icon("minimize" if self._big else "maximize", render.SOFT, 17)); self.max_b.setToolTip("Restaurar tamanho" if self._big else "Maximizar")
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
        if self._save_decision(text):
            return
        if text.startswith("!") and len(text) > 1 and "\n" not in text:
            self.input.clear(); self.run_shell(text[1:].strip()); return
        if text.lower().startswith("/cerebro"):
            self.input.clear(); self._brain_command(text[8:].strip()); return
        from . import secrets_scan
        leaks = secrets_scan.scan(text)
        if leaks:
            from PySide6.QtWidgets import QMessageBox
            kinds = ", ".join(sorted({k for k, _v, _n in leaks}))
            r = QMessageBox.warning(self, "Parece haver um segredo", f"Sua mensagem parece conter: {kinds}.\n\nEla seria enviada ao Claude (e fica no histórico). Enviar mesmo assim?",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if r != QMessageBox.StandardButton.Yes:
                return
        self.input.clear(); self._maybe_offer_save(text)
        self._send_text(self._compose_with_attachment(text), shown=text + (f"  📎 {self.att['label']}" if self.att else ""))

    def run_shell(self, cmd: str):
        """'!comando': roda na pasta do projeto (voce digitou, voce ve a saida) e deixa a saida anexada para perguntar ao Claude."""
        from PySide6.QtCore import QProcess
        from . import shellrun
        if not cmd or getattr(self, "_shell", None) is not None:
            return
        if self.doc is not None or self.stack.currentIndex() != 0:
            self._enter_chat()
        self._hide_changes(); self.clear_attachment()
        self.messages.append({"role": "user", "text": "! " + cmd}); part = [("text", f"```\n$ {cmd}\nrodando…\n```")]; self.messages.append({"role": "assistant", "parts": part})
        self.status = "Rodando o comando…"; self._stick = True; self._render()
        prog, args = shellrun.shell_args(cmd)
        p = self._shell = QProcess(self); p.setWorkingDirectory(self.runner.cwd); p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        timer = QTimer(self, singleShot=True); timed = []
        def fin(code, _s):
            timer.stop()
            out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace")
            part[0] = ("text", shellrun.block(cmd, out, code, bool(timed))); self._shell = None; self.status = ""; p.deleteLater(); self._render()
            first = next((l for l in out.splitlines() if l.strip()), "")
            self.attach("texto", f"a saída do comando `{cmd}` (código {code}):\n\n```\n{shellrun.clip(out)}\n```", f"Saída de: {cmd[:30]}", f"{len(out.splitlines())} linhas · código {code}")
            self.input.setPlainText("Explique este erro e proponha a correção." if code else "Resuma esta saída."); self.input.selectAll(); self.input.setFocus()
        timer.timeout.connect(lambda: (timed.append(1), p.kill())); timer.start(shellrun.TIMEOUT_MS)
        p.finished.connect(fin); p.start(prog, args)

    def _save_decision(self, text: str) -> bool:
        """'# usamos Postgres' ou '/decidir usamos Postgres': guarda como decisao do projeto em vez de enviar."""
        t = text.strip(); low = t.lower()
        if low.startswith("/decidir "):
            body = t[9:]
        elif t.startswith("# "):
            body = t[2:]
        else:
            return False
        if "\n" in body.strip():
            return False                                              # texto de varias linhas com '# ' e markdown, nao decisao
        if decisions.add(self.runner.cwd, body):
            self.input.clear(); self._apply_to_runner(); self.runner.restart_next()
            self.toast.show_msg("Decisão salva neste projeto: vale em toda conversa daqui", "Ver", lambda: self.edit_decisions(self.runner.cwd), ms=5000)
        else:
            self.toast.show_msg("Escreva a decisão depois do «# »", ms=2500)
        return True

    def run_recipe(self, name: str):
        from PySide6.QtWidgets import QInputDialog
        from . import recipes
        r = recipes.get(name)
        if not r:
            return
        text = ""
        if recipes.needs_text(r):
            text, ok = QInputDialog.getText(self, name, "Sobre o quê? (entra onde a receita usa {texto})")
            if not ok:
                return
        tasks = recipes.run(r, self.runner.cwd, self.tasks, text, model=self.runner.model)
        self.toast.show_msg(f"Receita «{name}»: {len(tasks)} passos na fila, um depois do outro", ms=3500)
        self.history.set_mode("tasks"); self.history.reload(); self.stack.setCurrentIndex(1)

    def edit_decisions(self, cwd: str):
        from .decisionsui import DecisionsDialog
        DecisionsDialog(self, cwd).exec(); self._apply_to_runner(); self.runner.restart_next()

    def _maybe_offer_save(self, text: str):
        """Pediu quase a mesma coisa pela terceira vez? Oferece guardar como prompt (aparece ao digitar /)."""
        from . import repeat, slash
        if repeat.record(text) == repeat.OFFER_AT:
            name = repeat.suggest_name(text)
            self.toast.show_msg("Você já pediu algo assim 3 vezes", "Salvar como prompt", lambda: (slash.save_prompt(name, text), self.toast.show_msg(f"Salvo como «{name}»: digite / para usar", ms=3200)), ms=9000)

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
        self._ckpt_before = gitutil.snapshot(self.runner.cwd) if self.settings.checkpoints else ""      # ponto de restauracao do chat
        self.runner.ask(prompt)
        self._render()

    def new_chat(self):
        self._hide_changes(); self.runner.reset(); self.messages.clear(); self._undo = {}; self.status = ""; self.ctx_bar.set_pct(0); self._warned = 0; self.warn_box.hide(); self._enter_chat(); self._label(); self._render()

    # ---- eventos do claude
    def _cur(self):
        return self.messages[-1]["parts"] if self.messages and self.messages[-1]["role"] == "assistant" else None

    def _on_started(self):
        self.status = "Pensando…"
        self.send_b.setIcon(icons.icon("stop", "#ffffff", 14, 2.4)); self.send_b.setEnabled(True); self._activity = ""; self.ctx_bar.set_busy(True); self._label()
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

    def _take_checkpoint(self):
        before = getattr(self, "_ckpt_before", ""); self._ckpt_before = ""
        if not before or not self.messages:
            return
        after = gitutil.snapshot(self.runner.cwd); ch = [c for c in gitutil.changes(self.runner.cwd, before, after)]
        if ch:
            self._undo[len(self.messages) - 1] = {"before": before, "after": after, "changes": ch}

    def _undo_turn(self, i: int):
        from PySide6.QtWidgets import QMessageBox
        d = self._undo.get(i)
        if not d or self.runner.busy:
            return
        todo, skipped = gitutil.undo_plan(self.runner.cwd, d["before"], d["after"], d["changes"])
        names = "\n".join(("  • " + p) for p, _b in todo[:12]) + ("\n  …" if len(todo) > 12 else "")
        msg = f"Desfazer a última resposta restaura {len(todo)} arquivo(s):\n{names}\n" + (f"\n{len(skipped)} ficam como estão (você mexeu depois, ou são sensíveis)." if skipped else "")
        if not todo:
            self.toast.show_msg("Nada para desfazer: você já alterou esses arquivos depois", ms=3500); return
        if QMessageBox.question(self, "Desfazer", msg, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        ok, n, err = gitutil.undo_apply(self.runner.cwd, todo)
        self.toast.show_msg(f"Desfeito: {n} arquivo(s) restaurado(s)" if ok else f"Não consegui desfazer: {err}", ms=3500)
        if ok:
            self._undo.pop(i, None); self._render()

    def open_workflow(self):
        """Janela com o workflow desta conversa (passos, ferramentas, arquivos) e botoes para copiar como Mermaid ou salvar como pagina HTML."""
        from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QPushButton, QTextBrowser, QVBoxLayout
        from . import workflow
        turns = workflow.build(self.messages)
        d = QDialog(self); d.setWindowTitle("Workflow da conversa"); d.resize(520, 560)
        view = QTextBrowser(); view.setHtml(workflow.to_qt_html(turns, render.BG, render.PANEL, render.TEXT, render.MUTED, render.ACCENT))
        cp = QPushButton("Copiar como Mermaid"); sv = QPushButton("Salvar como página HTML"); cl = QPushButton("Fechar")
        cp.clicked.connect(lambda: (QApplication.clipboard().setText(workflow.to_mermaid(turns)), self.toast.show_msg("Mermaid copiado", ms=2000)))
        def save():
            path, _ = QFileDialog.getSaveFileName(d, "Salvar workflow", "workflow-da-conversa.html", "HTML (*.html)")
            if path:
                history.pathlib.Path(path).write_text(workflow.to_html_page(turns), encoding="utf-8"); self.toast.show_msg("Workflow salvo", ms=2000)
        sv.clicked.connect(save); cl.clicked.connect(d.accept)
        row = QHBoxLayout(); row.addWidget(cp); row.addWidget(sv); row.addStretch(); row.addWidget(cl)
        lay = QVBoxLayout(d); lay.addWidget(view); lay.addLayout(row); d.exec()

    def _resume_card(self):
        from . import resume
        try:
            self._resume = resume.last_context(self.runner.cwd) if not self.messages else None
        except Exception:
            self._resume = None

    def _resume_open(self):
        for p in history.projects():
            if p.cwd == self.runner.cwd and p.sessions:
                self.open_session(p, max(p.sessions, key=lambda s: s.mtime)); return

    def _on_finished(self, ok: bool):
        if ok:
            self._take_checkpoint()
        elif getattr(self, "_ckpt_before", ""):
            self._take_checkpoint()
        if ok and getattr(self, "_auto_handoff_pending", False):
            self._auto_handoff_pending = False
            self.toast.show_msg("Contexto quase cheio: passando o bastão sozinho…", ms=3000); QTimer.singleShot(400, self.handoff)
        self.status = "" if ok else "Interrompido"; self._activity = ""; self.ctx_bar.set_busy(False)
        if ok and (self._collapsed or not self.isVisible()):
            self._unread = True
        self.send_b.setIcon(icons.icon("send", "#ffffff", 17, 2.2)); self._on_text()
        self._label()
        self._render()
        self.typing_changed.emit("idle" if ok else "error")
        if self._compacting:
            self._compacting = False; self._warned = 0
            self.toast.show_msg("Conversa compactada: contexto liberado" if ok else "Não consegui compactar", ms=2600)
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

    # ---- 1.1: janela comum, soltar pasta, rascunho
    def set_detached(self, on: bool):
        """Janela comum: aparece na barra de tarefas, tem moldura do sistema e dá para redimensionar livremente."""
        if on == self._detached:
            return
        self._detached = on; vis = self.isVisible(); geo = self.geometry()
        if on:
            self.setWindowFlags(Qt.WindowType.Window); self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            self.setMinimumSize(380, 460); self.setMaximumSize(16777215, 16777215); self.resize(geo.size())
        else:
            self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True); self.setMinimumSize(0, 0); self.setFixedSize(440, 600)
        if vis:
            self.show(); self.move(geo.topLeft())

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        import os
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if len(paths) == 1 and os.path.isdir(paths[0]):
            from types import SimpleNamespace
            self.new_chat_in(SimpleNamespace(cwd=paths[0])); self.toast.show_msg("Projeto: " + (os.path.basename(paths[0]) or paths[0]), ms=2600)
        elif paths:
            p = paths[0]; self.attach("arquivo", f"o arquivo `{p}` (leia com a ferramenta Read)", os.path.basename(p), "arquivo")
        e.acceptProposedAction()

    def _scan_attachment(self, kind: str, ref: str):
        """Anexo com ordens escondidas para o Claude (injecao de prompt): avisa antes de enviar."""
        if not self.settings.scan_injection:
            return
        from . import injection
        found = injection.scan_text(ref if kind in ("texto", "imagem") else "")
        if kind in ("arquivo", "pasta"):
            import re as _re
            m = _re.search(r"`([^`]+)`", ref)
            found = injection.scan_file(m.group(1)) if m else []
        if found:
            self.toast.show_msg("Cuidado: este anexo tem texto que parece dar ordens ao Claude (" + injection.summary(found) + "). Revise antes de enviar.", ms=9000)

    def _brain_command(self, q: str):
        """`/cerebro termo`: acha as notas do cerebro local que casam e anexa so os trechos (poucos tokens)."""
        from .brainui import open_brain
        if not q:
            self.toast.show_msg("Use: /cerebro e o que procura", ms=2500); return
        hits = open_brain(self.settings).search(q, limit=3)
        if not hits:
            self.toast.show_msg("Nada encontrado no cérebro", ms=2500); self.input.setPlainText("/cerebro " + q); return
        ctx = "\n\n".join(f"### {h['title']} ({h['path']})\n{h['snippet']}" for h in hits)
        self.attach("texto", f"o texto abaixo (trechos do meu cérebro local sobre «{q}»):\n\n{ctx}", f"Cérebro: {q[:28]}", f"{len(hits)} notas")
        self.input.setPlainText(f"Com base nesses trechos, responda: {q}"); self.input.setFocus(); self.input.selectAll()

    def tour_rects(self) -> dict:
        """Retangulos (em coordenadas da tela) que o tour destaca."""
        def g(w):
            return QRect(w.mapToGlobal(QPoint(0, 0)), w.size())
        chips = g(self.model_b).united(g(self.cap_b))
        return {"chat": self.frameGeometry(), "chips": chips, "input": g(self.input.parentWidget() or self.input), "menu": g(self.hist_b)}

    def _register_bubbles(self) -> dict:
        """Desenha cada mensagem do usuario num balao de cantos bem arredondados (o Qt nao arredonda tabela de HTML) e o entrega ao documento."""
        from PySide6.QtCore import QRect, QRectF
        from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap
        doc = self.view.document(); dpr = max(1.0, self.devicePixelRatioF())
        maxw = max(160, min(int(self.view.viewport().width() * 0.84), 520) - 8)
        f = QFont("Inter"); f.setPixelSize(14); fm = QFontMetrics(f)
        padx, pady, out = 16, 11, {}
        flags = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        for i, m in enumerate(self.messages):
            if m["role"] != "user":
                continue
            text = m["text"]
            r = fm.boundingRect(QRect(0, 0, maxw - 2 * padx, 100000), flags, text)
            w, h = min(maxw, r.width() + 2 * padx + 2), r.height() + 2 * pady
            pm = QPixmap(int(w * dpr), int(h * dpr)); pm.setDevicePixelRatio(dpr); pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, w, h), min(20, h / 2), min(20, h / 2))
            p.fillPath(path, QColor(render.PANEL)); p.setPen(QColor(render.TEXT)); p.setFont(f)
            p.drawText(QRect(padx, pady, w - 2 * padx, h - 2 * pady), flags, text); p.end()
            name = f"ubub{i}"
            doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), pm)
            out[i] = (name, w, h)
        return out

    def _render(self):
        self._register_logo()
        sb = self.view.verticalScrollBar(); pos = sb.value()
        if self.doc is not None:
            self.view.setHtml(f'<body style="background-color:{render.BG}">{self.doc}</body>'); return
        self._resume_card() if not self.messages else None
        self.view.setHtml(render.conversation_html(self.messages, self.status, self.runner.busy, self._register_bubbles(), {i: len(d["changes"]) for i, d in self._undo.items()}) if self.messages else render.welcome_html(getattr(self, "_resume", None)))
        sb.setValue(sb.maximum() if self._stick else pos)
        self._place_suggestions(); QTimer.singleShot(0, self._place_suggestions)

    def eventFilter(self, obj, ev):
        if obj is self.view.viewport() and ev.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self._place_suggestions)
            if self.messages and self.doc is None:
                QTimer.singleShot(60, self._render)               # os baloes quebram o texto conforme a largura
        return super().eventFilter(obj, ev)

    def _place_suggestions(self):
        show = not self.messages and self.doc is None and self.stack.currentIndex() == 0 and not self._collapsed
        self.sug_box.setVisible(show)
        if show:
            w = min(self.view.viewport().width() - 40, 360)
            y = 150
            if getattr(self, "_resume", None):                         # o cartao "onde parou" ocupa o espaco: abaixo dele
                y = int(self.view.document().size().height()) + 12 - self.view.verticalScrollBar().value()
            self.sug_box.setGeometry((self.view.viewport().width() - w) // 2, max(150, y), w, self.sug_box.sizeHint().height())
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

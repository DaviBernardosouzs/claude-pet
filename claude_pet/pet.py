"""Janela do mascote: anda pela base da tela, segue o cursor, abre o mini chat ao clicar."""
import datetime, os, random, shutil, subprocess, time
from PySide6.QtCore import QElapsedTimer, QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QCursor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from . import render, sprites
from .bridge import Bridge
from .askbox import AskBox
from .computer.cursor import ClaudeCursor
from .notifyui import ClipPopup, ResultPopup
from .usage import UsageService
from .bubble import Bubble
from .chat import ChatWindow, ClaudeRunner
from .quick import from_mime
from .term import open_in_terminal
from .settings import Settings
from .ui import mark, menu

SPEED = 90.0           # px/s andando
FOLLOW_SPEED = 150.0
FEET_PAD = 0           # o sprite encosta na borda de baixo do canvas
IDLES = ["idle", "idle-breathe", "idle-look-around"]
GAGS = ["reading", "thinking", "inspecting", "waiting-for-you"]
# evento do hook do Claude Code -> (animacao, balao padrao, ms ate voltar ao normal)
TOOL_ANIM = {"Read": "reading", "Grep": "inspecting", "Glob": "inspecting", "WebSearch": "inspecting", "WebFetch": "inspecting",
             "Task": "inspecting", "Agent": "inspecting",
             "Edit": "typing", "MultiEdit": "typing", "Write": "typing", "NotebookEdit": "typing", "Bash": "typing"}
CHAT_ANIM = {"thinking": "thinking", "typing": "typing", "idle": "done", "error": "error"}

def from_mime_ok(mime) -> bool:
    return mime.hasUrls() or mime.hasText() or mime.hasImage()

class Pet(QWidget):
    update_found = Signal(dict)
    injection_found = Signal(str, list)
    update_result = Signal(str, bool, str)
    def __init__(self, cwd: str):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.ToolTip | Qt.WindowType.WindowDoesNotAcceptFocus
)
        # Janela translucida (para a sombra suave no chao). O KWin Better Blur nao desfoca a
        # classe `claude-pet` (veja o README); a mascara XShape limita o clique ao corpo e a sombra.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)                  # solte arquivo, pasta, print, texto ou link no bichinho
        self._mask_key = None
        from .mood import Mood
        self.mood = Mood()
        self.settings = Settings.load()
        sprites.configure(self.settings.accessory, self.settings.theme, self.settings.shadow)
        self.scale = float(self.settings.scale)       # pixels de tela por celula do sprite
        base = sprites.get("idle")
        self.resize(int(base.w * self.scale), int(base.h * self.scale))
        self.cwd = cwd
        self.runner = ClaudeRunner(cwd)
        self.chat = ChatWindow(self.runner, self.settings)
        self.chat.settings_changed.connect(self.apply_settings)
        self.chat.expand_terminal.connect(self.open_terminal)
        self.chat.typing_changed.connect(self._on_chat_state)
        self.bubble = Bubble()
        self.bridge = Bridge()
        self.bridge.event.connect(self.on_claude_event)
        self.asks: list = []                       # perguntas na fila: (mensagem, handle)
        self.askbox = AskBox(); self.askbox.answered.connect(self._ask_answered)
        self.usage = UsageService(); self.usage.crossed.connect(self._usage_crossed); self.chat.bind_usage(self.usage)
        self._gone_t = QTimer(self, interval=30000); self._gone_t.timeout.connect(self._claude_gone_tick); self._gone_t.start()
        self.clip_popup = ClipPopup(); self.clip_popup.ask.connect(self._clip_ask); self._clip_last = ""
        QApplication.clipboard().dataChanged.connect(self._clip_changed)
        self.popup = ResultPopup(); self.popup.view.connect(self._popup_view); self.popup.approve.connect(self._popup_approve); self.popup.dismissed.connect(lambda t: t and self.tasks.dismiss(t))
        self.cursor = ClaudeCursor(); self.computer_on = False; self.computer_grant_until = 0.0
        self.chat.computer_changed.connect(self._computer_changed); self.chat.capture_requested.connect(self.capture_region)
        self.bridge.ask.connect(self._ask_in); self.bridge.ask_cancelled.connect(self._ask_gone)
        self.runner.permission.connect(self._ask_in_chat); self.runner.permission_gone.connect(self._ask_gone)
        self.tasks = self.chat.tasks; self._task_mode = False
        self.chat.context_warning.connect(self._context_warning)
        self.chat.history.tasks_panel.sched.fire.connect(self._schedule_fired)
        self.tasks.permission.connect(self._ask_in_chat); self.tasks.permission_gone.connect(self._ask_gone)
        self.tasks.changed.connect(self._tasks_changed); self.tasks.done.connect(self._task_done)
        bg = self.chat.history.tasks_panel.bg; bg.needs_you.connect(self._bg_needs_you); bg.watch(); bg.poll()
        self.anim = sprites.get("greeting")
        self.anim_clock = QElapsedTimer(); self.anim_clock.start()
        self.mode = "greeting"        # greeting | idle | walk | follow | chat | sleep | drag
        self.mode_until = 4000
        self.follow = self.settings.follow
        self.fall_y = 0.0
        self.task_start = 0.0
        self.hover_timer = QTimer(self, singleShot=True, interval=700); self.hover_timer.timeout.connect(self._pet_me)
        self.dir = 1
        self.flip = False
        self.x = 100.0
        self.last_activity = QElapsedTimer(); self.last_activity.start()
        self._press: QPoint | None = None
        self._dragging = False
        self.clock = QElapsedTimer(); self.clock.start()
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.start(33)
        self._place_ground()
        self._make_tray()
        from .extras import QuickAsk
        from .spend import Tracker
        self.spend = Tracker(); self.update_info = None
        self.quick = QuickAsk(); self.quick.answered.connect(lambda t: self.bubble.say(t[:280], 9000))
        self.injection_found.connect(self._injection_found); self.update_found.connect(self._update_found); self.update_result.connect(self._update_done)
        self._slow = QTimer(self, interval=60000); self._slow.timeout.connect(self._minute); self._slow.start()
        QTimer.singleShot(5000, self._greet_day); QTimer.singleShot(20000, self._check_update)

    # ---- bandeja do sistema: e por ela que o bichinho escondido volta
    def _make_tray(self):
        a = sprites.get("idle")
        pm = QPixmap(int(a.w), int(a.h)); pm.fill(Qt.GlobalColor.transparent)
        pp = QPainter(pm); a.paint(pp, 0, 1.0); pp.end()
        self.tray = QSystemTrayIcon(QIcon(pm.copy(0, 18, int(a.w), int(a.h) - 18)), self)
        self.tray.setToolTip("Claude Pet")
        m = menu()
        m.addAction("Mostrar / esconder bichinho").triggered.connect(self.toggle_visible)
        m.addAction("Nova tarefa em segundo plano…").triggered.connect(self.new_task)
        m.addAction("Perguntar sobre o que copiei").triggered.connect(self.ask_clipboard)
        m.addAction("Abrir chat").triggered.connect(self.toggle_chat)
        m.addAction("Capturar uma região da tela…").triggered.connect(self.capture_region)
        m.addAction("Conta e configuração…").triggered.connect(self.open_setup)
        m.addSeparator()
        m.addAction("Sair").triggered.connect(QApplication.quit)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.toggle_visible() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def toggle_visible(self):
        if self.isVisible():
            self.chat.hide(); self.bubble.hide(); self.hide()
        else:
            self.show()

    # ---- geometria
    def screen_geo(self):
        scr = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        return scr.availableGeometry()

    def _ground_y(self):
        g = self.screen_geo()
        return int(g.bottom() - self.height() + FEET_PAD * self.scale) + 1

    def _place_ground(self):
        g = self.screen_geo()
        self.x = min(max(g.left(), self.x), g.right() - self.width())
        self.move(int(self.x), self._ground_y())

    # ---- estados
    def set_mode(self, mode: str, anim: str, duration_ms: int | None = None):
        if anim == "idle":
            anim = self.mood.idle_anim()               # o humor do dia: animado, desanimado ou cansado
        if mode == self.mode and self.anim.name == anim:
            return
        self.mode = mode
        self.anim = sprites.get(anim)
        self.anim_clock.restart()
        self.mode_until = duration_ms if duration_ms is not None else 0

    def on_claude_event(self, e: dict):
        """Reage ao que um Claude Code (qualquer terminal) esta fazendo."""
        if self.mode in ("drag", "fall") or self.runner.busy or not self.settings.react:
            return
        self.last_activity.restart()
        ev, text = e.get("event", ""), e.get("text", "")
        if self.askbox.isVisible() and ev in ("Notification", "PreToolUse", "UserPromptSubmit"):
            return                                     # nao atropela a pergunta na tela
        if ev == "PreToolUse" and e.get("path") and self.settings.scan_injection:
            self._scan_read(e["path"])
        if ev == "SessionStart":
            self.set_mode("claude", "greeting", 3500); self.bubble.say("Claude Code aberto" + (f" em {e['cwd']}" if e.get("cwd") else ""), 3500)
        elif ev == "UserPromptSubmit":
            self.task_start = time.time()
            self.set_mode("claude", "thinking", 20000); self.bubble.say("Pensando…")
        elif ev == "PreToolUse":
            self.set_mode("claude", TOOL_ANIM.get(e.get("tool", ""), "thinking"), 20000); self.bubble.say(text or "Trabalhando…")
        elif ev == "PostToolUseFailure":
            self.mood.event("fail")
            msg = "✕ Testes falharam" if e.get("test") else "✕ " + (e.get("err") or text or "Deu erro")
            self.set_mode("claude", "error", 5000); self.bubble.say(msg, 7000)
        elif ev == "PostToolUse":                     # so chega para testes/lint/build que passaram
            self.mood.event("ok")
            self.set_mode("claude", "done", 3200); self.bubble.say("✓ " + ("Testes passaram" if "test" in text.lower() or "pytest" in text.lower() or "vitest" in text.lower() else "Passou"), 4500)
        elif ev == "PreCompact":
            self.set_mode("claude", "thinking", 9000); self.bubble.say("Compactando o contexto…", 7000)
        elif ev == "Notification":
            kind = e.get("kind", "")
            low = text.lower()
            if "limit" in low or "usage" in low or "quota" in low:
                msg, anim = "⚠ " + (text or "Perto do limite de uso"), "alert"
            elif kind == "permission_prompt" or "permission" in low:
                msg, anim = "Preciso da sua permissão", "alert"
            elif kind == "idle_prompt":
                msg, anim = "Esperando você", "waiting-for-you"
            else:
                msg, anim = text or "Preciso de você", "alert"
            self.set_mode("claude", anim, 120000); self.bubble.say(msg, 40000)
            self._notify("Claude precisa de você", msg if anim == "alert" else (e.get("cwd") or "Esperando sua resposta"))
        elif ev == "StopFailure":
            self.set_mode("claude", "error", 8000); self.bubble.say("⚠ " + (text or "Falha da API"), 12000)
            self._notify("Claude parou com erro", text or "Falha da API")
        elif ev == "Stop":
            dur = time.time() - self.task_start if self.task_start else 0
            self.task_start = 0.0
            label = "Pronto!" if dur < 10 else f"Pronto! ({int(dur // 60)}min{int(dur % 60):02d}s)" if dur >= 60 else f"Pronto! ({int(dur)}s)"
            self.set_mode("claude", "done", 4200); self.bubble.say(label, 4200)
            if dur >= 30:
                self._notify("Claude terminou", (e.get("cwd") or "tarefa") + f" · {int(dur // 60)}min{int(dur % 60):02d}s")
        elif ev == "SessionEnd":
            self.set_mode("claude", "idle", 1500); self.bubble.say("Até mais", 1500)

    # ---- caixa Sim/Nao quando o Claude pede permissao (hook PermissionRequest)
    # ---- controle do PC (mouse, teclado, tela)
    def _computer_changed(self, on: bool):
        self.computer_on = on; self.computer_grant_until = 0.0
        if not on:
            self.cursor.hide_now(); self.bubble.say("Controle do PC desligado", 2200)

    def stop_computer(self):
        """Parada de emergencia: desliga o controle e nega o que estiver na fila."""
        for msg, h in list(self.asks):
            if msg.get("kind") == "computer":
                h.answer("deny")
        self.asks = [a for a in self.asks if a[0].get("kind") != "computer"]
        if self.askbox.isVisible() and getattr(self, "_cur_kind", "") == "computer":
            self.askbox._done("deny")
        self.chat.set_computer(False)

    def _computer_ask(self, msg: dict, handle):
        if not self.computer_on:                               # chave geral desligada: nega na hora
            handle.answer("deny"); return
        if msg.get("x") is not None:
            self.cursor.glide_to(float(msg["x"]), float(msg["y"]))
        danger = bool(msg.get("danger"))
        self.set_mode("claude", "computing", 6000)                 # o bichinho mexe no notebook enquanto o Claude age
        if time.time() < self.computer_grant_until and not danger:      # janela liberada pelo usuario
            handle.answer("allow"); self.cursor.click_pulse(); self.set_mode("claude", "computing", 3500); self.bubble.say("🖱 Claude está mexendo no PC", 2500); return
        class GrantAsk:
            chat = False
            def __init__(inner, h): inner.h, inner.id = h, h.id
            def answer(inner, decision):
                if decision == "session":
                    self.computer_grant_until = time.time() + 300; self.bubble.say("Liberado por 5 minutos", 2500); decision = "allow"
                if decision == "allow":
                    self.cursor.click_pulse()
                inner.h.answer(decision)
        m2 = dict(msg); m2["always"] = "" if danger else "Liberar por 5 min"
        self.asks.append((m2, GrantAsk(handle)))
        if not self.askbox.isVisible():
            self._ask_next()

    def _ask_in(self, msg: dict, handle):
        if msg.get("kind") == "computer":
            self._computer_ask(msg, handle); return
        if not self.settings.ask_box or not self.settings.react:
            handle.answer(""); return                    # devolve ao terminal
        self.asks.append((msg, handle))
        if not self.askbox.isVisible():
            self._ask_next()

    def _context_warning(self, pct: float):
        if self.mode not in ("drag", "fall") and not self.askbox.isVisible():
            self.set_mode("claude", "alert", 6000); self.bubble.say(f"⚠ Contexto em {pct:.0f}%: passar o bastão?", 8000)

    # ---- tarefas em segundo plano
    def _tasks_changed(self):
        n = len(self.tasks.running)
        if n and not self.askbox.isVisible() and self.mode in ("idle", "walk", "greeting", "follow", "sleep", "claude") and not self.runner.busy:
            self._task_mode = True
            self.set_mode("claude", "typing", 3_600_000)
            self.bubble.say(f"⏳ {n} tarefa{'s' if n != 1 else ''} em andamento")
        elif not n and self._task_mode:
            self._task_mode = False
            if self.mode == "claude" and not self.bubble.hide_timer.isActive():
                self.bubble.hide(); self.set_mode("idle", "idle", 800)

    def _schedule_fired(self, s):
        if self.mode not in ("drag", "fall") and not self.askbox.isVisible():
            self.set_mode("claude", "alert" if False else "typing", 6000); self.bubble.say(f"⏱ Agendado: {s.name[:34]}", 6000)
        self._notify("Agente agendado iniciou", f"{s.name} · {s.project}")

    # ---- aviso ao copiar um erro (opt-in: settings.clip_watch)
    def _usage_crossed(self, lim, mark: int):
        """A sessao ou a semana passou de 80% ou 95%: avisa uma vez por janela, com o texto do proprio Claude."""
        from . import usage as _u
        wait = _u.fmt_wait(_u.reset_in(lim))
        self.set_mode("claude", "alert", 20000)
        self.bubble.say(f"⚠ {lim.pct}% do limite: {lim.label.replace('Current ', '').lower()}" + (f". Reseta em {wait}" if wait else ""), 12000)
        self._notify("Limite de uso do Claude", lim.line)

    def _set_launch_mode(self, mode: str):
        from . import system
        self.settings.launch_mode = mode; self.settings.save(); system.apply_launch_mode(mode)
        self.bubble.say("Vou abrir só quando o Claude abrir" if mode == "with-claude" else "Vou abrir junto com o computador", 3500)

    def _claude_gone_tick(self):
        """Aberto por causa do Claude (vigia ou hook) e o Claude ja fechou ha uns minutos, sem nada rodando: fecha sozinho."""
        import os
        from . import watch
        if not (os.environ.get(watch.PET_ENV) and self.settings.quit_with_claude):
            return
        now = watch.classify(watch.snapshot())
        if now["code"] or now["desktop"]:
            self._gone = 0; return
        self._gone = getattr(self, "_gone", 0) + 1
        busy = self.runner.busy or bool(self.tasks.running) or self.chat.isVisible() or self.askbox.isVisible()
        if self._gone >= 6 and not busy:                                # 6 conferencias de 30 s = 3 minutos sem o Claude
            QApplication.instance().quit()

    def _toggle_setting(self, key: str):
        setattr(self.settings, key, not getattr(self.settings, key)); self.settings.save()
        msg = {"clip_watch": "Aviso de erro copiado", "auto_review": "Revisão automática", "open_with_claude": "Abrir com o Claude Code", "open_with_desktop": "Abrir com o Claude Desktop", "quit_with_claude": "Fechar sozinho"}[key]
        self.bubble.say(f"{msg}: {'ligado' if getattr(self.settings, key) else 'desligado'}", 2500)

    def _clip_changed(self):
        if not self.settings.clip_watch:
            return
        from .clipwatch import looks_like_error
        mime = QApplication.clipboard().mimeData()
        text = mime.text() if mime is not None and mime.hasText() else ""
        if text and text != self._clip_last and looks_like_error(text):
            self._clip_last = text
            if not (self.chat.isVisible() and self.chat.isActiveWindow()):
                self.clip_popup.show_for(text)

    def _clip_ask(self):
        self.quick_attach(QApplication.clipboard().mimeData())
        self.chat.input.setPlainText("Explique este erro e proponha a correção."); self.chat.input.setFocus()

    def _popup_view(self, t):
        if t is None:
            return
        if not self.chat.isVisible():
            self.chat.show_near(self.x_center() - 220, self.y())
        elif self.chat._collapsed:
            self.chat.toggle_minimize()
        self.chat.open_task(t)

    def _popup_approve(self, t):
        if t is not None:
            import os
            (self.tasks.request_merge if t.worktree and os.path.isdir(t.worktree) and not t.merged else self.tasks.request_commit)(t)

    def _task_done(self, t):
        ok = t.status == "done"
        if ok and t.pending_review and self.settings.notify and not (self.chat.isVisible() and self.chat.isActiveWindow()):
            import os
            from .tasks import risk_flags
            self.popup.show_task(t, risk_flags(t), bool(t.worktree) and os.path.isdir(t.worktree) and not t.merged)
        if self.mode not in ("drag", "fall") and not self.askbox.isVisible():
            self.set_mode("claude", "done" if ok else "error", 4500)
            title = t.title if len(t.title) < 34 else t.title[:33] + "…"
            nf = t.stat[0]
            self.bubble.say(("✓ Tarefa pronta: " if ok else "✕ Tarefa falhou: ") + title + (f" · {nf} arquivo{'s' if nf != 1 else ''} mudou" if nf and ok else ""), 6000)
        self._notify("Tarefa pronta" if ok else "Tarefa falhou", f"{t.project} · {int(t.elapsed // 60)}min{int(t.elapsed % 60):02d}s · {t.title[:60]}")

    def new_task(self):
        """Menu/bandeja: abre o chat direto na aba Tarefas."""
        if not self.chat.isVisible():
            self.chat.show_near(self.x_center() - 220, self.y())
        elif self.chat._collapsed:
            self.chat.toggle_minimize()
        if self.chat.stack.currentIndex() != 1:
            self.chat.toggle_history()
        self.chat.history.set_mode("tasks"); self.chat.history.tasks_panel.input.setFocus()

    def _ask_in_chat(self, msg: dict, handle):
        """Pedido de permissao do Claude que o chat do pet esta rodando: sempre mostra a caixa (nao ha terminal)."""
        self.asks.append((msg, handle))
        if not self.askbox.isVisible():
            self._ask_next()

    def _ask_next(self):
        if not self.asks:
            self.set_mode("idle", "idle", 1000)
            return
        msg, _ = self.asks[0]
        self._cur_kind = msg.get("kind", "")
        self.last_activity.restart(); self.bubble.hide()
        self.set_mode("claude", "alert", 120000)
        self.askbox.ask(msg.get("question", "Permitir?"), msg.get("detail", ""), bool(msg.get("danger")), msg.get("cwd", ""), msg.get("always", ""))
        self.askbox.follow(self.geometry())
        self._notify("Claude pergunta", msg.get("question", "Permitir?"))

    def _ask_answered(self, decision: str):
        if self.asks:
            msg0, handle = self.asks.pop(0)
            handle.answer(decision)
            if decision == "allow" and not msg0.get("danger") and msg0.get("kind") != "computer":
                self._maybe_offer_allow(msg0)
            if decision == "" and getattr(handle, "chat", False) and msg0.get("danger"):
                self.open_terminal()                   # perigoso e veio do chat: continua no terminal, la voce decide
            if decision in ("allow", "session"):
                self.set_mode("claude", "happy", 1800); self.bubble.say("Autorizado ✓" if decision == "allow" else "Autorizado nesta sessão ✓", 1800)
            elif decision == "deny":
                self.set_mode("claude", "idle", 1800); self.bubble.say("Recusado", 1800)
        QTimer.singleShot(250, self._ask_next if self.asks else (lambda: None))

    def _maybe_offer_allow(self, msg: dict):
        """Aprovou o mesmo comando seguro varias vezes: oferece liberar de vez neste projeto (grava em .claude/settings.local.json)."""
        from . import allowlist
        rule = allowlist.rule_for(msg.get("tool", ""), msg.get("detail", "")); cwd = msg.get("cwd") or self.runner.cwd
        if not rule or not cwd or not allowlist.record(cwd, rule):
            return
        def ask():
            from PySide6.QtWidgets import QMessageBox
            box = QMessageBox(self.chat if self.chat.isVisible() else None); box.setWindowTitle("Cansou de aprovar?")
            box.setText(f"Você já aprovou {rule[5:-1].replace(':*', '')} várias vezes neste projeto.\n\nLiberar de vez aqui? Fica em .claude/settings.local.json deste projeto e você pode apagar quando quiser.")
            yes = box.addButton("Liberar neste projeto", QMessageBox.ButtonRole.AcceptRole); box.addButton("Agora não", QMessageBox.ButtonRole.RejectRole)
            no = box.addButton("Não perguntar mais deste", QMessageBox.ButtonRole.DestructiveRole)
            box.exec()
            if box.clickedButton() is yes:
                self.bubble.say("Liberado neste projeto ✓" if allowlist.apply(cwd, rule) else "Não consegui gravar a regra", 3500)
            elif box.clickedButton() is no:
                allowlist.decline(cwd, rule)
        QTimer.singleShot(900, ask)

    def _ask_gone(self, id_: str):
        """O hook desistiu (voce respondeu no terminal ou deu timeout): tira a pergunta da tela."""
        was_first = bool(self.asks) and self.asks[0][1].id == id_
        self.asks = [a for a in self.asks if a[1].id != id_]
        if was_first:
            self.askbox.tick.stop(); self.askbox.hide()
            self._ask_next()

    def _bg_needs_you(self, sess: dict):
        """Um agente de fundo travou esperando voce (ex.: permissao): avisa mesmo com o chat fechado."""
        from .bgagents import waiting_label
        name = sess.get("name") or sess.get("id", "agente")
        self.set_mode("claude", "alert", 120000); self.bubble.say(f"O agente «{name}» está {waiting_label(sess)}", 40000)
        self._notify("Agente de fundo esperando você", f"{name}: {waiting_label(sess)}. Abra Agentes > Responder no terminal.")

    def _notify(self, title: str, message: str):
        """Aviso na area de notificacoes, so se o chat do pet nao estiver na sua frente."""
        if self.settings.notify and not (self.chat.isVisible() and self.chat.isActiveWindow()):
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.NoIcon, 7000)

    # ---- solte algo no bichinho: vira anexo no chat com botoes de acao
    def dragEnterEvent(self, e):
        if from_mime_ok(e.mimeData()):
            e.acceptProposedAction()
            if self.mode not in ("claude", "chat", "fall"):
                self.set_mode("idle", "inspecting", 60000)      # "o que e isso?" (detetive)
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        if self.anim.name == "inspecting" and self.mode == "idle":
            self.set_mode("idle", "idle", 800)

    def dropEvent(self, e):
        e.acceptProposedAction()
        self.quick_attach(e.mimeData())

    def quick_attach(self, mime):
        att = from_mime(mime)
        if not att:
            self.bubble.say("Não consegui ler isso", 2500); self.set_mode("idle", "error", 1500); return
        kind, ref, label, sub = att
        self.last_activity.restart()
        if not self.chat.isVisible():
            self.chat.show_near(self.x_center() - 220, self.y())
        self.chat.attach(kind, ref, label, sub)
        self.set_mode("chat", "happy", 2200)

    def capture_region(self):
        """Menu/chat: esconde o pet, tira um print, deixa voce arrastar uma regiao e anexa o recorte ao chat."""
        from PySide6.QtCore import QTimer as _T
        from .computer.screen import _capture
        from .regionui import RegionPicker, save_shot
        was_chat = self.chat.isVisible()
        self.hide(); self.chat.hide(); self.bubble.hide()
        def go():
            try:
                shot = _capture()
            except Exception:
                shot = None
            def back():
                self.show()
                if was_chat: self.chat.show()
            if shot is None or shot.isNull():
                back(); self.bubble.say("Não consegui capturar a tela", 3000); return
            self._picker = RegionPicker(shot)
            def got(img):
                f = save_shot(img); back()
                self.chat.show_near(self.x_center() - 220, self.y()) if not self.chat.isVisible() else None
                self.chat.attach("imagem", f"a imagem `{f}` (abra com a ferramenta Read para ver)", "Captura de tela", f"{img.width()}×{img.height()} px")
                self.set_mode("chat", "happy", 2200)
            self._picker.picked.connect(got); self._picker.cancelled.connect(back); self._picker.start()
        _T.singleShot(350, go)

    def ask_clipboard(self):
        """Menu/bandeja: 'Perguntar sobre o que copiei'."""
        self.quick_attach(QApplication.clipboard().mimeData())

    # ---- carinho: o mouse parado em cima por um instante
    def enterEvent(self, e):
        if self.settings.affection and self.mode in ("idle", "walk", "greeting", "follow"):
            self.hover_timer.start()

    def leaveEvent(self, e):
        self.hover_timer.stop()

    def _pet_me(self):
        if self.settings.affection and self.underMouse() and self.mode in ("idle", "walk", "greeting", "follow"):
            self.last_activity.restart(); self.set_mode("idle", "happy", 2600)

    def _sleep_ms(self) -> int:
        h = datetime.datetime.now().hour
        if self.settings.night_sleep and (h >= 22 or h < 6):
            return 30_000
        return self.settings.sleep_min * 60_000

    def _on_chat_state(self, state: str):
        self.last_activity.restart()
        if state in ("thinking", "typing"):
            self.set_mode("chat", CHAT_ANIM[state])
        else:
            self.set_mode("chat", CHAT_ANIM[state], 3500)

    def _pick_next(self):
        r = random.random()
        if self.follow:
            self.set_mode("follow", "walking"); return
        if r < 0.45 and self.settings.walk:
            self.dir = random.choice((-1, 1)); self.flip = self.dir < 0
            self.set_mode("walk", "walking", random.randint(2500, 7000))
        elif r < 0.55:
            self.set_mode("idle", random.choice(GAGS), 11000)
        else:
            self.set_mode("idle", random.choice(IDLES), random.randint(4000, 9000))

    def _tick(self):
        dt = self.clock.restart() / 1000.0
        if self.mode == "drag" or getattr(self, "tour", False) or (self.settings.reduce_motion and self.mode in ("walk", "follow")):
            self.update(); return
        if self.mode == "fall":                      # desce de paraquedas depois de ser solto no alto
            self.fall_y += 150.0 * dt
            ground = self._ground_y()
            if self.fall_y >= ground:
                self.set_mode("idle", "greeting", 1800)
                self._place_ground()
            else:
                self.move(int(self.x), int(self.fall_y))
            self.update(); return
        elapsed_mode = self.anim_clock.elapsed()
        g = self.screen_geo()
        chat_open = self.chat.isVisible()
        if self.mode == "chat":
            if self.mode_until and elapsed_mode > self.mode_until:
                self.set_mode("idle", "waiting-for-you" if chat_open else "idle")
        elif self.mode == "claude":
            if elapsed_mode > self.mode_until:
                self.set_mode("idle", "idle", 1500)
        elif self.mode == "sleep":
            pass
        elif self._sleep_ms() and self.last_activity.elapsed() > self._sleep_ms() and not self.follow:
            self.set_mode("sleep", "asleep")
        elif self.mode == "walk":
            self.x += self.dir * SPEED * dt
            if self.x <= g.left() or self.x >= g.right() - self.width():
                self.dir *= -1; self.flip = self.dir < 0
            if elapsed_mode > self.mode_until:
                self._pick_next()
        elif self.mode == "follow" or self.follow:
            tx = QCursor.pos().x() - self.width() / 2
            d = tx - self.x
            if abs(d) > 70:
                self.dir = 1 if d > 0 else -1; self.flip = self.dir < 0
                self.x += self.dir * FOLLOW_SPEED * dt
                self.set_mode("follow", "walking")
            else:
                self.set_mode("follow", "idle")
        elif self.mode in ("idle", "greeting"):
            if elapsed_mode > max(self.mode_until, 1):
                self._pick_next()
        self._place_ground()
        if self.askbox.isVisible():
            self.askbox.follow(self.geometry())
        if self.chat.isVisible() and self.chat._collapsed:
            self.chat.dock(self.geometry())
        if self.bubble.isVisible():
            if self.mode not in ("claude",) and not self.bubble.hide_timer.isActive():
                self.bubble.hide()
            else:
                self.bubble.follow(self.geometry())
        self.update()

    # ---- desenho
    def _update_mask(self):
        fr = self.anim.frame_at(self.anim_clock.elapsed())
        key = (self.anim.name, fr, self.flip)
        if key != self._mask_key:
            self._mask_key = key
            self.setMask(self.anim.mask(fr, self.scale, self.flip, self.width()))

    def paintEvent(self, _):
        self._update_mask()
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        self.anim.paint(p, self.anim_clock.elapsed(), self.scale, self.flip)

    # ---- mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.globalPosition().toPoint()
            self._dragging = False
            self.last_activity.restart()

    def mouseMoveEvent(self, e):
        if self._press is None:
            return
        pos = e.globalPosition().toPoint()
        if not self._dragging and (pos - self._press).manhattanLength() > 6:
            self._dragging = True
            self.set_mode("drag", "error")
        if self._dragging:
            self.x = pos.x() - self.width() / 2
            self.move(int(self.x), pos.y() - self.height() // 2)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        was_drag = self._dragging
        self._press = None; self._dragging = False
        if was_drag:
            if self.y() < self._ground_y() - 50:
                self.fall_y = float(self.y()); self.set_mode("fall", "parachute")
            else:
                self.set_mode("idle", "idle", 1500)
        else:
            self.toggle_chat()

    def toggle_chat(self):
        if self.chat.isVisible() and self.chat._collapsed:      # minimizado (clicou fora): reabre
            self.chat.toggle_minimize(); self.set_mode("chat", "greeting", 2500)
        elif self.chat.isVisible():
            self.chat.hide(); self.set_mode("idle", "idle", 2000)
        else:
            self.chat.show_near(self.x_center() - 220, self.y())
            self.set_mode("chat", "greeting", 2500)
        self.last_activity.restart()

    def x_center(self):
        return int(self.x + self.width() / 2)

    def _extra_menu(self, m):
        """Itens da 1.1 (idioma, tema, notas, projeto, gasto, plugins, atualizacao...). Montado a cada clique direito: as marcas ficam em dia."""
        lm = m.addMenu("Idioma")
        for key, label in (("auto", "Automático / Auto"), ("pt", "Português"), ("en", "English")):
            lm.addAction(mark(label, self.settings.lang == key)).triggered.connect(lambda _=False, k=key: self._set_lang(k))
        tm = m.addMenu("Tema da interface")
        for key, (label, _p) in render.UI_THEMES.items():
            tm.addAction(mark(label, render.THEME == key)).triggered.connect(lambda _=False, k=key: self._set_ui_theme(k))
        for l in (self.usage.data.limits if getattr(self, "usage", None) else [])[:2]:
            from . import usage as _u
            w = _u.fmt_wait(_u.reset_in(l))
            a = m.addAction(f"{l.label.replace('Current ', '')}: {l.pct}%" + (f" · reseta em {w}" if w else "")); a.setEnabled(False)
        bm = m.addMenu("Cérebro")
        from .brainui import open_brain
        br = open_brain(self.settings)
        bm.addAction("Criar ou atualizar (exportar a memória do Claude)").triggered.connect(self.brain_export)
        bm.addAction("Salvar esta conversa no cérebro").triggered.connect(self.brain_save_chat)
        bm.addAction("Buscar no cérebro…").triggered.connect(self.brain_search)
        bm.addAction(mark("Conectado ao Claude Code (bloco no CLAUDE.md)", br.connected())).triggered.connect(self.brain_toggle_connect)
        bm.addAction("Abrir a pasta do cérebro").triggered.connect(self.brain_open_folder)
        m.addAction("Workflow da conversa…").triggered.connect(self.chat.open_workflow)
        m.addAction(mark("Passar o bastão sozinho aos 85% de contexto", self.settings.auto_handoff)).triggered.connect(lambda: self._toggle_setting("auto_handoff"))
        m.addAction(mark("Ponto de restauração antes de cada pedido (Desfazer)", self.settings.checkpoints)).triggered.connect(lambda: self._toggle_setting("checkpoints"))
        m.addAction("Pergunta rápida…").triggered.connect(self.quick_ask)
        m.addAction("Notas rápidas…").triggered.connect(self.open_notes)
        m.addAction(mark("Chat em janela comum (barra de tarefas, redimensionável)", self.chat._detached)).triggered.connect(lambda: self.chat.set_detached(not self.chat._detached))
        pm = m.addMenu("Projeto")
        pm.addAction("Novo projeto a partir de modelo…").triggered.connect(self.new_project)
        pm.addAction("Commitar tudo (Git)…").triggered.connect(self.git_commit_all)
        sm = m.addMenu("Alerta de gasto")
        cur = float(getattr(self.settings, "cost_alert", 0) or 0)
        for val, label in ((0, "Desligado"), (1, "US$ 1 por dia"), (5, "US$ 5 por dia"), (10, "US$ 10 por dia"), (20, "US$ 20 por dia")):
            sm.addAction(mark(label, cur == val)).triggered.connect(lambda _=False, v=val: self._set_cost_alert(v))
        m.addAction(mark("Avisar de ordens escondidas em arquivos que o Claude lê", self.settings.scan_injection)).triggered.connect(lambda: self._toggle_setting("scan_injection"))
        m.addAction(mark("Modo demonstração (esconde seu nome e pastas)", self.settings.demo_mode)).triggered.connect(self._toggle_demo)
        m.addAction(mark("Reduzir movimento (bichinho parado)", self.settings.reduce_motion)).triggered.connect(lambda: self._toggle_setting("reduce_motion"))
        m.addAction("Plugins recomendados…").triggered.connect(self.open_recommended)
        if self.update_info:
            m.addAction(f"Baixar a atualização {self.update_info['tag']}").triggered.connect(self.download_update)
        m.addAction("Reportar um problema…").triggered.connect(self.report_problem)
        m.addAction("Rever o tour").triggered.connect(self.start_tour)

    def contextMenuEvent(self, e):
        m = menu(self)
        m.addAction(mark("Me seguir", self.follow)).triggered.connect(lambda: self._set_follow(not self.follow))
        sub = m.addMenu("Quando abrir")
        sub.addAction(mark("Só quando o Claude abrir", self.settings.launch_mode == "with-claude")).triggered.connect(lambda: self._set_launch_mode("with-claude"))
        sub.addAction(mark("Junto com o computador", self.settings.launch_mode == "login")).triggered.connect(lambda: self._set_launch_mode("login"))
        sub.addSeparator()
        sub.addAction(mark("Abrir com o Claude Code", self.settings.open_with_claude)).triggered.connect(lambda: self._toggle_setting("open_with_claude"))
        sub.addAction(mark("Abrir com o Claude Desktop", self.settings.open_with_desktop)).triggered.connect(lambda: self._toggle_setting("open_with_desktop"))
        sub.addAction(mark("Fechar sozinho quando o Claude fechar", self.settings.quit_with_claude)).triggered.connect(lambda: self._toggle_setting("quit_with_claude"))
        m.addAction(mark("Avisar quando eu copiar um erro", self.settings.clip_watch)).triggered.connect(lambda: self._toggle_setting("clip_watch"))
        m.addAction(mark("Revisar resultados dos agentes com o Haiku", self.settings.auto_review)).triggered.connect(lambda: self._toggle_setting("auto_review"))
        m.addAction("Nova tarefa em segundo plano…").triggered.connect(self.new_task)
        m.addAction("Perguntar sobre o que copiei").triggered.connect(self.ask_clipboard)
        m.addAction("Abrir chat").triggered.connect(self.toggle_chat)
        m.addAction("Capturar uma região da tela…").triggered.connect(self.capture_region)
        m.addAction("Abrir no terminal").triggered.connect(self.open_terminal)
        self._extra_menu(m)
        m.addAction("Conta e configuração…").triggered.connect(self.open_setup)
        if self.computer_on:
            m.addAction("■ Parar o controle do PC").triggered.connect(self.stop_computer)
        m.addAction("Esconder bichinho (volta pela bandeja)").triggered.connect(self.toggle_visible)
        m.addSeparator()
        m.addAction("Sair").triggered.connect(QApplication.quit)
        m.exec(e.globalPos())

    # ---- 1.1: rotina de um minuto, bom dia, gasto, atualizacao
    def _minute(self):
        msg = self.mood.tired_message()
        if msg and not self.chat.isVisible():
            self.bubble.say(msg, 7000)
        total, warn = self.spend.poll(self.runner.cost_total, self.tasks.today_cost(), float(getattr(self.settings, "cost_alert", 0) or 0))
        if warn:
            self.set_mode("claude", "alert", 6000)
            self.bubble.say(f"⚠ Você já gastou US$ {total:.2f} hoje (alerta de US$ {self.settings.cost_alert:.2f})", 12000)
            if self.settings.notify:
                self._notify_sys("Alerta de gasto", f"US$ {total:.2f} hoje")

    def _notify_sys(self, title: str, text: str):
        try:
            self.tray.showMessage(title, text, QSystemTrayIcon.MessageIcon.Information, 6000)
        except Exception:
            pass

    def _greet_day(self):
        from .mood import greeting
        today = datetime.date.today().isoformat()
        if self.settings.last_greet == today:
            return
        self.settings.last_greet = today; self.settings.save()
        self.set_mode("claude", "greeting", 3000); self.bubble.say(greeting(datetime.datetime.now().hour), 4000)

    def _check_update(self):
        if not self.settings.check_updates or self.settings.last_update_check == datetime.date.today().isoformat():
            return
        import threading
        from . import updater
        def work():
            try:
                info = updater.fetch_latest()
                self.settings.last_update_check = datetime.date.today().isoformat(); self.settings.save()
                if updater.newer(info["tag"], updater.current()):
                    self.update_found.emit(info)
            except Exception:
                pass                                   # sem rede ou GitHub fora: tenta amanha
        threading.Thread(target=work, daemon=True).start()

    def _scan_read(self, path: str):
        """O Claude vai ler este arquivo: procura ordens escondidas nele (no PC, em segundo plano)."""
        import threading
        from . import injection
        threading.Thread(target=lambda: (lambda f: f and self.injection_found.emit(path, f))(injection.scan_file(path)), daemon=True).start()

    def _injection_found(self, path: str, findings: list):
        from . import injection
        self.set_mode("claude", "alert", 9000)
        self.bubble.say(f"⚠ {os.path.basename(path)} tem texto que parece dar ordens ao Claude: {injection.summary(findings)}", 14000)
        self._notify("Possível injeção de prompt", f"{os.path.basename(path)}: {injection.summary(findings)}")

    def _update_found(self, info: dict):
        self.update_info = info
        self.bubble.say(f"Versão nova: {info['tag']}! Botão direito > Baixar a atualização", 9000)

    def download_update(self):
        info = self.update_info
        if not info:
            self.bubble.say("Você já está na versão mais nova", 3000); return
        import threading
        from . import updater
        self.bubble.say("Baixando e conferindo a atualização…", 4000)
        dest = os.path.expanduser("~/Downloads") if os.path.isdir(os.path.expanduser("~/Downloads")) else os.path.expanduser("~")
        def work():
            try:
                path, ok, msg = updater.download(info, dest)
            except Exception as e:
                path, ok, msg = None, False, f"falhou: {type(e).__name__}"
            self.update_result.emit(str(path), ok, msg)
        threading.Thread(target=work, daemon=True).start()

    def _update_done(self, path: str, ok: bool, msg: str):
        self.bubble.say((f"Baixado e conferido: {path}. Extraia e rode o instalador." if ok else f"Não deu: {msg}"), 12000)

    def quick_ask(self):
        self.quick.open_at(self.mapToGlobal(self.rect().topLeft()) - QPoint(150, 54))

    def open_notes(self):
        from .extras import NotesDialog
        d = NotesDialog(self.chat if self.chat.isVisible() else None)
        d.ask.connect(lambda path: (self.chat.isVisible() or self.chat.show_near(self.x_center() - 220, self.y()),
                                    self.chat.attach("arquivo", f"o arquivo `{path}` (são as minhas notas; leia com a ferramenta Read)", "Notas rápidas", "notes.md"),
                                    self.chat.input.setFocus()))
        d.exec()

    def new_project(self):
        from .extras import NewProjectDialog, create_project
        base = self.settings.workdir or os.path.expanduser("~")
        d = NewProjectDialog(base, self.chat if self.chat.isVisible() else None)
        if d.exec() and d.name.text().strip():
            try:
                path, prompt = create_project(base, d.name.text().strip(), d.tpl.currentText())
            except FileExistsError:
                self.bubble.say("Já existe uma pasta com esse nome", 4000); return
            from types import SimpleNamespace
            if not self.chat.isVisible():
                self.chat.show_near(self.x_center() - 220, self.y())
            self.chat.new_chat_in(SimpleNamespace(cwd=path)); self.chat.input.setPlainText(prompt)

    def git_commit_all(self):
        from .extras import commit_all
        commit_all(self.chat, self.runner.cwd, lambda m: self.bubble.say(m, 5000))

    def report_problem(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from . import report
        QDesktopServices.openUrl(QUrl(report.issue_url()))
        self.bubble.say("Abri a issue já preenchida. Revise antes de enviar.", 5000)

    def open_recommended(self):
        from PySide6.QtWidgets import QDialog, QPushButton, QVBoxLayout
        from .pluginsui import PluginService
        from .recommended import RecommendedBox, install
        d = QDialog(self.chat if self.chat.isVisible() else None); d.setWindowTitle("Plugins recomendados")
        box = RecommendedBox(); go = QPushButton("Instalar os marcados"); lay = QVBoxLayout(d); lay.addWidget(box); lay.addWidget(go)
        svc = PluginService()
        def run():
            picks = box.checked(); go.setEnabled(False)
            install(svc, picks, lambda m: go.setText(m), lambda ok, failed: (self.bubble.say("Plugins instalados ✓" if ok else "Não consegui instalar: " + ", ".join(failed), 6000), d.accept()))
        go.clicked.connect(run); d.exec()

    def _set_ui_theme(self, key: str):
        if key == render.THEME:
            return
        self.settings.ui_theme = key; self.settings.save()
        render.retheme(key)                              # reestiliza o chat, os paineis e os icones que ja estao abertos
        self.chat._render(); self.chat.update(); self.update()
        self.bubble.say("Tema aplicado!", 1800)

    # ---- cerebro nativo (vault Obsidian com a memoria do Claude)
    def brain_export(self):
        from .brainui import open_brain
        b = open_brain(self.settings)
        st = b.export_memory()
        if not b.connected():
            b.connect()
        extra = f", {len(st['kept'])} editada(s) à mão preservada(s)" if st["kept"] else ""
        self.bubble.say(f"Cérebro pronto: {st['files']} memórias em {st['notes']} notas{extra}. Conectado ao Claude Code.", 9000)

    def brain_save_chat(self):
        from .brainui import open_brain, session_text
        title, body = session_text(self.chat.messages)
        if not body:
            self.bubble.say("Ainda não há conversa para salvar", 3500); return
        b = open_brain(self.settings)
        name = b.save_session(title, title, body, project=os.path.basename(self.runner.cwd.rstrip("/")))
        self.bubble.say(f"Salvo no cérebro: {name}", 6000)

    def brain_search(self):
        from PySide6.QtWidgets import QInputDialog
        from .brainui import open_brain
        q, ok = QInputDialog.getText(self.chat if self.chat.isVisible() else None, "Buscar no cérebro", "O que você procura?")
        if not ok or not q.strip():
            return
        hits = open_brain(self.settings).search(q.strip(), limit=3)
        if not hits:
            self.bubble.say("Nada encontrado no cérebro", 4000); return
        if not self.chat.isVisible():
            self.chat.show_near(self.x_center() - 220, self.y())
        ctx = "\n\n".join(f"### {h['title']} ({h['path']})\n{h['snippet']}" for h in hits)
        self.chat.attach("texto", f"o texto abaixo (trechos do meu cérebro local sobre «{q.strip()}»):\n\n{ctx}", f"Cérebro: {q.strip()[:28]}", f"{len(hits)} notas")
        self.chat.input.setFocus()

    def brain_toggle_connect(self):
        from .brainui import open_brain
        b = open_brain(self.settings)
        self.bubble.say(b.disconnect() if b.connected() else b.connect(), 4500)

    def brain_open_folder(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from .brainui import open_brain
        b = open_brain(self.settings); b.ensure()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(b.root)))

    def _set_cost_alert(self, v: float):
        self.settings.cost_alert = float(v); self.settings.save()
        self.bubble.say("Alerta de gasto desligado" if not v else f"Aviso quando passar de US$ {v:.0f} no dia", 3500)

    def _toggle_demo(self):
        self.settings.demo_mode = not self.settings.demo_mode; self.settings.save()
        from . import privacy
        privacy.set_demo(self.settings.demo_mode); self.chat._render()
        self.bubble.say("Modo demonstração " + ("ligado" if self.settings.demo_mode else "desligado"), 3000)

    def _set_lang(self, key: str):
        from . import i18n
        self.settings.lang = key; self.settings.save()
        i18n.set_lang(key); i18n.retranslate()
        self.chat._render(); self.chat.history.update(); self.update()
        self.bubble.say("Language: " + ("English" if i18n.LANG == "en" else "Português"), 1800)

    def start_tour(self):
        from .tour import Tour
        self._tour = Tour(self); self._tour.start()

    def apply_settings(self):
        """Aplica o que mudou na aba Personalizar."""
        st = self.settings
        sprites.configure(st.accessory, st.theme, st.shadow)
        self.scale = float(st.scale)
        self.follow = st.follow
        base = sprites.get("idle")
        self.resize(int(base.w * self.scale), int(base.h * self.scale))
        self.anim = sprites.get(self.anim.name)
        self._mask_key = None
        if not st.react:
            self.bubble.hide()
            if self.mode == "claude":
                self.set_mode("idle", "idle", 1000)
        if self.follow:
            self.set_mode("follow", "walking")
        elif self.mode == "follow":
            self.set_mode("idle", "idle", 1000)
        self._place_ground()

    def _set_follow(self, on: bool):
        self.settings.follow = on; self.settings.save()
        self.follow = on
        self.last_activity.restart()
        self._pick_next() if on else self.set_mode("idle", "idle", 1000)

    def open_setup(self):
        from .setupui import SetupDialog
        SetupDialog(self.settings).exec()

    def open_terminal(self):
        cmd = ["claude"] + (["--resume", self.runner.session_id] if self.runner.session_id else [])
        if not open_in_terminal(cmd, self.runner.cwd):
            self.bubble.say("Não achei um terminal instalado", 3500)

"""Assistente de primeiros passos e tela de conta: Claude Code instalado, conta conectada, hooks, inicio automatico e pasta padrao."""
import pathlib, threading
from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (QApplication, QScrollArea, QDialog, QGridLayout, QLayout, QSizePolicy, QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

from . import account, install, render, system
from .ui import Switch

QSS = f"""
QDialog {{ background:{render.BG}; }}
QLabel {{ color:{render.SOFT}; font-family:Inter; font-size:12px; background:transparent; }}
QLabel#h1 {{ color:{render.TEXT}; font-family:'Source Serif 4','Noto Serif',serif; font-size:22px; font-weight:600; }}
QLabel#t {{ color:{render.TEXT}; font-size:13px; font-weight:600; }}
QLabel#s {{ color:{render.MUTED}; font-size:11px; }}
QFrame#step {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:14px; }}
QPushButton {{ background:#3a3936; color:{render.TEXT}; border:1px solid transparent; border-radius:10px; padding:7px 14px; font-family:Inter; font-size:12px; font-weight:600; }}
QPushButton:hover {{ background:#4a4945; }}
QPushButton:focus {{ border:1px solid {render.ACCENT}; }}
QPushButton#go {{ background:{render.ACCENT}; color:#fff; }}
QPushButton#go:hover {{ background:#e8896a; }}
QPushButton#link {{ background:transparent; color:{render.MUTED}; border:none; padding:3px 6px; }}
QPushButton#link:hover {{ color:{render.TEXT}; }}
QScrollArea {{ background:transparent; border:none; }}
QWidget#setupbody {{ background:transparent; }}
QFrame#recbox {{ background:transparent; border:none; }}
QCheckBox {{ color:{render.TEXT}; font-family:Inter; font-size:12px; spacing:8px; }}
QScrollBar:vertical {{ background:transparent; width:8px; margin:2px; }}
QScrollBar::handle:vertical {{ background:#4a4945; border-radius:3px; min-height:28px; }}
QScrollBar::handle:vertical:hover {{ background:#5c5b56; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
"""

class Step(QFrame):
    def __init__(self, title: str):
        super().__init__(); self.setObjectName("step")
        self.icon = QLabel("…"); self.icon.setFixedWidth(24); self.icon.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.icon.setStyleSheet("font-size:16px;font-weight:700;color:#9c9a92;")
        self.title = QLabel(title); self.title.setObjectName("t")
        self.sub = QLabel(""); self.sub.setObjectName("s"); self.sub.setWordWrap(True)
        self.sub.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.actions = QHBoxLayout(); self.actions.setSpacing(6)
        g = QGridLayout(self); g.setContentsMargins(12, 10, 12, 12); g.setHorizontalSpacing(10); g.setVerticalSpacing(4)   # grade: o Qt calcula a altura do texto quebrado
        g.addWidget(self.icon, 0, 0, 3, 1, Qt.AlignmentFlag.AlignTop); g.addWidget(self.title, 0, 1); g.addWidget(self.sub, 1, 1); g.addLayout(self.actions, 2, 1)
        g.setColumnStretch(1, 1)

    def state(self, ok, text: str):
        self.icon.setText("✓" if ok is True else "✕" if ok is False else "…")
        self.icon.setStyleSheet(f"font-size:16px;font-weight:700;color:{'#6fbf73' if ok is True else '#e5b94e' if ok is False else '#9c9a92'};")
        self.sub.setText(text)

    def buttons(self, *items):
        while self.actions.count():
            w = self.actions.takeAt(0).widget()
            if w: w.hide(); w.setParent(None); w.deleteLater()
        for label, cb, kind in items:
            b = QPushButton(label); b.setCursor(Qt.CursorShape.PointingHandCursor)
            if kind: b.setObjectName(kind)
            b.clicked.connect(lambda _=False, c=cb: c()); self.actions.addWidget(b)
        self.actions.addStretch()

class SetupDialog(QDialog):
    _status = Signal(object)

    def __init__(self, settings, parent=None, auto: bool = False):
        super().__init__(parent)
        self.settings = settings; self.auto = auto
        self.setWindowTitle("Claude Pet · conta e configuração"); self.setStyleSheet(QSS); self.setMinimumWidth(540)
        h = QLabel("Primeiros passos"); h.setObjectName("h1")
        sub = QLabel("O pet roda o Claude Code que já está no seu computador e usa a sua conta. Ele não guarda senha nem token: o login é do próprio Claude Code, e nada sai da sua máquina por conta do pet.")
        sub.setWordWrap(True)
        self.s_cli, self.s_acc, self.s_hooks, self.s_auto, self.s_dir = (Step("1 · Claude Code"), Step("2 · Sua conta"), Step("3 · Conectar ao Claude Code"),
                                                                         Step("4 · Iniciar com o computador"), Step("5 · Pasta padrão dos chats"))
        from .recommended import RecommendedBox
        self.s_rec = Step("6 · Plugins recomendados"); self.s_rec.state(None, "Marque os que quiser. Só são instalados ao concluir, e o Claude Code precisa estar instalado.")
        self.rec_box = RecommendedBox(); self.s_rec.layout().addWidget(self.rec_box, 2, 1)
        from PySide6.QtWidgets import QCheckBox
        from . import brain as _brain
        self.s_brain = Step("7 · Cérebro local"); n_mem = len(_brain.memory_files())
        self.s_brain.state(None, f"Cria um vault Obsidian no seu computador com a memória do Claude em notas pequenas e ligadas (achou {n_mem} memória(s)). Dados pessoais como IPs e e-mails ficam de fora. Nada sai da máquina.")
        self.brain_cb = QCheckBox("Criar o cérebro e exportar a memória do Claude"); self.brain_cb.setChecked(bool(n_mem)); self.brain_cb.setEnabled(bool(n_mem))
        self.s_brain.layout().addWidget(self.brain_cb, 2, 1)
        self.done_b = QPushButton("Concluir"); self.done_b.setObjectName("go"); self.done_b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_b = QPushButton("Verificar de novo"); self.refresh_b.setObjectName("link"); self.refresh_b.setCursor(Qt.CursorShape.PointingHandCursor)
        foot = QHBoxLayout(); foot.addWidget(self.refresh_b); foot.addStretch(); foot.addWidget(self.done_b)
        lay = QVBoxLayout(self); lay.setContentsMargins(20, 18, 8, 16); lay.setSpacing(8)
        self.body = QWidget(); self.body.setObjectName("setupbody"); body = QVBoxLayout(self.body); body.setContentsMargins(0, 0, 12, 0); body.setSpacing(8)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.scroll.setWidget(self.body)
        from .widgets import mascot_pixmap
        pic = QLabel(); pm = mascot_pixmap("onb-conectar", 100); pm.setDevicePixelRatio(2.0); pic.setPixmap(pm); pic.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        if not pm.isNull() and (pm.width() > 60):
            body.addWidget(pic)
        body.addWidget(h); body.addWidget(sub)
        for st in (self.s_cli, self.s_acc, self.s_hooks, self.s_auto, self.s_dir, self.s_rec, self.s_brain): body.addWidget(st)
        body.addStretch()
        lay.addWidget(self.scroll, 1); lay.addLayout(foot)
        self.done_b.clicked.connect(self.finish); self.refresh_b.clicked.connect(self.check)
        self._status.connect(self._apply)
        self.acc = account.Account()
        self._poll = QTimer(self, interval=2500); self._poll.timeout.connect(self.check)
        self.check(); self.render_local()

    # ---- estado
    def check(self):
        threading.Thread(target=lambda: self._status.emit(account.status()), daemon=True).start()

    def _apply(self, acc):
        self.acc = acc
        if acc.installed:
            self.s_cli.state(True, f"Instalado (versão {acc.version or '?'}).")
            self.s_cli.buttons()
        else:
            self.s_cli.state(False, "Não encontrei o comando `claude`. Instale com um destes e depois clique em «Verificar de novo»:\n" +
                             "\n".join(f"• {t}: {c}" for t, c in account.INSTALL_HELP))
            self.s_cli.buttons(("Copiar comando de instalação", lambda: QApplication.clipboard().setText(account.INSTALL_HELP[0][1]), ""))
        if not acc.installed:
            self.s_acc.state(None, "Disponível depois de instalar o Claude Code."); self.s_acc.buttons()
        elif acc.logged_in:
            self._poll.stop()
            who = account.mask_email(acc.email) or "conta conectada"
            self.s_acc.state(True, f"Conectado como {who} · {acc.method_label}" + (f" · plano {acc.plan_label}" if acc.plan_label else "") + (f" · {acc.org}" if acc.org and acc.org != acc.email else ""))
            self.s_acc.buttons(("Trocar de conta", self.switch_account, ""), ("Sair da conta", self.logout, "link"))
        else:
            self.s_acc.state(False, "Nenhuma conta conectada. O login abre o navegador (e um terminal, caso peça um código para colar).")
            self.s_acc.buttons(("Entrar com a assinatura Claude", lambda: self.login("claudeai"), "go"), ("Entrar com API (Console)", lambda: self.login("console"), ""), ("SSO", lambda: self.login("sso"), "link"))
        self.render_local(); self._relayout()

    def _relayout(self):
        """Os textos mudam de tamanho: a janela mantem a largura minima e ajusta a altura ao texto quebrado."""
        """Ajusta a altura ao conteudo, mas nunca passa da tela: o que sobrar rola (ha 6 passos e a lista de plugins)."""
        self.body.layout().activate()
        w = max(200, self.scroll.viewport().width())
        need = self.body.layout().heightForWidth(w)
        if need <= 0:
            need = self.body.sizeHint().height()
        scr = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        cap = int(scr.height() * 0.9)
        total = need + 18 + 16 + 40 + 20                       # margens + rodape
        self.setMinimumHeight(min(360, cap)); self.setMaximumHeight(cap)
        self.resize(self.width(), max(360, min(total, cap)))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not getattr(self, "_fitting", False):
            self._fitting = True; QTimer.singleShot(0, lambda: (self._relayout(), setattr(self, "_fitting", False)))

    def render_local(self):
        ok = install.hooks_installed()
        self.s_hooks.state(ok, "O pet reage ao que o seu Claude Code faz (lendo, editando, pedindo permissão…). Adiciona hooks ao ~/.claude/settings.json, com backup." if not ok
                           else ("Já conectei automaticamente ao seu Claude Code (com backup do settings.json). Dá para desconectar quando quiser." if self.auto
                                 else "Conectado: o pet recebe os eventos do Claude Code."))
        self.s_hooks.buttons(("Desconectar", lambda: (install.uninstall(), self.render_local()), "link") if ok else ("Conectar agora", lambda: (install.install(), self.render_local()), "go"))
        auto = system.autostart_enabled()
        self.s_auto.state(auto, "O pet abre sozinho quando você liga o computador (os agendamentos só rodam com o pet aberto)." if not auto else "Ligado: o pet abre junto com o computador.")
        self.s_auto.buttons(("Desligar", lambda: (system.set_autostart(False), self.render_local()), "link") if auto else
                            ("Ligar", lambda: (system.set_autostart(True), system.install_menu_entry(), self.render_local()), "go"))
        QTimer.singleShot(0, self._relayout)
        d = self.settings.workdir or str(pathlib.Path.home())
        self.s_dir.state(True, f"{d.replace(str(pathlib.Path.home()), '~')}  (onde os chats começam; cada projeto usa a própria pasta)")
        self.s_dir.buttons(("Escolher…", self.pick_dir, ""))

    # ---- acoes
    def login(self, kind: str):
        if not account.login(kind):
            self.s_acc.state(False, "Não achei um terminal para abrir o login. Rode no seu terminal:  claude auth login")
        else:
            self.s_acc.state(None, "Faça o login no navegador (e no terminal que abriu, se pedir um código). Esperando…"); self._poll.start()

    def switch_account(self):
        account.logout(); self.check(); self.login("claudeai")

    def logout(self):
        account.logout(); self.check()

    def pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Pasta padrão dos chats", self.settings.workdir or str(pathlib.Path.home()))
        if d:
            self.settings.workdir = d; self.settings.save(); self.render_local()

    def finish(self):
        self.settings.onboarded = True; self.settings.save()
        if getattr(self, "brain_cb", None) and self.brain_cb.isChecked():
            try:
                from .brainui import open_brain
                b = open_brain(self.settings); b.export_memory(); b.connect()
            except Exception:
                pass                                                # o cerebro e um extra: nunca trava o assistente
        picks = self.rec_box.checked() if getattr(self, "acc", None) and account.status().installed else []
        if not picks:
            self.accept(); return
        from .pluginsui import PluginService
        from .recommended import install
        self.done_b.setEnabled(False); self.svc = PluginService()
        def finished(ok, failed):
            self.settings.recommended_done = True; self.settings.save(); self.accept()
        install(self.svc, picks, lambda m: self.done_b.setText(m), finished)

    def done(self, r):
        self._poll.stop(); super().done(r)

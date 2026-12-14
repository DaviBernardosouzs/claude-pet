"""Aba Plugins: gerencia os plugins do Claude Code pelo proprio `claude plugin` (a fonte oficial)."""
import json, os, pathlib, time
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QSize, QTimer, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QPushButton, QStackedWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from . import icons, render
from .widgets import EmptyState, icon_button
from .ui import Select, Switch, mark, menu

KNOWN = pathlib.Path.home() / ".claude" / "plugins" / "known_marketplaces.json"
AV = ["#d97757", "#6a9bcc", "#8aa56b", "#b49fcc", "#c9a24d", "#d98aa0", "#5fb3a5"]

def _avatar(name: str, size: int = 34) -> QLabel:
    col = AV[sum(map(ord, name)) % len(AV)]
    a = QLabel((name[:1] or "?").upper()); a.setAlignment(Qt.AlignmentFlag.AlignCenter); a.setFixedSize(size, size)
    a.setStyleSheet(f"background:{col}33; color:{col}; border-radius:{size // 3}px; font-family:Inter; font-size:{int(size * 0.42)}px; font-weight:700;")
    return a

class PluginService(QObject):
    """Roda `claude plugin ...` sem travar a interface."""
    busy_changed = Signal(bool)

    def __init__(self):
        super().__init__()
        self.installed: list = []
        self.available: list = []
        self.marketplaces: list = []
        self.busy = 0

    def run(self, args: list, done=None, parse_json=False):
        p = QProcess(self)
        env = QProcessEnvironment.systemEnvironment(); env.insert("CLAUDE_PET_CHILD", "1"); env.insert("NO_COLOR", "1"); p.setProcessEnvironment(env)
        self.busy += 1; self.busy_changed.emit(True)
        def fin(code, _s, p=p):
            try:
                self._fin(p, code, done, parse_json)
            except RuntimeError:
                pass                                    # o app fechou antes do processo terminar

        def _unused(code, _s, p=p):
            out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace").strip()
            err = bytes(p.readAllStandardError()).decode("utf-8", "replace").strip()
            self.busy -= 1; self.busy_changed.emit(self.busy > 0)
            data = None
            if parse_json and code == 0:
                try: data = json.loads(out)
                except ValueError: code, err = 1, err or "resposta inválida do claude plugin"
            if done: done(code == 0, data if parse_json else out, err)
            p.deleteLater()
        p.finished.connect(fin)
        p.start("claude", ["plugin", *args])
        p.closeWriteChannel()

    def _fin(self, p, code, done, parse_json):
        out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace").strip()
        err = bytes(p.readAllStandardError()).decode("utf-8", "replace").strip()
        self.busy -= 1; self.busy_changed.emit(self.busy > 0)
        data = None
        if parse_json and code == 0:
            try: data = json.loads(out)
            except ValueError: code, err = 1, err or "resposta inválida do claude plugin"
        if done: done(code == 0, data if parse_json else out, err)
        p.deleteLater()

    def refresh(self, done=None):
        def got(ok, data, err):
            if ok:
                self.installed = data.get("installed", []); self.available = data.get("available", [])
            if done: done(ok, err)
        self.run(["list", "--json", "--available"], got, parse_json=True)
        def mk(ok, data, err):
            if ok and isinstance(data, list): self.marketplaces = data
        self.run(["marketplace", "list", "--json"], mk, parse_json=True)

class Row(QWidget):
    clicked = Signal(object)

    def __init__(self, payload):
        super().__init__(); self.payload = payload; self.setObjectName("trow"); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True); self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.payload)

class PluginsPanel(QWidget):
    changed = Signal()                      # algo foi instalado/ligado/desligado: o chat precisa reiniciar o claude dele

    def __init__(self):
        super().__init__()
        self.svc = PluginService()
        self.sub = "installed"
        self.confirm_id = None              # id aguardando a segunda confirmacao (instalar/desinstalar)
        self.loaded = False
        self.loading = False
        self.error = ""
        self.loaded_at = 0.0
        # sub-abas
        self.sb = {}
        sub = QHBoxLayout(); sub.setSpacing(2); sub.setContentsMargins(4, 4, 4, 4)
        for key, label in (("installed", "Instalados"), ("discover", "Descobrir"), ("markets", "Marketplaces")):
            b = QPushButton(label); b.setObjectName("tab"); b.setCheckable(True); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_sub(k)); self.sb[key] = b; sub.addWidget(b)
        sub.addStretch()
        self.reload_b = icon_button("refresh", "Recarregar")
        sub.addWidget(self.reload_b)
        self.subbar = QFrame(); self.subbar.setObjectName("tabbar"); self.subbar.setLayout(sub)
        self.search = QLineEdit(); self.search.setObjectName("search"); self.search.setPlaceholderText("Buscar plugins…"); self.search.addAction(icons.icon("search", render.MUTED, 16), QLineEdit.ActionPosition.LeadingPosition)
        self.market = Select(); self.market.hide()
        self.refresh_b = QPushButton("Atualizar"); self.refresh_b.setObjectName("ghost"); self.refresh_b.setCursor(Qt.CursorShape.PointingHandCursor); self.refresh_b.hide()
        self.refresh_b.setToolTip("Baixa de novo os catálogos dos marketplaces")
        srow = QHBoxLayout(); srow.setSpacing(6); srow.addWidget(self.search, 1); srow.addWidget(self.market); srow.addWidget(self.refresh_b)
        self.list = QListWidget(); self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.list.setSpacing(2)
        self.list.setStyleSheet("QListWidget::item{padding:0;margin:0;} QListWidget::item:hover,QListWidget::item:selected{background:transparent;}")
        # adicionar marketplace
        self.add_in = QLineEdit(); self.add_in.setObjectName("search"); self.add_in.setPlaceholderText("owner/repo ou URL do marketplace")
        self.add_b = QPushButton("Adicionar"); self.add_b.setObjectName("run"); self.upd_b = QPushButton("Atualizar todos"); self.upd_b.setObjectName("ghost")
        for b in (self.add_b, self.upd_b): b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mrow = QWidget(); ml = QHBoxLayout(self.mrow); ml.setContentsMargins(0, 0, 0, 0); ml.setSpacing(6)
        ml.addWidget(self.add_in, 1); ml.addWidget(self.add_b); ml.addWidget(self.upd_b); self.mrow.hide()
        self.info = QTextBrowser(); self.info.setFixedHeight(118); self.info.hide()
        self.info.setStyleSheet(f"QTextBrowser{{background:{render.PANEL};border:1px solid {render.BORDER};border-radius:12px;padding:6px;font-family:'JetBrains Mono','Noto Sans Mono',monospace;font-size:11px;color:{render.SOFT};}}")
        self.status = QLabel(); self.status.setObjectName("stat"); self.status.setWordWrap(True)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(8)
        lay.addWidget(self.subbar); lay.addLayout(srow); lay.addWidget(self.mrow); lay.addWidget(self.list, 1); lay.addWidget(self.info); lay.addWidget(self.status)
        self.search.textChanged.connect(self.populate); self.market.currentIndexChanged.connect(self.populate)
        self.reload_b.clicked.connect(self.reload)
        self.add_b.clicked.connect(self.add_market); self.upd_b.clicked.connect(self.update_markets); self.refresh_b.clicked.connect(self.update_markets)
        self.svc.busy_changed.connect(lambda b: self.status.setText("Trabalhando…") if b else None)
        self._timer = QTimer(self, singleShot=True, interval=6000); self._timer.timeout.connect(self._drop_confirm)

    # ---- dados
    def reload(self):
        """Carrega instalados + catalogo (marketplaces) de forma assincrona."""
        if self.loading:
            return
        self.loading = True; self.error = ""
        self.status.setText("Carregando o marketplace…"); self.populate()
        def done(ok, err):
            self.loading = False; self.loaded = ok; self.error = "" if ok else (err or "falha ao consultar o claude plugin")
            if ok: self.loaded_at = time.time()
            self.populate_market_combo(); self.populate()
            if not ok:
                self.status.setText("Erro: " + self.error[:200])
            elif self.status.text().startswith("Carregando"):
                self.status.setText("")                # nao apaga mensagens de instalar/desligar
        self.svc.refresh(done)

    def preload(self):
        """Chamado ao abrir o pet: o catalogo ja esta pronto quando voce abrir a aba."""
        if not self.loaded:
            self.reload()

    def showEvent(self, e):
        super().showEvent(e)
        if not self.loaded or time.time() - self.loaded_at > 600:     # recarrega se tiver mais de 10 min
            self.reload()

    def market_age(self) -> str:
        try:
            import datetime as dt
            d = json.loads(KNOWN.read_text(encoding="utf-8"))
            ts = max(dt.datetime.fromisoformat(v["lastUpdated"].replace("Z", "+00:00")).timestamp() for v in d.values() if "lastUpdated" in v)
        except (OSError, ValueError, KeyError):
            return ""
        days = int((time.time() - ts) // 86400)
        return "atualizado hoje" if days < 1 else f"atualizado há {days} d"

    def set_sub(self, key: str):
        self.sub = key; self.confirm_id = None; self.info.hide(); self.populate()

    def populate_market_combo(self):
        cur = self.market.currentData()
        self.market.blockSignals(True); self.market.clear(); self.market.addItem("Todos os marketplaces", "")
        names = sorted({a.get("marketplaceName", "") for a in self.svc.available})
        for n in names:
            self.market.addItem(n, n)
        i = self.market.findData(cur); self.market.setCurrentIndex(max(i, 0)); self.market.blockSignals(False)

    # ---- listas
    def populate(self):
        for k, b in self.sb.items(): b.setChecked(k == self.sub)
        self.market.setVisible(self.sub == "discover"); self.refresh_b.setVisible(self.sub == "discover"); self.search.setVisible(self.sub != "markets"); self.mrow.setVisible(self.sub == "markets")
        sb = self.list.verticalScrollBar(); pos = sb.value()
        self.list.clear()
        q = self.search.text().strip().lower()
        if self.loading and not self.svc.installed and not self.svc.available:
            self._item(EmptyState("vazio-conexoes", "Carregando o marketplace…", "Pode levar alguns segundos na primeira vez.", compact=True), 200); return
        if self.error and not self.svc.available:
            self._item(EmptyState("vazio-conexoes", "Não consegui carregar o marketplace", self.error[:140] + "  Use «Atualizar» para tentar de novo.", compact=True), 220); return
        if self.sub == "installed": self._installed(q)
        elif self.sub == "discover": self._discover(q)
        else: self._markets()
        sb.setValue(pos)

    def _item(self, widget, h=64):
        it = QListWidgetItem(); it.setSizeHint(QSize(0, h + 6)); it.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.list.addItem(it); self.list.setItemWidget(it, widget)

    def _installed(self, q):
        rows = [p for p in self.svc.installed if not q or q in p["id"].lower()]
        self.sb["installed"].setText(f"Instalados ({len(self.svc.installed)})")
        for p in sorted(rows, key=lambda p: (not p.get("enabled"), p["id"])):
            name, _, mk = p["id"].partition("@")
            row = Row(p); row.clicked.connect(self.show_details)
            lay = QHBoxLayout(row); lay.setContentsMargins(10, 8, 8, 8); lay.setSpacing(10)
            lay.addWidget(_avatar(name))
            col = QVBoxLayout(); col.setSpacing(1)
            t = QLabel(name); t.setObjectName("cardTitle")
            ver = p.get("version", "")
            s = QLabel(f"{mk} · v{ver}" if ver and ver != "unknown" else mk); s.setObjectName("cardSub")
            for w in (t, s): w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            col.addWidget(t); col.addWidget(s); lay.addLayout(col, 1)
            synced = p.get("scope") == "synced"
            if synced:
                tag = QLabel("sincronizado"); tag.setObjectName("cardSub"); tag.setToolTip("Vem da sua conta: dá para ligar e desligar aqui, mas não desinstalar"); lay.addWidget(tag)
            sw = Switch(); sw.setChecked(bool(p.get("enabled"))); sw.setToolTip("Ligado" if p.get("enabled") else "Desligado")
            sw.toggled.connect(lambda v, pid=p["id"]: self.toggle(pid, v)); lay.addWidget(sw)
            more = icon_button("more", "Ações")
            more.clicked.connect(lambda _=False, pl=p, b=more: self._menu(pl, b)); lay.addWidget(more)
            self._item(row)
        if not rows:
            self._item(EmptyState("vazio-conexoes", "Nenhum plugin encontrado", "Instale pela aba Descobrir.", compact=True), 200)

    def _menu(self, p, btn):
        m = menu(self)
        m.addAction("Ver detalhes e custo em tokens").triggered.connect(lambda: self.show_details(p))
        if p.get("scope") != "synced":
            m.addAction("Atualizar").triggered.connect(lambda: self.update_plugin(p["id"]))
            m.addSeparator()
            u = m.addAction("Confirmar desinstalação" if self.confirm_id == "uninstall:" + p["id"] else "Desinstalar…")
            u.triggered.connect(lambda: self.ask_confirm("uninstall:" + p["id"]))
        m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _discover(self, q):
        inst = {p["id"] for p in self.svc.installed}
        mk = self.market.currentData() or ""
        rows = [a for a in self.svc.available if (not mk or a.get("marketplaceName") == mk)
                and (not q or q in a["name"].lower() or q in (a.get("description") or "").lower())]
        rows.sort(key=lambda a: (-(a.get("installCount") or 0), a["name"]))
        total = len(rows)
        self.sb["discover"].setText("Descobrir")
        age = self.market_age()
        head = QListWidgetItem(f"MARKETPLACE  ·  {len(self.svc.available):,} plugins".replace(",", ".") + (f"  ·  {age}" if age else "")
                               + ("" if q else "  ·  em destaque: os mais instalados"))
        f = head.font(); f.setPointSizeF(8.5); f.setBold(True); head.setFont(f); head.setForeground(Qt.GlobalColor.gray)
        head.setFlags(Qt.ItemFlag.ItemIsEnabled); self.list.addItem(head)
        for a in rows[:60]:
            pid = a["pluginId"]
            row = Row(a); row.clicked.connect(lambda x: None)
            lay = QHBoxLayout(row); lay.setContentsMargins(8, 6, 8, 6); lay.setSpacing(10)
            lay.addWidget(_avatar(a["name"]))
            col = QVBoxLayout(); col.setSpacing(1)
            t = QLabel(a["name"]); t.setObjectName("cardTitle")
            cnt = a.get("installCount")
            s = QLabel(a.get("marketplaceName", "") + (f" · {cnt:,} instalações".replace(",", ".") if cnt else "")); s.setObjectName("cardSub")
            d = QLabel(" ".join((a.get("description") or "").split())[:96]); d.setObjectName("cardSub"); d.setStyleSheet(f"color:{render.SOFT};font-size:10px;")
            for w in (t, s, d): w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            col.addWidget(t); col.addWidget(s); col.addWidget(d); lay.addLayout(col, 1)
            if pid in inst:
                ok = QLabel("Instalado"); ok.setObjectName("cardSub"); lay.addWidget(ok)
            else:
                confirming = self.confirm_id == "install:" + pid
                b = QPushButton("Confirmar" if confirming else "Instalar"); b.setObjectName("run" if confirming else "ghost"); b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _=False, i=pid: self.install_clicked(i)); lay.addWidget(b)
            self._item(row, 78)
        if total > 60:
            e = QListWidgetItem(f"Mostrando 60 de {total}. Use a busca para achar outros."); e.setFlags(Qt.ItemFlag.NoItemFlags); self.list.addItem(e)
        if not rows:
            self._item(EmptyState("vazio-conexoes", "Nada encontrado", "Tente outra palavra.", compact=True), 200)

    def _markets(self):
        self.sb["markets"].setText(f"Marketplaces ({len(self.svc.marketplaces)})")
        for m in self.svc.marketplaces:
            row = QWidget(); row.setObjectName("trow")
            lay = QHBoxLayout(row); lay.setContentsMargins(8, 6, 8, 6); lay.setSpacing(10)
            lay.addWidget(_avatar(m["name"]))
            col = QVBoxLayout(); col.setSpacing(1)
            t = QLabel(m["name"]); t.setObjectName("cardTitle")
            src = m.get("repo") or m.get("url") or m.get("path") or m.get("source", "")
            s = QLabel(f"{m.get('source', '')} · {src}"); s.setObjectName("cardSub")
            col.addWidget(t); col.addWidget(s); lay.addLayout(col, 1)
            x = QPushButton("Remover" if self.confirm_id != "rmmk:" + m["name"] else "Confirmar"); x.setObjectName("ghost"); x.setCursor(Qt.CursorShape.PointingHandCursor)
            x.clicked.connect(lambda _=False, n=m["name"]: self.remove_market(n)); lay.addWidget(x)
            self._item(row)

    # ---- acoes
    def _done(self, what: str):
        def cb(ok, out, err):
            msg = (out or "").strip().splitlines()[-1:] if ok else [("Não deu certo: " + " ".join((err or out or "falhou").split()))[:260]]
            self.loading = False
            self.reload()
            self.status.setText((what + (" · " + msg[0] if msg else "") + ". O chat do pet já usa; reinicie terminais abertos.") if ok else msg[0])
            if ok: self.changed.emit()
        return cb

    def toggle(self, pid: str, on: bool):
        self.status.setText(("Ligando " if on else "Desligando ") + pid + "…")
        self.svc.run(["enable" if on else "disable", pid], self._done(("Ligado: " if on else "Desligado: ") + pid))

    def update_plugin(self, pid: str):
        self.status.setText("Atualizando " + pid + "…"); self.svc.run(["update", pid], self._done("Atualizado: " + pid))

    def ask_confirm(self, key: str):
        if self.confirm_id == key:
            self.confirm_id = None
            kind, _, pid = key.partition(":")
            if kind == "install":
                self.status.setText("Instalando " + pid + "…"); self.svc.run(["install", pid], self._done("Instalado: " + pid))
            elif kind == "uninstall":
                self.status.setText("Desinstalando " + pid + "…"); self.svc.run(["uninstall", pid], self._done("Desinstalado: " + pid))
            elif kind == "rmmk":
                self.status.setText("Removendo " + pid + "…"); self.svc.run(["marketplace", "remove", pid], self._done("Marketplace removido: " + pid))
            return
        self.confirm_id = key; self._timer.start(); 
        kind, _, pid = key.partition(":")
        self.status.setText({"install": "⚠ Plugins rodam código na sua máquina: instale só de fontes que você confia. Clique de novo em Confirmar para instalar ",
                             "uninstall": "Clique de novo para confirmar a desinstalação de ",
                             "rmmk": "Clique de novo para confirmar a remoção de "}[kind] + pid)
        self.populate()

    def install_clicked(self, pid: str):
        self.ask_confirm("install:" + pid)

    def remove_market(self, name: str):
        self.ask_confirm("rmmk:" + name)

    def _drop_confirm(self):
        self.confirm_id = None; self.status.setText(""); self.populate()

    def add_market(self):
        src = self.add_in.text().strip()
        if src:
            self.status.setText("Adicionando " + src + "…"); self.add_in.clear()
            self.svc.run(["marketplace", "add", src], self._done("Marketplace adicionado: " + src))

    def update_markets(self):
        self.status.setText("Atualizando marketplaces…"); self.svc.run(["marketplace", "update"], self._done("Marketplaces atualizados"))

    def show_details(self, p):
        name = p["id"].partition("@")[0] if "id" in p else p.get("name", "")
        self.info.show(); self.info.setPlainText("Carregando detalhes…")
        self.svc.run(["details", name], lambda ok, out, err: self.info.setPlainText(out if ok and out else (err or "sem detalhes")))

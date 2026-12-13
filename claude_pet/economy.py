"""Aba Economia: de onde vem o gasto fixo de tokens e quanto voce consome de verdade."""
import datetime as dt, json, os, pathlib, re, threading, time
from PySide6.QtCore import QObject, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from . import llm, render
from .pluginsui import PluginService
from .ui import Switch

CACHE = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "claude-pet" / "plugin-costs.json"
PROJECTS = pathlib.Path.home() / ".claude" / "projects"
SKILLS = pathlib.Path.home() / ".claude" / "skills"
TOK = re.compile(r"Always-on:\s+~([\d,\.]+)\s*tok")

def tokens_of(chars: int) -> int:
    return int(chars / 3.6)

def fmt(n: float) -> str:
    return f"{int(round(n)):,}".replace(",", ".")

def md_cost(path: pathlib.Path) -> int:
    try:
        return tokens_of(len(path.read_text(encoding="utf-8", errors="replace")))
    except OSError:
        return 0

def loose_skills_cost() -> tuple:
    """Skills soltas em ~/.claude/skills: so o nome e a descricao entram no contexto de toda sessao."""
    n, chars = 0, 0
    if SKILLS.is_dir():
        for d in SKILLS.iterdir():
            f = d / "SKILL.md"
            if not f.exists():
                continue
            n += 1
            head = f.read_text(encoding="utf-8", errors="replace")[:1800]
            m = re.search(r"^description:\s*(.+)$", head, re.M)
            chars += len(d.name) + (len(m.group(1)) if m else 0) + 20
    return n, tokens_of(chars)

def scan_usage(days: int = 7) -> dict:
    """Soma tokens das ultimas conversas (arquivos .jsonl do Claude Code), sem duplicar mensagens."""
    since = time.time() - days * 86400
    per_day: dict = {}; per_proj: dict = {}; seen: set = set()
    for f in PROJECTS.glob("*/*.jsonl"):
        try:
            if f.stat().st_mtime < since:
                continue
            proj = None
            with open(f, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"usage"' not in line or len(line) > 3_000_000:
                        continue
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    m = d.get("message") or {}
                    u = m.get("usage")
                    if d.get("type") != "assistant" or not isinstance(u, dict):
                        continue
                    mid = m.get("id") or d.get("uuid")
                    if mid in seen:
                        continue
                    seen.add(mid)
                    proj = proj or os.path.basename((d.get("cwd") or f.parent.name).rstrip("/")) or f.parent.name
                    ts = d.get("timestamp", "")
                    try:
                        day = dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().date().isoformat()
                    except ValueError:
                        continue
                    a = per_day.setdefault(day, {"new": 0, "cache_w": 0, "cache_r": 0, "out": 0})
                    a["new"] += int(u.get("input_tokens", 0)); a["cache_w"] += int(u.get("cache_creation_input_tokens", 0))
                    a["cache_r"] += int(u.get("cache_read_input_tokens", 0)); a["out"] += int(u.get("output_tokens", 0))
                    per_proj[proj] = per_proj.get(proj, 0) + int(u.get("input_tokens", 0)) + int(u.get("cache_creation_input_tokens", 0)) + int(u.get("output_tokens", 0))
        except OSError:
            continue
    return {"days": per_day, "projects": per_proj}

class Bars(QWidget):
    """Barras por dia: tokens novos (entrada + cache criado) e saida, empilhados. A leitura de cache nao entra (e barata)."""
    def __init__(self):
        super().__init__(); self.setFixedHeight(96); self.data: list = []

    def set_data(self, rows: list):
        self.data = rows; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.data:
            p.setPen(QColor(render.MUTED)); p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Calculando…"); return
        mx = max(max(r[1] + r[2] for r in self.data), 1)
        n = len(self.data); gap = 8; w = (self.width() - gap * (n - 1)) / n; h = self.height() - 22
        p.setPen(Qt.PenStyle.NoPen)
        for i, (label, new, out) in enumerate(self.data):
            x = i * (w + gap)
            hn, ho = h * new / mx, h * out / mx
            p.setBrush(QColor(render.ACCENT)); p.drawRoundedRect(QRectF(x, h - hn - ho, w, hn + ho if hn + ho > 2 else 2), 4, 4)
            if ho > 1:
                p.setBrush(QColor("#6a9bcc")); p.drawRoundedRect(QRectF(x, h - ho, w, ho), 3, 3)
            p.setPen(QColor(render.MUTED)); p.drawText(QRectF(x - 4, h + 4, w + 8, 16), Qt.AlignmentFlag.AlignCenter, label); p.setPen(Qt.PenStyle.NoPen)

class Meter(QWidget):
    """Barra horizontal proporcional ao maior item."""
    def __init__(self, frac: float, color: str):
        super().__init__(); self.frac, self.color = frac, color; self.setFixedHeight(5)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#33322f")); p.drawRoundedRect(self.rect(), 2.5, 2.5)
        p.setBrush(QColor(self.color)); p.drawRoundedRect(QRectF(0, 0, max(self.width() * self.frac, 4), self.height()), 2.5, 2.5)

class EconomyPanel(QScrollArea):
    plugin_changed = Signal()

    def __init__(self, cwd_provider):
        super().__init__()
        self.cwd_provider = cwd_provider
        self.svc = PluginService()
        self.costs: dict = {}         # id -> tokens fixos
        self.usage: dict | None = None
        self.loaded = False
        self.setWidgetResizable(True); self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(f"QScrollArea{{background:{render.BG};border:none;}} QWidget#inner{{background:{render.BG};}}")
        self.inner = QWidget(); self.inner.setObjectName("inner"); self.setWidget(self.inner)
        self.lay = QVBoxLayout(self.inner); self.lay.setContentsMargins(2, 4, 8, 12); self.lay.setSpacing(8)
        self._usage_ready.connect(self._on_usage)

    _usage_ready = Signal(dict)

    # ---- carregamento
    def showEvent(self, e):
        super().showEvent(e)
        if not self.loaded:
            self.loaded = True; self.reload()
        else:
            self._rtk_refresh()

    def reload(self):
        self.render_all()
        try:
            self.costs = json.loads(CACHE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.costs = {}
        threading.Thread(target=lambda: self._usage_ready.emit(scan_usage()), daemon=True).start()
        self.svc.run(["list", "--json"], self._got_list, parse_json=True)

    def _got_list(self, ok, data, err):
        if not ok:
            return
        self.installed = data
        pend = [p for p in data if p["id"] not in self.costs or self.costs.get(p["id"] + "#v") != p.get("version")]
        self._pending = len(pend)
        self.render_all()
        if not pend:
            return
        for p in pend:
            name = p["id"].partition("@")[0]
            self.svc.run(["details", name], lambda ok2, out, err2, p=p: self._got_cost(p, ok2, out))

    def _got_cost(self, p, ok, out):
        m = TOK.search(out or "")
        self.costs[p["id"]] = int(m.group(1).replace(",", "").replace(".", "")) if m else 0
        self.costs[p["id"] + "#v"] = p.get("version")
        self._pending -= 1
        if self._pending <= 0:
            try:
                CACHE.parent.mkdir(parents=True, exist_ok=True); CACHE.write_text(json.dumps(self.costs), encoding="utf-8")
            except OSError:
                pass
        if self._pending <= 0 or self._pending % 4 == 0:
            self.render_all()

    def _on_usage(self, u: dict):
        self.usage = u; self.render_all()

    # ---- desenho
    def _clear(self):
        while self.lay.count():
            it = self.lay.takeAt(0)
            if it.widget(): it.widget().deleteLater()
            elif it.layout():
                while it.layout().count():
                    w = it.layout().takeAt(0).widget()
                    if w: w.deleteLater()

    def _label(self, text, name="cardSub", wrap=True, style=""):
        l = QLabel(text); l.setObjectName(name); l.setWordWrap(wrap)
        if style: l.setStyleSheet(style)
        return l

    def render_all(self):
        self._clear()
        installed = getattr(self, "installed", [])
        plugs = sorted(((p, self.costs.get(p["id"])) for p in installed), key=lambda t: -(t[1] or 0))
        plug_total = sum(c or 0 for p, c in plugs if p.get("enabled"))
        n_skills, skills_tok = loose_skills_cost()
        cwd = pathlib.Path(self.cwd_provider())
        md = next((c for c in [cwd / "CLAUDE.md", cwd.parent / "CLAUDE.md", pathlib.Path.home() / ".claude" / "CLAUDE.md"] if c.exists()), None)
        md_tok = md_cost(md) if md else 0
        total = plug_total + skills_tok + md_tok
        loading = bool(installed) and any(self.costs.get(p["id"]) is None for p in installed)

        # --- resumo primeiro
        self.lay.addWidget(self._label("GASTO FIXO POR SESSÃO", "sect", style=f"color:{render.MUTED};font-size:10px;font-weight:700;letter-spacing:1px;"))
        big = self._label(f"~{fmt(total)} tokens" + ("…" if loading else ""), "cardTitle", False, f"color:{render.TEXT};font-family:'Source Serif 4','Noto Serif',serif;font-size:26px;font-weight:600;")
        self.lay.addWidget(big)
        self.lay.addWidget(self._label("É o que o Claude já carrega antes de você escrever qualquer coisa: descrições de plugins e skills e o CLAUDE.md. Cada chat novo paga isso de novo."))
        top = plugs[0] if plugs and plugs[0][1] else None
        dup = {n for n in [p["id"].partition("@")[0] for p, _ in plugs] if [p["id"].partition("@")[0] for p, _ in plugs].count(n) > 1}
        dup_cost = sum(c or 0 for p, c in plugs if p["id"].partition("@")[0] in dup and p.get("enabled")) // 2 if dup else 0
        if dup and dup_cost > 500:
            self.lay.addWidget(self._tip(f"«{', '.join(sorted(dup))}» está instalado duas vezes e as duas cópias estão ligadas: desligar uma economiza ~{fmt(dup_cost)} tokens por sessão."))
        if top and top[1] and top[0].get("enabled") and total and top[1] / total >= 0.25:
            share = 100 * top[1] / total
            self.lay.addWidget(self._tip(f"Maior vilão: «{top[0]['id'].partition('@')[0]}» pesa ~{fmt(top[1])} tokens ({share:.0f}% do total). "
                                         f"Desligue quando não estiver usando e economize isso em toda sessão."))
        # --- onde esta
        self.lay.addWidget(self._label("ONDE ESTÁ", "sect", style=f"color:{render.MUTED};font-size:10px;font-weight:700;letter-spacing:1px;margin-top:8px;"))
        mx = max([c or 0 for p, c in plugs] + [skills_tok, md_tok, 1])
        names = [p["id"].partition("@")[0] for p, _ in plugs]
        for p, c in plugs:
            if c is None:
                continue
            nm = p["id"].partition("@")[0]
            where = p["id"].partition("@")[2] + ("  ·  duplicado: também instalado em outra origem" if names.count(nm) > 1 else "")
            self.lay.addWidget(self._row(nm, where, c, mx, enabled=p.get("enabled"), pid=p["id"], synced=p.get("scope") == "synced"))
        self.lay.addWidget(self._row(f"Skills soltas ({n_skills})", "~/.claude/skills", skills_tok, mx))
        if md:
            self.lay.addWidget(self._row("CLAUDE.md", str(md).replace(str(pathlib.Path.home()), "~"), md_tok, mx, warn=md_tok > 2000))
        # --- consumo real
        self.lay.addWidget(self._label("CONSUMO REAL · 7 DIAS", "sect", style=f"color:{render.MUTED};font-size:10px;font-weight:700;letter-spacing:1px;margin-top:10px;"))
        self.lay.addWidget(self._usage_block())
        # --- gasto do proprio pet
        self.lay.addWidget(self._label("GASTO DO PRÓPRIO PET", "sect", style=f"color:{render.MUTED};font-size:10px;font-weight:700;letter-spacing:1px;margin-top:10px;"))
        h = llm.totals()
        self.lay.addWidget(self._label(
            (f"{h['calls']} chamada{'s' if h['calls'] != 1 else ''} de apoio · {fmt(h['tokens'])} tokens · US$ {h['cost']:.4f}" if h["calls"] else "Nenhuma chamada até agora: 0 tokens.")
            + "\nO pet só gasta quando você pede (✨ melhorar prompt, mensagem de commit) e essas chamadas rodam sem seus plugins, skills e hooks, bem mais baratas. "
              "Hooks, lista de agentes, conta e este painel são locais e custam zero. O chat e os agentes usam o seu plano como o Claude normal."))
        # --- ferramentas
        self.lay.addWidget(self._label("FERRAMENTAS QUE AJUDAM A ECONOMIZAR", "sect", style=f"color:{render.MUTED};font-size:10px;font-weight:700;letter-spacing:1px;margin-top:10px;"))
        for name, repo, meta, what in TOOLS:
            self.lay.addWidget(self._tool(name, repo, meta, what))
        self.lay.addStretch()

    def _tip(self, text):
        f = QWidget(); f.setStyleSheet("QWidget#tip{background:#3a2f24;border:1px solid #6a4a2e;border-radius:12px;}")
        f.setObjectName("tip"); l = QVBoxLayout(f); l.setContentsMargins(12, 9, 12, 9)
        t = QLabel("💡 " + text if False else text); t.setWordWrap(True); t.setStyleSheet(f"color:{render.SOFT};font-family:Inter;font-size:11px;background:transparent;border:none;")
        l.addWidget(t); return f

    def _row(self, title, sub, tok, mx, enabled=True, pid=None, synced=False, warn=False):
        w = QWidget(); w.setObjectName("trow")
        l = QHBoxLayout(w); l.setContentsMargins(8, 6, 6, 6); l.setSpacing(10)
        col = QVBoxLayout(); col.setSpacing(3)
        top = QHBoxLayout(); t = QLabel(title); t.setObjectName("cardTitle")
        n = QLabel("~" + fmt(tok) + " tok"); n.setStyleSheet(f"color:{('#e5645c' if tok > 10000 else '#e5b94e' if tok > 2000 or warn else render.MUTED)};font-family:Inter;font-size:11px;font-weight:700;")
        top.addWidget(t, 1); top.addWidget(n)
        s = QLabel(sub); s.setObjectName("cardSub")
        color = "#e5645c" if tok > 10000 else "#e5b94e" if tok > 2000 or warn else "#6fbf73"
        col.addLayout(top); col.addWidget(Meter(tok / mx if enabled else 0, color)); col.addWidget(s)
        l.addLayout(col, 1)
        if pid is not None:
            sw = Switch(); sw.setChecked(bool(enabled))
            sw.setToolTip(("Vem da sua conta; dá para desligar aqui e religar quando quiser. " if synced else "") + ("Desligue para economizar tokens" if enabled else "Desligado"))
            sw.toggled.connect(lambda v, i=pid: self._toggle(i, v)); l.addWidget(sw)
        if not enabled:
            w.setStyleSheet("QWidget#trow{opacity:0.5;}"); t.setStyleSheet(f"color:{render.MUTED};")
        return w

    def _toggle(self, pid: str, on: bool):
        self.svc.run(["enable" if on else "disable", pid], lambda ok, out, err: (self.plugin_changed.emit(), self.reload()))

    def _usage_block(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(6)
        if not self.usage:
            l.addWidget(self._label("Calculando o consumo das suas conversas…")); return w
        days = self.usage["days"]; today = dt.date.today()
        rows = []
        for i in range(6, -1, -1):
            d = (today - dt.timedelta(days=i)); a = days.get(d.isoformat(), {"new": 0, "cache_w": 0, "out": 0})
            rows.append((d.strftime("%d/%m"), a["new"] + a["cache_w"], a["out"]))
        bars = Bars(); bars.set_data(rows); l.addWidget(bars)
        new = sum(a["new"] + a["cache_w"] for a in days.values()); out = sum(a["out"] for a in days.values()); cr = sum(a["cache_r"] for a in days.values())
        hit = 100 * cr / max(cr + new, 1)
        l.addWidget(self._label(f"{fmt(new)} tokens novos de entrada e {fmt(out)} de saída em 7 dias. {fmt(cr)} foram lidos do cache, que custa bem menos: "
                                f"{hit:.0f}% das suas leituras vieram do cache."))
        l.addWidget(self._label("■ laranja: entrada nova + cache criado   ■ azul: saída", style=f"color:{render.MUTED};font-size:10px;"))
        for name, tk in sorted(self.usage["projects"].items(), key=lambda kv: -kv[1])[:4]:
            r = QHBoxLayout(); a = QLabel(name); a.setObjectName("cardTitle"); b = QLabel(fmt(tk) + " tok"); b.setObjectName("cardSub")
            r.addWidget(a, 1); r.addWidget(b); ww = QWidget(); ww.setLayout(r); l.addWidget(ww)
        return w

    def _tool(self, name, repo, meta, what):
        w = QWidget(); w.setObjectName("trow"); l = QHBoxLayout(w); l.setContentsMargins(8, 6, 6, 6); l.setSpacing(10)
        col = QVBoxLayout(); col.setSpacing(1)
        t = QLabel(name); t.setObjectName("cardTitle"); m = QLabel(meta); m.setObjectName("cardSub")
        d = QLabel(what); d.setObjectName("cardSub"); d.setWordWrap(True); d.setStyleSheet(f"color:{render.SOFT};font-size:10px;")
        col.addWidget(t); col.addWidget(m); col.addWidget(d); l.addLayout(col, 1)
        b = QPushButton("GitHub ↗"); b.setObjectName("ghost"); b.setCursor(Qt.CursorShape.PointingHandCursor)
        from PySide6.QtCore import QUrl; from PySide6.QtGui import QDesktopServices
        b.clicked.connect(lambda _=False, r=repo: QDesktopServices.openUrl(QUrl("https://github.com/" + r)))
        if name == "RTK":
            side = QVBoxLayout(); side.setSpacing(4); side.addWidget(self._rtk_button()); side.addWidget(b); l.addLayout(side)
        else:
            l.addWidget(b)
        return w

    def _rtk_button(self):
        from . import rtk
        st = rtk.state()
        b = QPushButton({"ativo": "✓ Ativo · ver economia", "sem-hook": "Ligar no Claude…", "ausente": "Instalar…"}[st]); b.setObjectName("ghost" if st == "ativo" else "primary")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: self._rtk_click(rtk.state())); self._rtk_b = b; return b

    def _rtk_refresh(self):
        """Depois de instalar pelo terminal, o botao acompanha o estado real quando voce volta para esta aba."""
        from . import rtk
        b = getattr(self, "_rtk_b", None)
        if b is not None:
            try:
                st = rtk.state(); b.setText({"ativo": "✓ Ativo · ver economia", "sem-hook": "Ligar no Claude…", "ausente": "Instalar…"}[st]); b.setObjectName("ghost" if st == "ativo" else "primary")
                b.style().unpolish(b); b.style().polish(b)
            except RuntimeError:
                self._rtk_b = None

    def _rtk_click(self, st: str):
        from PySide6.QtWidgets import QMessageBox
        from . import rtk
        from .term import open_in_terminal
        if st == "ativo":
            QMessageBox.information(self, "RTK", rtk.gain() or "Ainda sem dados: o RTK conta a economia conforme você usa o Claude."); return
        steps = rtk.install_steps() if st == "ausente" else rtk.init_step()
        what = ("Isto baixa e instala um programa de terceiros (rtk-ai/rtk, licença Apache-2.0) e depois registra um hook no seu Claude Code "
                "(~/.claude/settings.json) que reescreve comandos Bash para encurtar a saída.\n\n" if st == "ausente" else
                "O RTK já está instalado. Isto registra o hook dele no seu Claude Code (~/.claude/settings.json).\n\n")
        box = QMessageBox(self); box.setWindowTitle("Instalar o RTK"); box.setIcon(QMessageBox.Icon.Question)
        box.setText(what + "Vai abrir um terminal e rodar:\n\n  " + "\n  ".join(steps) + "\n\nVocê acompanha tudo por lá (e digita a senha, se pedir).")
        ok = box.addButton("Abrir o terminal e instalar", QMessageBox.ButtonRole.AcceptRole); box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is ok and not open_in_terminal(rtk.terminal_command(steps)):
            QMessageBox.warning(self, "RTK", "Não achei um terminal. Rode no seu terminal:\n\n" + "\n".join(steps))

TOOLS = [
    ("RTK", "rtk-ai/rtk", "89,7 mil ★ · Apache-2.0", "Filtra a saída dos comandos antes de chegar ao Claude. É o que mais corta tokens de ferramenta (relatos de 60 a 90%). Instala um binário e um hook que reescreve os comandos Bash. O pet só instala depois que você confirma, num terminal que você acompanha."),
    ("ccusage", "ryoppippi/ccusage", "19,9 mil ★ · MIT", "Relatórios de tokens e custo por dia, sessão e modelo, lendo os mesmos arquivos do Claude Code. Só leitura."),
    ("claude-code-router", "musistudio/claude-code-router", "38,6 mil ★ · MIT", "Manda passos simples para um modelo mais barato e deixa o caro para o que importa."),
    ("context-mode", "mksglu/context-mode", "38,7 mil ★ · licença própria", "Faz o trabalho pesado em um sandbox e devolve só a resposta, sem lotar o contexto. Leia a licença antes."),
    ("Token Optimizer", "alexgreensh/token-optimizer", "3,3 mil ★ · licença própria", "Audita e comprime camadas do contexto (saída de ferramentas, memória, instruções). Mais novo e com menos uso."),
]

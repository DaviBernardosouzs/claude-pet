"""Markdown -> HTML (subconjunto do Qt) com o visual do Claude no tema escuro."""
import html, re
from markdown_it import MarkdownIt

import json, os, pathlib
from .i18n import t

# ---- temas da interface ----------------------------------------------------------------
# O tema vale desde o import (as folhas de estilo do chat sao montadas com estas constantes) e muda ao reiniciar o pet.
# As cores neutras escritas direto nas folhas de estilo sao trocadas por uma tabela (setStyleSheet e C()).
DEFAULT = dict(BG="#262624", PANEL="#30302e", BORDER="#3d3d3a", TEXT="#faf9f5", SOFT="#c2c0b6", MUTED="#9c9a92", ACCENT="#d97757", CODE_BG="#1f1e1d")
UI_THEMES = {
    "claude":     ("Escuro (padrão)", DEFAULT),
    "claro":      ("Claro", dict(BG="#faf9f5", PANEL="#f0eee6", BORDER="#d9d5c8", TEXT="#1f1e1d", SOFT="#3d3d3a", MUTED="#75736b", ACCENT="#c4532d", CODE_BG="#e9e6db")),
    "meia-noite": ("Meia-noite", dict(BG="#14181f", PANEL="#1c222c", BORDER="#2b3442", TEXT="#eaf0fb", SOFT="#b5c0d4", MUTED="#8190a8", ACCENT="#6ea8fe", CODE_BG="#0f1218")),
    "floresta":   ("Floresta", dict(BG="#171d19", PANEL="#202822", BORDER="#31403a", TEXT="#eef6ef", SOFT="#bccabf", MUTED="#8a9d8f", ACCENT="#7bc47f", CODE_BG="#111612")),
    "rosa":       ("Rosa", dict(BG="#221a20", PANEL="#2d2229", BORDER="#43303c", TEXT="#fbeff4", SOFT="#d4bcc8", MUTED="#a58b99", ACCENT="#f58fb5", CODE_BG="#1a1318")),
    "contraste":  ("Alto contraste", dict(BG="#000000", PANEL="#141414", BORDER="#9a9a9a", TEXT="#ffffff", SOFT="#f2f2f2", MUTED="#cfcfcf", ACCENT="#ffb454", CODE_BG="#0a0a0a")),
    "grafite":    ("Grafite", dict(BG="#1c1d20", PANEL="#26282c", BORDER="#383b41", TEXT="#f1f2f4", SOFT="#c0c3c9", MUTED="#8e929a", ACCENT="#b0b6c0", CODE_BG="#141517")),
}

def _rgb(h): h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
def _mix(a, b, t):
    A, B = _rgb(a), _rgb(b)
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(A, B))

# cor neutra do tema escuro padrao -> como calcular no tema escolhido
_DERIVED = {
    "#2e2d2b": lambda p: _mix(p["BG"], p["PANEL"], .8),   "#2b2a28": lambda p: _mix(p["BG"], p["PANEL"], .5),
    "#33322f": lambda p: _mix(p["PANEL"], p["BORDER"], .25), "#353533": lambda p: _mix(p["PANEL"], p["BORDER"], .4),
    "#3a3936": lambda p: _mix(p["PANEL"], p["BORDER"], .78), "#454340": lambda p: _mix(p["BORDER"], p["MUTED"], .09),
    "#4a4945": lambda p: _mix(p["BORDER"], p["MUTED"], .14), "#57554f": lambda p: _mix(p["BORDER"], p["MUTED"], .27),
    "#5c5b56": lambda p: _mix(p["BORDER"], p["MUTED"], .33),
    "#3a2a24": lambda p: _mix(p["BG"], p["ACCENT"], .11),  "#e8896a": lambda p: _mix(p["ACCENT"], "#ffffff", .12),
    "#3a2f24": lambda p: _mix(p["BG"], "#e5b94e", .1),     "#6a4a2e": lambda p: _mix(p["BG"], "#e5b94e", .36),
}
THEME = "claude"; REMAP: dict = {}

def _ui_theme_name() -> str:
    try:
        base = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config")
        return str(json.loads((base / "claude-pet" / "settings.json").read_text(encoding="utf-8")).get("ui_theme", "claude"))
    except (OSError, ValueError, TypeError):
        return "claude"

def apply_theme(name: str):
    global THEME, REMAP, BG, PANEL, BORDER, TEXT, SOFT, MUTED, ACCENT, CODE_BG
    THEME = name if name in UI_THEMES else "claude"
    p = UI_THEMES[THEME][1]
    BG, PANEL, BORDER, TEXT, SOFT, MUTED, ACCENT, CODE_BG = (p[k] for k in ("BG", "PANEL", "BORDER", "TEXT", "SOFT", "MUTED", "ACCENT", "CODE_BG"))
    REMAP = {}
    if THEME != "claude":
        REMAP = {DEFAULT[k].lower(): p[k] for k in DEFAULT}
        REMAP.update({k: f(p) for k, f in _DERIVED.items()})
        mine = {v.lower() for v in p.values()}           # cor que ja e do tema nao passa de novo pela tabela (colisao de valores)
        REMAP = {k: v for k, v in REMAP.items() if k not in mine or v.lower() == k}

def C(hex_color: str) -> str:
    """Cor neutra do tema padrao -> a do tema atual (para QColor e estilos montados na mao)."""
    return REMAP.get(hex_color.lower(), hex_color)

def remap(css: str) -> str:
    if not REMAP:
        return css
    import re
    return re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: REMAP.get(m.group(0).lower(), m.group(0)), css)

_ORIG: dict = {}

def install_qss_hook():
    """Faz toda folha de estilo escrita no codigo (com as cores do tema padrao) passar pela tabela do tema atual."""
    if _ORIG:
        return
    from PySide6.QtWidgets import QApplication, QWidget
    for cls in (QWidget, QApplication):
        orig = cls.setStyleSheet; _ORIG[cls] = orig
        cls.setStyleSheet = (lambda o: lambda self, css: o(self, remap(css)))(orig)

def _full(name: str) -> dict:
    """Todas as cores do tema, indexadas pela cor equivalente do tema padrao."""
    p = UI_THEMES.get(name, UI_THEMES["claude"])[1]
    out = {DEFAULT[k].lower(): p[k] for k in DEFAULT}
    out.update({k: f(p) for k, f in _DERIVED.items()} if name != "claude" else {k: k for k in _DERIVED})
    return out

def retheme(name: str) -> int:
    """Troca o tema com o app aberto: reescreve as folhas de estilo dos widgets que ja existem e repinta os icones. Devolve quantos widgets mudou."""
    import re
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
    from PySide6.QtWidgets import QAbstractButton, QApplication
    name = name if name in UI_THEMES else "claude"
    if name == THEME:
        return 0
    old, new = _full(THEME), _full(name)
    tr = {old[k].lower(): new[k] for k in old if old[k].lower() != new[k].lower()}
    def conv(css: str) -> str:
        return re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: tr.get(m.group(0).lower(), m.group(0)), css)   # numa passada so: nao troca duas vezes
    apply_theme(name)
    n = 0
    app = QApplication.instance()
    if app is None:
        return 0
    if app.styleSheet():
        _ORIG[QApplication](app, conv(app.styleSheet()))
    for w in app.allWidgets():
        css = w.styleSheet()
        if css:
            _ORIG[type(w).__mro__[[c in _ORIG for c in type(w).__mro__].index(True)]](w, conv(css)); n += 1
        if isinstance(w, QAbstractButton) and not w.icon().isNull():
            sz = w.iconSize(); pm = w.icon().pixmap(sz)
            if pm.isNull():
                continue
            img = pm.toImage(); col = None
            for x in range(0, img.width(), max(1, img.width() // 6)):
                for y in range(0, img.height(), max(1, img.height() // 6)):
                    c = img.pixelColor(x, y)
                    if c.alpha() > 200:
                        col = c.name().lower(); break
                if col:
                    break
            if col and col in tr:
                out = QPixmap(pm); out.fill(Qt.GlobalColor.transparent)
                q = QPainter(out); q.drawPixmap(0, 0, pm); q.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
                q.fillRect(out.rect(), QColor(tr[col])); q.end()
                w.setIcon(QIcon(out))
    return n

apply_theme(_ui_theme_name())
install_qss_hook()

SERIF = "'Source Serif 4','Noto Serif','Tiempos Text','Liberation Serif',serif"
SANS = "'Inter','Inter Variable','Noto Sans',sans-serif"
MONO = "'JetBrains Mono','Noto Sans Mono','DejaVu Sans Mono',monospace"

_md = MarkdownIt("commonmark", {"html": False, "linkify": False, "breaks": False}).enable(["table", "strikethrough"])

def _code_block(m: re.Match) -> str:
    cls, body = m.group(1) or "", m.group(2)
    lang = re.sub(r"^language-", "", cls.strip())
    label = (f'<tr><td style="padding:6px 12px 0 12px;color:{MUTED};font-family:{SANS};font-size:11px">{lang}</td></tr>'
             if lang else "")
    return (f'<table width="100%" cellspacing="0" cellpadding="0" style="margin:6px 0 12px 0;background-color:{CODE_BG};'
            f'border:1px solid {BORDER}">{label}<tr><td style="padding:8px 12px 10px 12px">'
            f'<pre style="margin:0;font-family:{MONO};font-size:12px;color:{TEXT}">{body}</pre></td></tr></table>')

LOGO_BIG = '<img src="spark-big" width="64" height="64">'     # recursos registrados pelo chat (assets/logo)
LOGO_SMALL = '<img src="spark-small" width="14" height="14">'

def md_to_html(text: str) -> str:
    h = _md.render(text)
    h = re.sub(r'<pre><code(?: class="([^"]*)")?>(.*?)</code></pre>', _code_block, h, flags=re.S)
    h = re.sub(r"<code>(.*?)</code>", lambda m: f'<span style="background-color:{PANEL};color:{ACCENT};font-family:{MONO};font-size:12px">&nbsp;{m.group(1)}&nbsp;</span>', h, flags=re.S)
    p = f"margin-top:0;margin-bottom:12px;line-height:150%"
    h = h.replace("<p>", f'<p style="{p}">')
    for lvl, size in ((1, 21), (2, 18), (3, 16), (4, 15)):
        h = h.replace(f"<h{lvl}>", f'<h{lvl} style="margin-top:14px;margin-bottom:8px;font-family:{SERIF};font-size:{size}px;font-weight:600;color:{TEXT}">')
    h = re.sub(r"<(ul|ol)>", r'<\1 style="margin-top:0;margin-bottom:8px;margin-left:4px">', h)
    h = h.replace("<li>", '<li style="margin-top:0;margin-bottom:3px;line-height:148%">')
    h = h.replace("<blockquote>", f'<blockquote style="margin:6px 0 10px 0;padding-left:10px;border-left:3px solid {BORDER};color:{SOFT}">')
    h = h.replace("<a ", f'<a style="color:{ACCENT}" ')
    h = h.replace("<hr />", f'<hr style="background-color:{BORDER};border:none">')
    h = h.replace("<table>", f'<table border="1" cellspacing="0" cellpadding="6" style="margin:6px 0 12px 0;border-color:{BORDER}">')
    h = h.replace("<th", f'<th style="background-color:{PANEL};font-family:{SANS};font-weight:600"')
    return h

def assistant_html(parts) -> str:
    out = []
    if any(k == "text" and t.strip() for k, t in parts):
        out.append(f'<p style="margin:2px 0 6px 0;font-family:{SANS};font-size:11px;font-weight:600;color:{MUTED}">{LOGO_SMALL}&nbsp;Claude</p>')
    for kind, text in parts:
        if kind == "tool":
            out.append(f'<p style="margin:2px 0 8px 0;font-family:{MONO};font-size:11px;color:{MUTED}">'
                       f'<span style="color:{ACCENT}">●</span>&nbsp;{html.escape(text)}</p>')
        elif text.strip():
            out.append(f'<div style="font-family:{SERIF};font-size:14.5px;color:{SOFT}">{md_to_html(text)}</div>')
    return "".join(out)

def user_html(text: str, bubble=None, idx: int = 0) -> str:
    """Mensagem do usuario. Com `bubble` (nome, largura, altura) usa a imagem arredondada que o chat desenha; sem ela, cai numa tabela simples."""
    if bubble:
        name, w, h = bubble
        return (f'<p align="right" style="margin:10px 0 2px 0"><img src="{name}" width="{w}" height="{h}"></p>'
                f'<p align="right" style="margin:0 6px 18px 0;font-family:{SANS};font-size:11px">'
                f'<a style="color:{MUTED};text-decoration:none" href="pet:copyu:{idx}">⧉&nbsp;{t("Copiar")}</a>&nbsp;&nbsp;·&nbsp;&nbsp;'
                f'<a style="color:{MUTED};text-decoration:none" href="pet:edit:{idx}">✎&nbsp;{t("Editar")}</a></p>')
    body = html.escape(text).replace("\n", "<br>")
    return (f'<table align="right" cellspacing="0" cellpadding="0" style="margin:10px 0 18px 0"><tr>'
            f'<td style="background-color:{PANEL};padding:10px 16px 11px 16px;font-family:{SANS};font-size:13.5px;line-height:145%;color:{TEXT}">{body}</td></tr></table>'
            f'<div style="clear:both"></div>')

def conversation_html(messages, status: str = "", busy: bool = False, bubbles=None, undo=None) -> str:
    parts = [f'<body style="background-color:{BG};margin:0">']
    last = len(messages) - 1
    for i, m in enumerate(messages):
        if m["role"] == "user":
            parts.append(user_html(m["text"], (bubbles or {}).get(i), i))
        else:
            parts.append(assistant_html(m["parts"]))
            done = not (busy and i == last)
            if done and any(k == "text" and t.strip() for k, t in m["parts"]):
                parts.append(f'<p style="margin:0 0 22px 0;font-family:{SANS};font-size:11px"><a style="color:{MUTED};text-decoration:none" href="pet:copy:{i}">⧉&nbsp;{t("Copiar resposta")}</a>'
                             + (f'&nbsp;&nbsp;·&nbsp;&nbsp;<a style="color:{MUTED};text-decoration:none" href="pet:undo:{i}">↶&nbsp;{t("Desfazer")} {undo[i]} {t("arquivo(s)")}</a>' if undo and i in undo else "") + '</p>')
    if status:
        parts.append(f'<p style="margin:4px 0;font-family:{SANS};font-size:12px;color:{ACCENT}">{LOGO_SMALL}&nbsp;{html.escape(status)}</p>')
    return "".join(parts) + "</body>"

def welcome_html(resume=None) -> str:
    card = ""
    if resume:
        card = (f'<table align="center" width="86%" cellspacing="0" cellpadding="0" style="margin-top:14px"><tr><td style="background-color:{PANEL};padding:12px 16px">'
                f'<p style="margin:0 0 4px 0;font-family:{SANS};font-size:10px;font-weight:700;color:{MUTED}">{t("ONDE PAROU")} · {html.escape(resume["ago"])}</p>'
                f'<p style="margin:0 0 4px 0;font-family:{SANS};font-size:12px;color:{TEXT}">{t("Você pediu")}: {html.escape(resume["ask"])}</p>'
                + (f'<p style="margin:0 0 6px 0;font-family:{SANS};font-size:12px;color:{SOFT}">{t("O Claude terminou com")}: {html.escape(resume["end"])}</p>' if resume["end"] else "")
                + f'<p style="margin:0;font-family:{SANS};font-size:12px"><a style="color:{ACCENT};text-decoration:none" href="pet:resume">{t("Continuar essa conversa")} →</a></p></td></tr></table>')
    return (f'<div align="center" style="margin-top:36px"><p style="margin:0">{LOGO_BIG}</p>'
            f'<p style="font-family:{SERIF};font-size:21px;color:{TEXT};margin:6px 0">{t("Como posso ajudar?")}</p>'
            f'<p style="font-family:{SANS};font-size:11px;color:{MUTED};margin:0">{t("Enter envia · Shift+Enter quebra linha · Ctrl+Enter roda em segundo plano")}</p>{card}</div>')

def diff_html(text: str, title: str = "") -> str:
    """Diff do git com + em verde e - em vermelho (so o subconjunto de HTML que o Qt entende)."""
    rows = []
    for line in text.splitlines()[:6000]:
        e = html.escape(line) or "&nbsp;"
        if line.startswith("+++") or line.startswith("---") or line.startswith("diff --git") or line.startswith("index "):
            col, w = MUTED, "normal"
        elif line.startswith("@@"):
            col, w = "#6a9bcc", "normal"
        elif line.startswith("+"):
            col, w = "#6fbf73", "normal"
        elif line.startswith("-"):
            col, w = "#e5645c", "normal"
        else:
            col, w = SOFT, "normal"
        rows.append(f'<span style="color:{col}">{e}</span>')
    body = "<br>".join(rows) if rows else f'<span style="color:{MUTED}">Sem diferenças.</span>'
    return (f'<table width="100%" cellspacing="0" cellpadding="0" style="background-color:{CODE_BG};border:1px solid {BORDER}"><tr><td style="padding:8px 10px">'
            f'<span style="font-family:{MONO};font-size:11px">{body}</span></td></tr></table>')

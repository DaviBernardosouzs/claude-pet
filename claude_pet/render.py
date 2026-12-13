"""Markdown -> HTML (subconjunto do Qt) com o visual do Claude no tema escuro."""
import html, re
from markdown_it import MarkdownIt

BG = "#262624"; PANEL = "#30302e"; CODE_BG = "#1f1e1d"; BORDER = "#3d3d3a"
TEXT = "#faf9f5"; SOFT = "#c2c0b6"; MUTED = "#9c9a92"; ACCENT = "#d97757"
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
    p = f"margin-top:0;margin-bottom:10px;line-height:138%"
    h = h.replace("<p>", f'<p style="{p}">')
    for lvl, size in ((1, 21), (2, 18), (3, 16), (4, 15)):
        h = h.replace(f"<h{lvl}>", f'<h{lvl} style="margin-top:14px;margin-bottom:8px;font-family:{SERIF};font-size:{size}px;font-weight:600;color:{TEXT}">')
    h = re.sub(r"<(ul|ol)>", r'<\1 style="margin-top:0;margin-bottom:8px;margin-left:4px">', h)
    h = h.replace("<li>", '<li style="margin-top:0;margin-bottom:0;line-height:135%">')
    h = h.replace("<blockquote>", f'<blockquote style="margin:6px 0 10px 0;padding-left:10px;border-left:3px solid {BORDER};color:{SOFT}">')
    h = h.replace("<a ", f'<a style="color:{ACCENT}" ')
    h = h.replace("<hr />", f'<hr style="background-color:{BORDER};border:none">')
    h = h.replace("<table>", f'<table border="1" cellspacing="0" cellpadding="6" style="margin:6px 0 12px 0;border-color:{BORDER}">')
    h = h.replace("<th", f'<th style="background-color:{PANEL};font-family:{SANS};font-weight:600"')
    return h

def assistant_html(parts) -> str:
    out = []
    for kind, text in parts:
        if kind == "tool":
            out.append(f'<p style="margin:2px 0 8px 0;font-family:{MONO};font-size:11px;color:{MUTED}">'
                       f'<span style="color:{ACCENT}">●</span>&nbsp;{html.escape(text)}</p>')
        elif text.strip():
            out.append(f'<div style="font-family:{SERIF};font-size:14px;color:{SOFT}">{md_to_html(text)}</div>')
    return "".join(out)

def user_html(text: str) -> str:
    body = html.escape(text).replace("\n", "<br>")
    return (f'<table align="right" cellspacing="0" cellpadding="0" style="margin:6px 0 14px 0"><tr>'
            f'<td style="background-color:{PANEL};padding:9px 14px;font-family:{SANS};font-size:13px;color:{TEXT}">{body}</td></tr></table>'
            f'<div style="clear:both"></div>')

def conversation_html(messages, status: str = "", busy: bool = False) -> str:
    parts = [f'<body style="background-color:{BG};margin:0">']
    last = len(messages) - 1
    for i, m in enumerate(messages):
        if m["role"] == "user":
            parts.append(user_html(m["text"]))
        else:
            parts.append(assistant_html(m["parts"]))
            done = not (busy and i == last)
            if done and any(k == "text" and t.strip() for k, t in m["parts"]):
                parts.append(f'<p style="margin:-2px 0 14px 0;font-family:{SANS};font-size:11px"><a style="color:{MUTED};text-decoration:none" href="pet:copy:{i}">⧉&nbsp;Copiar</a></p>')
    if status:
        parts.append(f'<p style="margin:4px 0;font-family:{SANS};font-size:12px;color:{ACCENT}">{LOGO_SMALL}&nbsp;{html.escape(status)}</p>')
    return "".join(parts) + "</body>"

def welcome_html() -> str:
    return (f'<div align="center" style="margin-top:56px"><p style="margin:0">{LOGO_BIG}</p>'
            f'<p style="font-family:{SERIF};font-size:21px;color:{TEXT};margin:6px 0">Como posso ajudar?</p>'
            f'<p style="font-family:{SANS};font-size:11px;color:{MUTED};margin:0">Enter envia · Shift+Enter quebra linha · Ctrl+Enter roda em segundo plano</p></div>')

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

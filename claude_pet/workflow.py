"""Workflow da conversa: transforma a conversa numa linha de passos (o que voce pediu, que ferramentas o Claude usou, como terminou).
Sai como HTML do Qt (para a janela), Mermaid (para colar em docs) e uma pagina HTML autonoma com o diagrama."""
import html, re

def _clean(s: str, n: int) -> str:
    s = re.sub(r"```.*?```", " ", s or "", flags=re.S); s = re.sub(r"[`*_#>]+", "", s); s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"

def build(messages: list) -> list:
    """[{'ask': str, 'tools': [(rotulo, quantas)], 'edits': [arquivos], 'end': str}] um por pedido seu."""
    turns = []
    for m in messages:
        if m["role"] == "user":
            turns.append({"ask": _clean(m["text"], 90), "tools": {}, "edits": [], "end": ""})
        elif turns:
            for kind, text in m["parts"]:
                if kind == "tool":
                    name = text.split(" ", 1)[0].strip("●: ") or "ferramenta"
                    turns[-1]["tools"][name] = turns[-1]["tools"].get(name, 0) + 1
                    if name.lower() in ("edit", "write", "editando", "criando", "multiedit"):
                        f = text.split(" ", 1)[-1].strip()
                        if f and f not in turns[-1]["edits"]:
                            turns[-1]["edits"].append(f)
                elif kind == "text" and text.strip():
                    turns[-1]["end"] = _clean(text, 110)
    for t in turns:
        t["tools"] = sorted(t["tools"].items(), key=lambda kv: -kv[1])
    return turns

def to_qt_html(turns: list, bg="#262624", panel="#30302e", text="#faf9f5", muted="#9c9a92", accent="#d97757") -> str:
    if not turns:
        return f'<p style="color:{muted}">Ainda não há passos nesta conversa.</p>'
    out = [f'<body style="background-color:{bg};color:{text};font-family:Inter">']
    for i, t in enumerate(turns, 1):
        tools = " ".join(f'<span style="background-color:{panel};color:{accent}">&nbsp;{html.escape(n)}{"×" + str(c) if c > 1 else ""}&nbsp;</span>' for n, c in t["tools"]) or f'<span style="color:{muted}">sem ferramentas</span>'
        out.append(f'<p style="margin:10px 0 2px 0"><b style="color:{accent}">{i}.</b> <b>{html.escape(t["ask"])}</b></p>'
                   f'<p style="margin:0 0 2px 18px">{tools}</p>')
        if t["edits"]:
            out.append(f'<p style="margin:0 0 2px 18px;color:{muted}">✎ ' + ", ".join(html.escape(e) for e in t["edits"][:5]) + ("…" if len(t["edits"]) > 5 else "") + "</p>")
        if t["end"]:
            out.append(f'<p style="margin:0 0 8px 18px;color:{muted}">↳ {html.escape(t["end"])}</p>')
    return "".join(out) + "</body>"

def _mm(s: str) -> str:
    return re.sub(r'["\[\]{}()<>|#;]', " ", s).strip()

def to_mermaid(turns: list) -> str:
    lines = ["flowchart TD", "    start([Início])"]
    prev = "start"
    for i, t in enumerate(turns, 1):
        a, e = f"a{i}", f"e{i}"
        tools = ", ".join(f"{n}{'×' + str(c) if c > 1 else ''}" for n, c in t["tools"][:5]) or "sem ferramentas"
        lines.append(f'    {a}["{i}. {_mm(t["ask"])}"]')
        lines.append(f"    {prev} --> {a}")
        lines.append(f'    {e}("{_mm(tools)}")')
        lines.append(f"    {a} --> {e}")
        prev = e
    lines.append("    fim([Fim])"); lines.append(f"    {prev} --> fim")
    return "\n".join(lines) + "\n"

def to_html_page(turns: list, title="Workflow da conversa") -> str:
    """Pagina autonoma (sem internet): cartoes ligados por setas, em SVG simples."""
    W, H, GAP, X = 720, 74, 28, 40
    n = len(turns)
    total = 50 + n * (H + GAP) + 20
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {total}" width="100%" role="img" aria-label="{html.escape(title)}">']
    y = 30
    for i, t in enumerate(turns, 1):
        tools = ", ".join(f"{a}{'×' + str(c) if c > 1 else ''}" for a, c in t["tools"][:5]) or "sem ferramentas"
        parts.append(f'<rect x="{X}" y="{y}" width="{W - 2 * X}" height="{H}" rx="12" fill="#30302e" stroke="#4a4945"/>'
                     f'<text x="{X + 16}" y="{y + 28}" fill="#faf9f5" font-size="15" font-family="Inter,sans-serif" font-weight="600">{i}. {html.escape(t["ask"][:70])}</text>'
                     f'<text x="{X + 16}" y="{y + 52}" fill="#d97757" font-size="13" font-family="monospace">{html.escape(tools[:80])}</text>')
        if i < n:
            parts.append(f'<path d="M{W // 2} {y + H} v{GAP - 8}" stroke="#9c9a92" stroke-width="2" marker-end="url(#ar)"/>')
        y += H + GAP
    parts.insert(1, '<defs><marker id="ar" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8z" fill="#9c9a92"/></marker></defs>')
    parts.append("</svg>")
    return (f'<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<body style="margin:0;background:#262624;color:#faf9f5;font-family:Inter,sans-serif"><main style="max-width:760px;margin:auto;padding:32px 16px"><h1 style="font-size:22px">{html.escape(title)}</h1>{"".join(parts)}</main></body></html>')

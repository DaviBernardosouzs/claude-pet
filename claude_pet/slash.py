"""Menu de '/' na caixa de texto: seus prompts salvos e as skills do Claude Code."""
import json, pathlib, re

from . import tasks

SKILLS = pathlib.Path.home() / ".claude" / "skills"

def _desc(skill_md: pathlib.Path) -> str:
    try:
        head = skill_md.read_text(encoding="utf-8", errors="replace")[:1500]
    except OSError:
        return ""
    m = re.search(r"^description:\s*(.+)$", head, re.M)
    return " ".join(m.group(1).strip().strip("\"'>|").split())[:90] if m else ""

def entries() -> list:
    """[(tipo, nome, texto que entra na caixa, descricao)] - prompts salvos primeiro, depois skills."""
    out = [("prompt", t["label"], t["prompt"], t["prompt"][:90]) for t in tasks.templates()]
    from . import recipes
    out += [("recipe", r["name"], "", f"{len(r['steps'])} passos em sequência") for r in recipes.load()]
    try:
        for d in sorted(SKILLS.iterdir()):
            md = d / "SKILL.md"
            if md.is_file():
                out.append(("skill", d.name, f"/{d.name} ", _desc(md)))
    except OSError:
        pass
    return out

def match(query: str, items: list) -> list:
    """Filtra pelo que vem depois da '/': prefixo primeiro, depois qualquer trecho (sem diferenciar maiusculas)."""
    q = query.lstrip("/").strip().lower()
    if not q:
        return items
    pre = [e for e in items if e[1].lower().startswith(q)]
    mid = [e for e in items if q in e[1].lower() and e not in pre]
    return pre + mid

def save_prompt(name: str, text: str) -> bool:
    """Guarda o texto como prompt reutilizavel (prompts.json, o mesmo dos modelos prontos dos agentes)."""
    name, text = " ".join(name.split())[:60], text.strip()
    if not name or not text:
        return False
    items = [t for t in tasks.templates() if t["label"] != name] + [{"label": name, "prompt": text}]
    try:
        tasks.CONF.mkdir(parents=True, exist_ok=True)
        (tasks.CONF / "prompts.json").write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return True
    except OSError:
        return False

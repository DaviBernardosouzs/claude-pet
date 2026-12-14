"""Receitas: sequencias de passos salvas ('testar, corrigir, revisar'). Cada passo vira um agente que so roda depois do anterior terminar bem."""
import json, os, pathlib

DEFAULTS = [
    {"name": "Testar, corrigir e revisar", "steps": [
        "Rode os testes deste projeto e diga quais falham (ou que tudo passa).",
        "Se algum teste falhou, ache a causa raiz e corrija com a menor mudança possível; rode os testes de novo para confirmar. Se tudo passava, não altere nada.",
        "Revise as mudanças feitas (git diff) e aponte riscos ou o que falta testar. Não altere nada."]},
    {"name": "Preparar para commit", "steps": [
        "Rode o linter e os testes e corrija o que for simples. Não mude comportamento.",
        "Resuma em 5 linhas o que mudou nesta árvore de trabalho e sugira a mensagem de commit."]},
    {"name": "Investigar um erro", "steps": [
        "Investigue este problema sem alterar nada: {texto}. Ache a causa provável e liste os arquivos envolvidos.",
        "Proponha a correção mínima para a causa encontrada e aplique-a. Rode os testes relacionados."]},
]

def _file() -> pathlib.Path:
    return pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet" / "recipes.json"

def load() -> list:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        if isinstance(d, list):
            return [r for r in d if isinstance(r, dict) and r.get("name") and isinstance(r.get("steps"), list) and r["steps"]]
    except (OSError, ValueError):
        pass
    save(DEFAULTS)                                           # primeira vez: grava os exemplos para voce editar
    return list(DEFAULTS)

def save(items: list):
    f = _file()
    try:
        f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError:
        pass

def put(name: str, steps: list) -> bool:
    name, steps = " ".join(name.split())[:60], [" ".join(s.split()) for s in steps if s.strip()]
    if not name or not steps:
        return False
    save([r for r in load() if r["name"] != name] + [{"name": name, "steps": steps}]); return True

def remove(name: str):
    save([r for r in load() if r["name"] != name])

def get(name: str):
    return next((r for r in load() if r["name"] == name), None)

def needs_text(r: dict) -> bool:
    return any("{texto}" in s for s in r["steps"])

def run(recipe: dict, cwd: str, mgr, text: str = "", model: str = "", isolate: bool = False) -> list:
    """Cria os agentes encadeados (cada um depende do anterior; se um falhar, os seguintes sao cancelados). -> lista de Task."""
    out = []; prev = None; n = len(recipe["steps"])
    for i, step in enumerate(recipe["steps"], 1):
        prompt = step.replace("{texto}", text.strip() or "(sem texto)")
        t = mgr.add(prompt, cwd, model=model, title=f"{recipe['name']} · passo {i}/{n}", deps=[prev.id] if prev else [], isolate=isolate)
        out.append(t); prev = t
    return out

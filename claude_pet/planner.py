"""Planejador: voce descreve uma meta grande, o Claude (uma chamada curta) quebra em tarefas encadeadas, voce revisa e so entao elas rodam."""
import json, re

PLAN_PROMPT = ("Você é um planejador de engenharia. Quebre a META abaixo em 2 a 7 tarefas pequenas, concretas e independentes o bastante para um agente de código executar cada uma "
               "sozinho, na pasta do projeto. Responda SOMENTE com JSON válido, sem texto antes ou depois, neste formato:\n"
               '{{"tasks":[{{"title":"verbo + objeto, até 8 palavras","prompt":"instrução completa e autocontida para o agente","after":[],"simple":false}}]}}\n'
               'Regras: "after" lista os números (começando em 1) das tarefas que precisam terminar antes desta. Só encadeie quando houver dependência real; '
               'tarefas independentes podem rodar juntas. "simple" é true só para tarefas de leitura ou mudança trivial (usa um modelo mais barato). '
               "Não inclua tarefas de commit nem de deploy. Escreva em português.\n\nMETA:\n{goal}\n\nCONTEXTO DO PROJETO (decisões já tomadas, se houver):\n{context}")

MAX_TASKS = 7

def parse(text: str) -> list:
    """JSON do modelo -> [{'title','prompt','after':[indices 0-based validos],'simple':bool}]. Levanta ValueError se nao der para ler."""
    raw = (text or "").strip()
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise ValueError("o planejador não devolveu um plano")
    data = json.loads(m.group(0))
    items = data.get("tasks") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError("plano vazio")
    out, newidx = [], {}
    for i, it in enumerate(items[:MAX_TASKS]):
        if not isinstance(it, dict) or not str(it.get("prompt", "")).strip():
            continue                                                       # tarefa sem prompt: descartada; quem dependia dela perde essa dependencia
        raw = it.get("after", []) if isinstance(it.get("after", []), list) else []
        after = sorted({newidx[int(a) - 1] for a in raw if str(a).isdigit() and (int(a) - 1) in newidx})   # so dependencias para tras e validas (sem ciclos)
        newidx[i] = len(out)
        out.append({"title": " ".join(str(it.get("title") or it["prompt"]).split())[:70], "prompt": str(it["prompt"]).strip(), "after": after, "simple": bool(it.get("simple"))})
    if not out:
        raise ValueError("plano vazio")
    return out

def run(plan: list, cwd: str, mgr, chosen: list = None) -> list:
    """Cria os agentes do plano (so os escolhidos), encadeados pelas dependencias. -> lista de Task na ordem do plano."""
    chosen = set(range(len(plan))) if chosen is None else set(chosen)
    made = {}
    for i, step in enumerate(plan):
        if i not in chosen:
            continue
        deps = [made[a].id for a in step["after"] if a in made]
        made[i] = mgr.add(step["prompt"], cwd, model="haiku" if step["simple"] else "", title=step["title"], deps=deps)
    return [made[i] for i in sorted(made)]

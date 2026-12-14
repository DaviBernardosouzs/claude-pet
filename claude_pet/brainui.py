"""Cerebro no pet: linha de comando (`claude-pet brain …`) e as acoes do menu."""
import pathlib

from . import brain as _brain
from .settings import Settings

def open_brain(settings=None) -> _brain.Brain:
    st = settings or Settings.load()
    return _brain.Brain(st.brain_path or None)

def cli(args: list):
    sub = args[0] if args else "status"
    b = open_brain()
    if sub == "export":
        st = b.export_memory()
        print(f"cérebro em {b.root}\n{st['files']} memórias → {st['notes']} notas ({st['new']} novas, {st['updated']} atualizadas, {st['same']} iguais, {st['removed']} removidas)")
        if st["kept"]:
            print(f"{len(st['kept'])} nota(s) editadas à mão ficaram como estão:\n  " + "\n  ".join(st["kept"]))
    elif sub == "search":
        q = " ".join(args[1:])
        hits = b.search(q)
        if not hits:
            print("nada encontrado"); return
        for h in hits:
            print(f"[[{h['name']}]]  {h['summary'][:100]}\n   {h['path']}")
    elif sub == "connect":
        print(b.connect())
    elif sub == "disconnect":
        print(b.disconnect())
    elif sub == "status":
        s = b.status()
        print(f"cérebro: {s['root']}\n  existe: {'sim' if s['exists'] else 'não'} · {s['notes']} notas de memória · {s['sessions']} sessões salvas · conectado ao Claude: {'sim' if s['connected'] else 'não'}")
    else:
        print("uso: claude-pet brain [export | search <texto> | connect | disconnect | status]")

def session_text(messages: list) -> tuple:
    """(titulo, texto curto) de uma conversa do chat, montado no computador (sem gastar tokens)."""
    from . import workflow
    turns = workflow.build(messages)
    if not turns:
        return "", ""
    title = turns[0]["ask"][:70]
    lines = []
    for i, t in enumerate(turns, 1):
        tools = ", ".join(f"{n}{'×' + str(c) if c > 1 else ''}" for n, c in t["tools"][:5])
        lines.append(f"{i}. **{t['ask']}**" + (f" ({tools})" if tools else "") + (f"\n   → {t['end']}" if t["end"] else ""))
        if t["edits"]:
            lines.append("   arquivos: " + ", ".join(t["edits"][:6]))
    return title, "\n".join(lines)

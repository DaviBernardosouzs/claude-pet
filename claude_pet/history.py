"""Le os chats e memorias que o Claude Code ja guardou em ~/.claude/projects (somente leitura)."""
import json, os, pathlib, re, time
from dataclasses import dataclass, field

ROOT = pathlib.Path.home() / ".claude" / "projects"

@dataclass
class Session:
    id: str
    path: pathlib.Path
    title: str
    mtime: float

@dataclass
class Project:
    name: str
    cwd: str
    dir: pathlib.Path
    sessions: list = field(default_factory=list)
    memory: list = field(default_factory=list)   # [(titulo, caminho)]
    latest: float = 0.0

def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""

def _real_user_text(d: dict) -> str:
    """Texto digitado pela pessoa (ignora resultados de ferramenta e mensagens do sistema)."""
    if d.get("type") != "user" or d.get("isSidechain") or d.get("isMeta"):
        return ""
    t = _text_of((d.get("message") or {}).get("content", "")).strip()
    if not t or t.startswith("<") or t.startswith("Caveat:"):
        return ""
    return t

def _scan(path: pathlib.Path):
    cwd, title = "", ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                if i > 400 or (cwd and title):
                    break
                if len(line) > 400_000:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                cwd = cwd or d.get("cwd", "")
                if not title:
                    t = _real_user_text(d)
                    if t:
                        title = " ".join(t.split())[:90]
    except OSError:
        pass
    return cwd, title

def custom_title(path: pathlib.Path) -> str:
    """Nome dado pelo /rename (do Claude Code ou do pet): a ultima linha custom-title, no fim do arquivo."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            f.seek(max(0, size - 262144)); tail = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    title = ""
    for line in tail.splitlines():
        if '"custom-title"' in line:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") == "custom-title" and d.get("customTitle"):
                title = str(d["customTitle"])
    return title

def rename_session(path: pathlib.Path, new_title: str) -> bool:
    """Grava o nome na propria sessao, igual ao /rename: uma linha no fim do arquivo (o Claude Code tambem a le)."""
    new_title = " ".join(new_title.split())[:120]
    if not new_title or not path.is_file():
        return False
    line = json.dumps({"type": "custom-title", "customTitle": new_title, "sessionId": path.stem}, ensure_ascii=False, separators=(",", ":"))
    try:
        with open(path, "ab") as f:
            f.write(("" if _ends_with_newline(path) else "\n").encode() + line.encode("utf-8") + b"\n")
        return True
    except OSError:
        return False

def _ends_with_newline(path: pathlib.Path) -> bool:
    try:
        with open(path, "rb") as f:
            f.seek(-1, 2); return f.read(1) == b"\n"
    except OSError:
        return True

def _memory_title(p: pathlib.Path) -> str:
    try:
        head = p.read_text(encoding="utf-8", errors="replace")[:600]
    except OSError:
        return p.stem
    m = re.search(r"^name:\s*(.+)$", head, re.M)
    return (m.group(1).strip().strip('"') if m else p.stem)

def projects() -> list:
    out = []
    if not ROOT.is_dir():
        return out
    for d in ROOT.iterdir():
        if not d.is_dir():
            continue
        files = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
        mem = sorted((d / "memory").glob("*.md")) if (d / "memory").is_dir() else []
        if not files and not mem:
            continue
        cwd = ""
        sess = []
        for f in files[:40]:
            c, title = _scan(f)
            cwd = cwd or c
            title = custom_title(f) or title
            if title:
                sess.append(Session(f.stem, f, title, f.stat().st_mtime))
        if not cwd:
            continue
        mem_items = [(_memory_title(m), str(m)) for m in mem if m.name != "MEMORY.md"]
        if (d / "memory" / "MEMORY.md").exists():
            mem_items.insert(0, ("Índice (MEMORY.md)", str(d / "memory" / "MEMORY.md")))
        out.append(Project(os.path.basename(cwd.rstrip("/")) or cwd, cwd, d, sess, mem_items,
                           max([s.mtime for s in sess] or [0.0])))
    out.sort(key=lambda p: p.latest, reverse=True)
    return out

def load_messages(path: pathlib.Path, limit: int = 80) -> list:
    """Reconstroi a conversa no formato do chat: [{'role':'user','text'} | {'role':'assistant','parts':[(tipo,texto)]}]."""
    from .hook import describe
    msgs = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if len(line) > 2_000_000:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("isSidechain"):
                    continue
                t = _real_user_text(d)
                if t:
                    msgs.append({"role": "user", "text": t}); continue
                if d.get("type") == "assistant":
                    if not msgs or msgs[-1]["role"] != "assistant":
                        msgs.append({"role": "assistant", "parts": []})
                    parts = msgs[-1]["parts"]
                    for b in (d.get("message") or {}).get("content", []):
                        if not isinstance(b, dict):
                            continue
                        if b.get("type") == "text" and b.get("text", "").strip():
                            parts.append(("text", b["text"]))
                        elif b.get("type") == "tool_use":
                            parts.append(("tool", describe(b.get("name", ""), b.get("input") or {})))
    except OSError:
        pass
    return [m for m in msgs if m["role"] == "user" or m["parts"]][-limit:]

def ago(ts: float) -> str:
    s = max(0, time.time() - ts)
    for n, u in ((86400 * 30, "mês"), (86400 * 7, "sem"), (86400, "d"), (3600, "h"), (60, "min")):
        if s >= n:
            v = int(s // n)
            return f"há {v} {u}" if u not in ("mês",) else f"há {v} {'mês' if v == 1 else 'meses'}"
    return "agora"

def read_memory(path: str) -> str:
    try:
        t = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return re.sub(r"\A---\n.*?\n---\n", "", t, flags=re.S)

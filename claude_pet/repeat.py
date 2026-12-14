"""Detector de repeticao: se voce pede quase a mesma coisa de novo, oferece salvar como prompt. Tudo local e sem gastar tokens."""
import difflib, json, os, pathlib, re, time

def _file() -> pathlib.Path:
    return pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local" / "share") / "claude-pet" / "recent-prompts.json"

THRESHOLD = 0.82          # semelhanca minima (0..1) para contar como "o mesmo pedido"
MIN_LEN = 25              # pedidos curtos ("ok", "continue") nao contam
KEEP_DAYS = 30
OFFER_AT = 3              # na terceira vez, oferece

def norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[`\"'.,;:!?()\[\]{}]", " ", text.lower())).strip()

def _load() -> list:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []

def record(text: str, now: float = None) -> int:
    """Guarda o pedido e devolve quantas vezes (contando esta) algo parecido ja foi pedido nos ultimos 30 dias."""
    t = norm(text); now = now or time.time()
    if len(t) < MIN_LEN or t.startswith("/"):
        return 0
    items = [x for x in _load() if now - x.get("t", 0) < KEEP_DAYS * 86400]
    n = 1 + sum(1 for x in items if difflib.SequenceMatcher(None, t[:400], x.get("n", "")[:400]).ratio() >= THRESHOLD)
    items.append({"t": now, "n": t[:400]})
    try:
        f = _file(); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(items[-300:], ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return n

def suggest_name(text: str) -> str:
    words = re.sub(r"[^\w\s-]", " ", text, flags=re.U).split()
    return " ".join(words[:5]).capitalize() or "Prompt salvo"

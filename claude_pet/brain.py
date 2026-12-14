"""Cerebro nativo do pet: um vault Obsidian local com a memoria do Claude Code em notas pequenas, ligadas e indexadas.

Pensado para gastar poucos tokens: cada nota tem no maximo ~180 palavras e um `summary` de uma linha; o Claude le o indice curto
(`wiki/busca-rapida.md`), abre so a nota que casa e segue os links. Tudo local, sem rede. Notas geradas ficam em `wiki/memoria/` e
`wiki/sessoes/`; o que voce escrever a mao em outras pastas nunca e tocado. Dados pessoais (IPs, e-mails, chaves) saem na exportacao.
"""
import datetime, hashlib, json, os, pathlib, re, unicodedata

from . import secrets_scan

DEFAULT_ROOT = pathlib.Path.home() / "Documentos" / "claude-brain"
SRC = pathlib.Path.home() / ".claude" / "projects"
GEN = "claude-pet"                      # marca nas notas geradas
MANIFEST = ".claude-pet-brain.json"      # hash de cada nota gerada: nota editada a mao nao e sobrescrita
BLOCK_START, BLOCK_END = "<!-- claude-pet:brain:start -->", "<!-- claude-pet:brain:end -->"
MAX_WORDS = 180
TYPES = {"user": ("perfil", "entity"), "feedback": ("regras", "concept"), "project": ("projetos", "entity"), "reference": ("referencias", "concept")}
STOP = set("""a o as os um uma uns umas de do da dos das em no na nos nas por para com sem que e é ou se ao aos à às mas já não sim como mais menos
the of to and in on for is are was with this that it as by be or an at from not you your i me my he she they we""".split())

# ---------------------------------------------------------------- texto
def slug(s: str, n: int = 48) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return (s[:n].rstrip("-")) or "nota"

def plain(s: str) -> str:
    s = re.sub(r"```.*?```", " ", s, flags=re.S); s = re.sub(r"\[\[([^\]|]+)(\|[^\]]+)?\]\]", r"\1", s)
    s = re.sub(r"[`*_#>]+", "", s); return re.sub(r"\s+", " ", s).strip()

def clip(s: str, n: int) -> str:
    s = plain(s)
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"

IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
KEYFILE = re.compile(r"id_(?:ed25519|rsa|ecdsa)[\w-]*")
def redact(text: str) -> str:
    """Tira IPs, e-mails, nomes de chave SSH e segredos conhecidos. O resto do texto fica."""
    out = IP.sub(lambda m: m.group(0) if m.group(0).startswith(("127.", "0.0.0")) else "[ip omitido]", text)
    out = EMAIL.sub("[e-mail omitido]", out); out = KEYFILE.sub("[chave ssh]", out)
    for user in set(re.findall(r"C:\\Users\\([\w.-]+)", out)) | {u for u in (os.environ.get("USER"), os.environ.get("USERNAME")) if u and len(u) > 3}:
        out = re.sub(rf"\b{re.escape(user)}\b", "<usuario>", out)
    for _k, rx in secrets_scan.PATTERNS:
        out = rx.sub(lambda m: "[segredo omitido]", out)
    return out

def relink(text: str, stems: dict) -> str:
    """Os [[links]] da memoria apontam para o nome do arquivo de memoria; no vault a nota tem outro nome. Aponta para ela, ou tira o colchete se nao existir."""
    def sub(m):
        target, alias = m.group(1).strip(), (m.group(2) or "")[1:]
        hit = stems.get(target)
        if hit:
            return f"[[{hit}|{alias or target}]]"
        return alias or target
    return re.sub(r"\[\[([^\]|#]+)(\|[^\]]*)?\]\]", sub, text)

def frontmatter(d: dict) -> str:
    lines = ["---"]
    for k, v in d.items():
        if isinstance(v, list):
            lines.append(f"{k}:"); lines += [f"  - {x}" for x in v]
        else:
            s = str(v)
            lines.append(f"{k}: " + (json.dumps(s, ensure_ascii=False) if re.search(r"[:#\[\]{}]|^\s|\s$|^[-?!&*]", s) else s))
    return "\n".join(lines + ["---", ""])

def parse_front(raw: str) -> tuple:
    m = re.match(r"---\n(.*?)\n---\n?(.*)", raw, re.S)
    if not m:
        return {}, raw
    meta, cur = {}, None
    for line in m.group(1).splitlines():
        if re.match(r"^\s+\S", line) and cur:
            k, _, v = line.strip().partition(":")
            if v.strip():
                meta[k.strip()] = v.strip().strip('"')
        else:
            k, _, v = line.partition(":"); cur = k.strip(); meta[cur] = v.strip().strip('"')
    return meta, m.group(2)

# ---------------------------------------------------------------- memoria do Claude Code
def project_label(dirname: str) -> str:
    n = dirname.strip("-")
    if n == "home" or re.fullmatch(r"home-[^-]+", n):
        return "global"                                         # a pasta pessoal: memoria que vale para tudo
    n = re.sub(r"^home-[^-]+-", "", n)                      # tira o /home/<usuario>
    while True:
        m = re.sub(r"^(Documentos|projetos|Documents|Projects|trabalhos?)-", "", n, flags=re.I)
        if m == n:
            break
        n = m
    return slug(n, 40) or "global"

def memory_files(src: pathlib.Path = SRC) -> list:
    out = []
    for d in sorted(src.glob("*/memory")):
        for f in sorted(d.glob("*.md")):
            if f.name == "MEMORY.md":
                continue
            try:
                raw = f.read_text(encoding="utf-8")
            except OSError:
                continue
            meta, body = parse_front(raw)
            mod = (meta.get("modified") or "")[:10] or datetime.date.fromtimestamp(f.stat().st_mtime).isoformat()
            out.append(dict(project=project_label(d.parent.name), file=f, base=f.stem, name=meta.get("name") or f.stem,
                            description=meta.get("description", ""), kind=meta.get("type") or "project", body=body.strip(), date=mod))
    return out

def chunk(body: str) -> list:
    """Quebra o texto em partes de ate ~180 palavras, preferindo comecar uma parte em «Update …» ou titulo em negrito."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", body) if b.strip()]
    parts, cur, words = [], [], 0
    for b in blocks:
        w = len(b.split())
        starts = bool(re.match(r"^(Update|Atualiza|Fix|Correção)\b", b))
        if cur and (words + w > MAX_WORDS or (starts and words > 40)):
            parts.append("\n\n".join(cur)); cur, words = [], 0
        if w > MAX_WORDS * 1.6:                                  # bloco gigante (lista longa): divide por linhas
            lines, buf, bw = b.splitlines(), [], 0
            for ln in lines:
                lw = len(ln.split())
                if buf and bw + lw > MAX_WORDS:
                    parts.append("\n".join(buf)); buf, bw = [], 0
                buf.append(ln); bw += lw
            if buf:
                cur.append("\n".join(buf)); words += bw
            continue
        cur.append(b); words += w
    if cur:
        parts.append("\n\n".join(cur))
    return parts or [body.strip()]

def title_of(part: str, fallback: str) -> str:
    """Titulo curto de um trecho: o rotulo entre parenteses de um «Update …», ou a primeira frase, em ate ~60 caracteres."""
    first = plain(part.split("\n", 1)[0])
    m = re.match(r"^(?:Update|Atualização)\s*([\d\-/]*)\s*(?:\(([^)]*)\))?:?\s*(.*)$", first, flags=re.I)
    w = re.match(r"^(Why|Por quê|How to apply|Como aplicar)\s*:?\s*(.*)$", first, flags=re.I)
    if w:
        head = "Por quê" if w.group(1).lower() in ("why", "por quê") else "Como aplicar"
        return clip(f"{head}: {w.group(2)}", 60) if w.group(2) else head
    if m:
        date, label, rest = m.groups()
        if label and label.lower() not in ("later", "mais tarde"):
            return clip(f"{label.strip().capitalize()} ({date})" if date else label.strip().capitalize(), 64)
        first = rest or first
    sent = re.split(r"(?<=[a-zà-ú\)])[.!?;:]\s+(?=[A-ZÀ-Ú`\"«(])", first)[0].strip(" -—:")
    if len(sent) > 60:
        cut = sent[:60].rsplit(" ", 1)[0].rstrip(" ,;:(")
        sent = cut + "…"
    return sent if len(sent) > 4 else fallback

# ---------------------------------------------------------------- vault
class Brain:
    def __init__(self, root=None):
        self.root = pathlib.Path(root or DEFAULT_ROOT).expanduser()
        self.wiki = self.root / "wiki"

    # ---- estrutura e configuracao do Obsidian
    def ensure(self):
        for p in (self.wiki / "memoria", self.wiki / "mapas", self.wiki / "sessoes", self.root / ".obsidian"):
            p.mkdir(parents=True, exist_ok=True)
        self._obsidian_config()
        for name, text in (("hot.md", self._hot_seed()),):
            if not (self.wiki / name).exists():
                (self.wiki / name).write_text(text, encoding="utf-8")

    def _hot_seed(self) -> str:
        return frontmatter({"type": "meta", "title": "Contexto recente", "status": "developing", "created": today(), "updated": today(), "tags": ["meta", "hot-cache"]}) + (
            "\n# Contexto recente\n\nComece por [[busca-rapida]]. Abra só a nota que casar: cada uma tem poucas linhas.\n")

    def _obsidian_config(self):
        cfg = self.root / ".obsidian"
        def load(name, default):
            try:
                return json.loads((cfg / name).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return default
        app = load("app.json", {}); app.setdefault("useMarkdownLinks", False); app.setdefault("newLinkFormat", "shortest"); app.setdefault("alwaysUpdateLinks", True)
        (cfg / "app.json").write_text(json.dumps(app, indent=2), encoding="utf-8")
        g = load("graph.json", {})
        g.setdefault("search", ""); g.setdefault("showArrow", True); g.setdefault("showOrphans", False); g.setdefault("hideUnresolved", True)
        g.setdefault("showAttachments", False); g.setdefault("lineSizeMultiplier", 1); g.setdefault("nodeSizeMultiplier", 1.1); g.setdefault("centerStrength", 0.5)
        g.setdefault("repelStrength", 12); g.setdefault("linkStrength", 1); g.setdefault("linkDistance", 180)
        palette = {"path:wiki/memoria/perfil": 0x4FC3F7, "path:wiki/memoria/regras": 0xFFB454, "path:wiki/memoria/projetos": 0x81C784,
                   "path:wiki/memoria/referencias": 0xBA68C8, "path:wiki/sessoes": 0xF06292, "path:wiki/mapas": 0xFFFFFF}
        groups = [x for x in g.get("colorGroups", []) if x.get("query") not in palette]
        groups += [{"query": q, "color": {"a": 1, "rgb": rgb}} for q, rgb in palette.items()]
        g["colorGroups"] = groups
        (cfg / "graph.json").write_text(json.dumps(g, indent=2), encoding="utf-8")
        bm = load("bookmarks.json", {"items": []}); have = {i.get("path") for i in bm.get("items", [])}
        for path, title in (("wiki/busca-rapida.md", "Busca rápida"), ("wiki/hot.md", "Contexto recente")):
            if path not in have:
                bm.setdefault("items", []).append({"type": "file", "path": path, "title": title})
        (cfg / "bookmarks.json").write_text(json.dumps(bm, indent=2), encoding="utf-8")

    # ---- manifesto (nota editada a mao nao e sobrescrita)
    def _manifest(self) -> dict:
        try:
            return json.loads((self.root / MANIFEST).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _write(self, rel: str, text: str, man: dict, stats: dict):
        p = self.root / rel; data = text.encode("utf-8"); h = hashlib.sha256(data).hexdigest()
        if p.exists():
            cur = hashlib.sha256(p.read_bytes()).hexdigest()
            if cur == h:
                stats["same"] += 1; man[rel] = h; return
            if man.get(rel) != cur:                              # alguem editou a mao: nao mexe
                stats["kept"].append(rel); return
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); man[rel] = h          # bytes: no Windows o texto viraria CRLF e a soma nao bateria
        stats["new" if rel not in stats["_seen"] else "updated"] += 1

    # ---- exportacao da memoria
    def export_memory(self, src: pathlib.Path = SRC) -> dict:
        self.ensure(); man = self._manifest()
        stats = {"new": 0, "updated": 0, "same": 0, "kept": [], "files": 0, "notes": 0, "removed": 0, "_seen": set(man)}
        hubs, wanted = [], set()
        files = memory_files(src)
        stems = {}
        for mf in files:
            stems[mf["base"]] = f"{mf['project']}--{slug(mf['base'], 36)}" if mf["project"] != "global" else slug(mf["base"], 44)
        for mf in files:
            kind = mf["kind"] if mf["kind"] in TYPES else "project"; folder, ntype = TYPES[kind]
            parts = chunk(relink(redact(mf["body"]), stems)); stem = f"{mf['project']}--{slug(mf['base'], 36)}" if mf["project"] != "global" else slug(mf["base"], 44)
            hub_name = stem; summary = clip(redact(mf["description"] or mf["name"]), 140)
            names = [hub_name] + [f"{stem}-{i}" for i in range(1, len(parts) + 1)] if len(parts) > 1 else [hub_name]
            tags = ["memoria", kind, mf["project"]]
            if len(parts) == 1:
                body = f"# {clip(mf['name'].replace('-', ' '), 60).capitalize()}\n\n> {summary}\n\n{parts[0]}\n\nMapa: [[mapa-{folder}]] · Projeto: {mf['project']}\n"
                self._write(f"wiki/memoria/{folder}/{hub_name}.md", frontmatter({"type": ntype, "title": title_of(redact(mf["description"] or mf["name"]), mf["name"]), "status": "active", "created": mf["date"], "updated": today(),
                            "summary": summary, "tags": tags, "source": f"memória do Claude ({mf['project']}/{mf['file'].name})", "generated_by": GEN}) + "\n" + body, man, stats)
                wanted.add(f"wiki/memoria/{folder}/{hub_name}.md"); stats["notes"] += 1
            else:
                kids = []
                for i, part in enumerate(parts, 1):
                    nm = f"{stem}-{i}"; t = title_of(part, f"{mf['name']} parte {i}")
                    prev_l = f"[[{stem}-{i - 1}]]" if i > 1 else f"[[{hub_name}]]"; next_l = f" · próxima: [[{stem}-{i + 1}]]" if i < len(parts) else ""
                    body = f"# {t}\n\n{part}\n\nParte {i}/{len(parts)} de [[{hub_name}]] · anterior: {prev_l}{next_l}\n"
                    self._write(f"wiki/memoria/{folder}/{nm}.md", frontmatter({"type": "session" if re.match(r"^Update", part) else ntype, "title": t, "status": "active", "created": mf["date"], "updated": today(),
                                "summary": clip(part, 150), "tags": tags, "source": f"memória do Claude ({mf['project']}/{mf['file'].name})", "generated_by": GEN}) + "\n" + body, man, stats)
                    wanted.add(f"wiki/memoria/{folder}/{nm}.md"); kids.append((nm, t)); stats["notes"] += 1
                hub = f"# {clip(mf['name'].replace('-', ' '), 60).capitalize()}\n\n> {summary}\n\n" + "\n".join(f"{i}. [[{nm}]]: {t}" for i, (nm, t) in enumerate(kids, 1)) + f"\n\nMapa: [[mapa-{folder}]] · Projeto: {mf['project']}\n"
                self._write(f"wiki/memoria/{folder}/{hub_name}.md", frontmatter({"type": ntype, "title": title_of(redact(mf["description"] or mf["name"]), mf["name"]), "status": "active", "created": mf["date"], "updated": today(),
                            "summary": summary, "tags": tags, "source": f"memória do Claude ({mf['project']}/{mf['file'].name})", "generated_by": GEN}) + "\n" + hub, man, stats)
                wanted.add(f"wiki/memoria/{folder}/{hub_name}.md"); stats["notes"] += 1
            hubs.append(dict(kind=kind, folder=folder, name=hub_name, summary=summary, project=mf["project"], tags=tags, parts=len(parts)))
            stats["files"] += 1
        # apaga notas geradas que a memoria nao tem mais (so as que ainda sao as geradas, sem edicao a mao)
        for rel in list(man):
            if rel.startswith("wiki/memoria/") and rel not in wanted:
                p = self.root / rel
                if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == man[rel]:
                    p.unlink(); stats["removed"] += 1
                man.pop(rel, None)
        self._indexes(hubs, man, stats)
        for rel in list(man):                                     # mapas de um tipo que a memoria nao tem mais
            if rel.startswith("wiki/mapas/") and rel not in stats.get("_mapas", set()):
                p = self.root / rel
                if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == man[rel]:
                    p.unlink(); stats["removed"] += 1
                man.pop(rel, None)
        for d in (self.wiki / "memoria").glob("*"):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
        (self.root / MANIFEST).write_text(json.dumps(man, indent=1, sort_keys=True), encoding="utf-8")
        stats.pop("_seen", None); stats.pop("_mapas", None)
        return stats

    def _indexes(self, hubs: list, man: dict, stats: dict):
        by_kind = {}
        for h in hubs:
            by_kind.setdefault(h["kind"], []).append(h)
        labels = {"user": "Sobre você", "feedback": "Regras e preferências", "project": "Projetos", "reference": "Referências"}
        for kind, items in by_kind.items():
            folder = TYPES[kind][0]
            body = f"# {labels.get(kind, kind)}\n\nMapa gerado pelo claude-pet. Uma linha por assunto; abra só o que casar.\n\n" + "\n".join(
                f"- [[wiki/memoria/{folder}/{h['name']}|{h['name']}]] ({h['project']}): {h['summary']}" for h in sorted(items, key=lambda x: (x["project"], x["name"]))) + "\n\nVoltar: [[busca-rapida]]\n"
            stats.setdefault("_mapas", set()).add(f"wiki/mapas/mapa-{folder}.md")
            self._write(f"wiki/mapas/mapa-{folder}.md", frontmatter({"type": "meta", "title": labels.get(kind, kind), "status": "active", "created": today(), "updated": today(), "tags": ["meta", "mapa", kind], "generated_by": GEN}) + "\n" + body, man, stats)
        # busca rapida: palavra-chave -> nota (o Claude le so isto e abre uma nota)
        rows = []
        for h in sorted(hubs, key=lambda x: (x["kind"], x["project"], x["name"])):
            words = [w for w in dict.fromkeys(re.findall(r"[a-zà-ú0-9]{4,}", (h["summary"] + " " + h["name"].replace("-", " ") + " " + h["project"]).lower())) if w not in STOP][:7]
            rows.append(f"| {', '.join(words)} | [[wiki/memoria/{h['folder']}/{h['name']}|{h['name']}]] | {h['kind']} |")
        sess = sorted((self.wiki / "sessoes").glob("*.md"), reverse=True)[:8]
        srows = [f"- [[{p.stem}]]: {clip(parse_front(p.read_text(encoding='utf-8'))[0].get('summary', ''), 90)}" for p in sess]
        text = (frontmatter({"type": "meta", "title": "Busca rápida", "status": "active", "created": today(), "updated": today(), "tags": ["meta", "indice"], "generated_by": GEN}) +
                "\n# Busca rápida\n\nLeia esta tabela, escolha a linha cujas palavras casam e abra **uma** nota. Cada nota tem até ~180 palavras e links para as vizinhas.\n\n"
                "| palavras | nota | tipo |\n|---|---|---|\n" + "\n".join(rows) +
                "\n\n## Mapas\n\n" + " · ".join(f"[[mapa-{TYPES[k][0]}]]" for k in by_kind) + "\n\n## Sessões salvas recentes\n\n" + ("\n".join(srows) or "Nenhuma ainda.") + "\n")
        self._write("wiki/busca-rapida.md", text, man, stats)

    # ---- salvar uma conversa
    def save_session(self, title: str, summary: str, body: str, project: str = "") -> str:
        self.ensure(); man = self._manifest(); stats = {"new": 0, "updated": 0, "same": 0, "kept": [], "_seen": set(man)}
        name = f"{today()}-{slug(title, 44)}"
        text = frontmatter({"type": "session", "title": clip(title, 80), "status": "active", "created": today(), "updated": today(), "summary": clip(redact(summary), 150),
                            "tags": ["sessao"] + ([slug(project)] if project else []), "generated_by": GEN}) + f"\n# {clip(title, 80)}\n\n{redact(body)}\n\nVoltar: [[busca-rapida]]\n"
        self._write(f"wiki/sessoes/{name}.md", text, man, stats)
        (self.root / MANIFEST).write_text(json.dumps(man, indent=1, sort_keys=True), encoding="utf-8")
        hubs = self._existing_hubs()
        self._indexes(hubs, man, {"new": 0, "updated": 0, "same": 0, "kept": [], "_seen": set(man)})
        (self.root / MANIFEST).write_text(json.dumps(man, indent=1, sort_keys=True), encoding="utf-8")
        return name

    def _existing_hubs(self) -> list:
        out = []
        for p in sorted((self.wiki / "memoria").glob("*/*.md")):
            meta, _ = parse_front(p.read_text(encoding="utf-8"))
            base = re.sub(r"-\d+$", "", p.stem)
            if base != p.stem and meta.get("generated_by") == GEN and (p.parent / (base + ".md")).exists():
                continue                                          # parte de uma nota maior: so o hub entra no indice
            tags = [t.strip("- ") for t in re.findall(r"^\s+-\s*(.+)$", p.read_text(encoding="utf-8").split("---")[1], re.M)]
            kind = next((t for t in tags if t in TYPES), "project")
            out.append(dict(kind=kind, folder=p.parent.name, name=p.stem, summary=meta.get("summary", ""), project=tags[-1] if tags else "", tags=tags, parts=1))
        return out

    # ---- busca local (sem tokens)
    def search(self, query: str, limit: int = 5) -> list:
        terms = [w for w in re.findall(r"[a-zà-ú0-9]{3,}", query.lower()) if w not in STOP]
        if not terms:
            return []
        res = []
        for p in self.wiki.rglob("*.md"):
            if "mapas" in p.parts or p.name in ("busca-rapida.md",):
                continue
            try:
                raw = p.read_text(encoding="utf-8")
            except OSError:
                continue
            meta, body = parse_front(raw); low = (meta.get("title", "") + " " + meta.get("summary", "") + " " + p.stem).lower()
            score = sum(3 * (t in low) for t in terms) + sum(min(body.lower().count(t), 3) for t in terms)
            if score:
                res.append((score, p, meta, body))
        res.sort(key=lambda x: -x[0])
        out = []
        for score, p, meta, body in res[:limit]:
            low = body.lower(); i = min((low.find(t) for t in terms if t in low), default=0)
            out.append(dict(name=p.stem, title=meta.get("title", p.stem), summary=meta.get("summary", ""), path=str(p.relative_to(self.root)), snippet=clip(body[max(0, i - 40):i + 260], 300), score=score))
        return out

    # ---- conectar ao Claude Code (um bloco no ~/.claude/CLAUDE.md, com backup)
    def block(self) -> str:
        return (f"{BLOCK_START}\n## Cérebro (claude-pet)\n"
                f"Vault local: `{self.root}`. Antes de buscar contexto de um projeto ou do usuário, leia `wiki/busca-rapida.md` (tabela curta) e abra **só uma** nota que case: "
                "cada nota tem poucas linhas e links para as vizinhas. Não leia a pasta inteira. Para guardar algo durável, use no pet: botão direito > Cérebro > Salvar esta conversa.\n"
                f"{BLOCK_END}\n")

    def connect(self, claude_md: pathlib.Path = None) -> str:
        p = claude_md or pathlib.Path.home() / ".claude" / "CLAUDE.md"
        cur = p.read_text(encoding="utf-8") if p.exists() else ""
        new = re.sub(re.escape(BLOCK_START) + r".*?" + re.escape(BLOCK_END) + r"\n?", "", cur, flags=re.S).rstrip("\n")
        new = (new + "\n\n" if new else "") + self.block()
        if new == cur:
            return "já estava conectado"
        if p.exists():
            bak = p.with_name(p.name + ".bak-claude-pet")
            if not bak.exists():
                bak.write_text(cur, encoding="utf-8")
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(new, encoding="utf-8")
        return f"conectado em {p}"

    @staticmethod
    def disconnect(claude_md: pathlib.Path = None) -> str:
        p = claude_md or pathlib.Path.home() / ".claude" / "CLAUDE.md"
        if not p.exists():
            return "nada a desconectar"
        cur = p.read_text(encoding="utf-8")
        new = re.sub(r"\n*" + re.escape(BLOCK_START) + r".*?" + re.escape(BLOCK_END) + r"\n?", "\n", cur, flags=re.S).strip("\n")
        if new == cur.strip("\n"):
            return "não estava conectado"
        p.write_text(new + "\n" if new else "", encoding="utf-8")
        return "desconectado"

    def connected(self, claude_md: pathlib.Path = None) -> bool:
        p = claude_md or pathlib.Path.home() / ".claude" / "CLAUDE.md"
        try:
            return BLOCK_START in p.read_text(encoding="utf-8")
        except OSError:
            return False

    def status(self) -> dict:
        n = len(list((self.wiki / "memoria").rglob("*.md"))) if (self.wiki / "memoria").exists() else 0
        return {"root": str(self.root), "exists": self.root.exists(), "notes": n, "sessions": len(list((self.wiki / "sessoes").glob("*.md"))) if (self.wiki / "sessoes").exists() else 0, "connected": self.connected()}

def today() -> str:
    return datetime.date.today().isoformat()

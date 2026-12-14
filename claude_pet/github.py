"""GitHub pelo `gh` (a sua conta ja logada nele): reconhecer issue/PR colados, listar PRs esperando revisao e abrir PR do trabalho de um agente."""
import json, re, shutil, subprocess

REF = re.compile(r"https?://github\.com/([\w.-]+)/([\w.-]+)/(issues|pull)/(\d+)")

def parse_ref(text: str):
    """Link de issue ou PR -> {'repo','kind','number','url'} (kind: 'issue'|'pr'); None se nao for."""
    m = REF.search(text or "")
    if not m:
        return None
    return {"repo": f"{m.group(1)}/{m.group(2)}", "kind": "issue" if m.group(3) == "issues" else "pr", "number": int(m.group(4)), "url": m.group(0)}

def available() -> bool:
    return shutil.which("gh") is not None

def authed() -> bool:
    if not available():
        return False
    try:
        return subprocess.run(["gh", "auth", "status"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False

def attachment(ref: dict) -> tuple:
    """(kind, ref, label, sub) para o anexo do chat."""
    what = "a issue" if ref["kind"] == "issue" else "o pull request"
    cmd = f"gh issue view {ref['number']} -R {ref['repo']} --comments" if ref["kind"] == "issue" else f"gh pr view {ref['number']} -R {ref['repo']} --comments && gh pr diff {ref['number']} -R {ref['repo']}"
    return (ref["kind"], f"{what} {ref['url']} (leia com `{cmd}`)", f"{ref['repo']}#{ref['number']}", f"GitHub · {'issue' if ref['kind'] == 'issue' else 'pull request'}")

def resolve_prompt(ref: dict) -> str:
    return (f"Resolva a issue {ref['url']}. Leia-a com `gh issue view {ref['number']} -R {ref['repo']} --comments`, entenda o pedido, localize o código envolvido, "
            "implemente a solução com a menor mudança possível e rode os testes relacionados. Não faça push, não comente na issue e não abra PR: só deixe o trabalho pronto "
            "para eu revisar. No fim, resuma o que mudou e cite a issue.")

def review_prompt(ref: dict) -> str:
    return (f"Revise o pull request {ref['url']}. Leia com `gh pr view {ref['number']} -R {ref['repo']} --comments` e `gh pr diff {ref['number']} -R {ref['repo']}`. "
            "Aponte bugs, riscos, testes que faltam e mudanças fora do escopo, por arquivo, do mais grave ao menos grave. NÃO comente nem aprove no GitHub: só me dê o parecer aqui.")

def remote_matches(cwd: str, repo: str) -> bool:
    """A pasta e um clone desse repositorio? (olha o remote origin)"""
    try:
        out = subprocess.run(["git", "-C", cwd, "remote", "get-url", "origin"], capture_output=True, text=True, timeout=10).stdout.strip().lower()
    except (OSError, subprocess.SubprocessError):
        return False
    return repo.lower() in out.replace(":", "/").replace(".git", "")

def parse_reviews(raw: str) -> list:
    try:
        rows = json.loads(raw) if (raw or "").strip() else []
    except ValueError:
        return []
    return [{"title": x.get("title", ""), "url": x.get("url", ""), "repo": (x.get("repository") or {}).get("nameWithOwner", ""), "number": x.get("number", 0), "updated": x.get("updatedAt", "")} for x in rows if isinstance(x, dict)]

REVIEW_ARGS = ["search", "prs", "--review-requested=@me", "--state=open", "--limit", "15", "--json", "title,url,repository,number,updatedAt"]

def pending_reviews() -> list:
    """PRs abertos esperando a SUA revisao: [{'title','url','repo','number','updated'}]. Lista vazia se o gh falhar."""
    try:
        r = subprocess.run(["gh", "search", "prs", "--review-requested=@me", "--state=open", "--limit", "15", "--json", "title,url,repository,number,updatedAt"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        rows = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    return [{"title": x.get("title", ""), "url": x.get("url", ""), "repo": (x.get("repository") or {}).get("nameWithOwner", ""), "number": x.get("number", 0), "updated": x.get("updatedAt", "")} for x in rows]

def pr_create(cwd: str, branch: str, title: str, body: str) -> tuple:
    """Empurra a branch e abre o PR. -> (ok, url ou erro). So chamado depois do Sim do usuario."""
    p = subprocess.run(["git", "-C", cwd, "push", "-u", "origin", branch], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if p.returncode:
        return False, ("push falhou: " + (p.stderr or p.stdout).strip().splitlines()[-1])[:300] if (p.stderr or p.stdout).strip() else "push falhou"
    r = subprocess.run(["gh", "pr", "create", "--head", branch, "--title", title, "--body", body], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    out = (r.stdout or "").strip().splitlines()
    if r.returncode or not out:
        return False, ("gh pr create falhou: " + (r.stderr or "").strip().splitlines()[-1])[:300] if (r.stderr or "").strip() else "gh pr create falhou"
    return True, out[-1]

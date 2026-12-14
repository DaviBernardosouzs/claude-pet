"""Git para o resultado dos agentes: foto da arvore de trabalho antes e depois, lista de mudancas e commit seguro.

A foto usa um indice temporario (GIT_INDEX_FILE): nao mexe no seu indice, nao cria commits e respeita o .gitignore.
"""
import fnmatch, os, subprocess, tempfile

SENSITIVE = (".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "*.kdbx", "credentials*", "*secret*", ".npmrc", ".git-credentials")
SENSITIVE_DIRS = ("secrets/", ".ssh/", ".aws/", ".gnupg/")

def git(cwd, *args, env=None, timeout=20):
    e = dict(os.environ); e.update(env or {}); e["GIT_TERMINAL_PROMPT"] = "0"; e["LC_ALL"] = "C"
    try:
        r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=e)
        return r.returncode, r.stdout, r.stderr
    except (OSError, subprocess.SubprocessError) as ex:
        return 1, "", str(ex)

def toplevel(cwd: str) -> str:
    rc, out, _ = git(cwd, "rev-parse", "--show-toplevel")
    return out.strip() if rc == 0 else ""

def snapshot(cwd: str) -> str:
    """Hash da arvore de trabalho inteira (inclui arquivos novos) ou '' se nao for repositorio git."""
    top = toplevel(cwd)
    if not top:
        return ""
    fd, tmp = tempfile.mkstemp(prefix="claude-pet-index-"); os.close(fd); os.unlink(tmp)
    try:
        env = {"GIT_INDEX_FILE": tmp}
        if git(top, "add", "-A", env=env, timeout=40)[0] != 0:
            return ""
        rc, out, _ = git(top, "write-tree", env=env)
        return out.strip() if rc == 0 else ""
    finally:
        try: os.unlink(tmp)
        except OSError: pass

def is_sensitive(path: str) -> bool:
    p = path.replace("\\", "/")
    if any(("/" + p).find("/" + d) >= 0 for d in SENSITIVE_DIRS):
        return True
    name = p.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(name.lower(), pat) for pat in SENSITIVE)

def changes(cwd: str, before: str, after: str) -> list:
    """[{'path','status','add','del','sensitive'}] do que mudou entre as duas fotos."""
    if not before or not after or before == after:
        return []
    top = toplevel(cwd)
    rc, ns, _ = git(top, "diff", "--no-renames", "--name-status", before, after)
    rc2, nu, _ = git(top, "diff", "--no-renames", "--numstat", before, after)
    if rc or rc2:
        return []
    stat = {}
    for line in nu.splitlines():
        a, d, path = (line.split("\t", 2) + ["", "", ""])[:3]
        stat[path] = (int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0)
    out = []
    for line in ns.splitlines():
        st, _, path = line.partition("\t")
        a, d = stat.get(path, (0, 0))
        out.append({"path": path, "status": st[:1], "add": a, "del": d, "sensitive": is_sensitive(path)})
    return sorted(out, key=lambda c: c["path"])

def diff_text(cwd: str, before: str, after: str, path: str = "", limit: int = 400_000) -> str:
    top = toplevel(cwd)
    args = ["diff", "--no-renames", "--no-color", before, after] + (["--", path] if path else [])
    rc, out, err = git(top, *args, timeout=30)
    if rc:
        return err.strip()
    return out if len(out) <= limit else out[:limit] + "\n… (diff cortado)"

def current_branch(cwd: str) -> str:
    rc, out, _ = git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
    return out.strip() if rc == 0 else ""

def worktree_add(top: str, path: str, branch: str):
    """Copia de trabalho isolada (nova branch a partir do HEAD) para um agente nao pisar nos outros. -> (ok, texto)"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rc, out, err = git(top, "worktree", "add", "-b", branch, path, "HEAD", timeout=60)
    return rc == 0, (err or out).strip()[:300]

def worktree_remove(top: str, path: str, branch: str):
    git(top, "worktree", "remove", "--force", path, timeout=60)
    git(top, "worktree", "prune")
    git(top, "branch", "-D", branch)

def uncommitted(cwd: str) -> list:
    """Caminhos alterados e ainda nao commitados (inclui arquivos novos)."""
    rc, out, _ = git(cwd, "status", "--porcelain", "-uall")
    return [line[3:].strip().strip('"') for line in out.splitlines() if rc == 0 and len(line) > 3]

def merge(top: str, branch: str, message: str):
    """Mescla a branch do agente na branch atual. Se der conflito, desfaz tudo e nao deixa nada pela metade. -> (ok, texto)"""
    rc, out, err = git(top, "merge", "--no-ff", "-m", message, branch, timeout=60)
    if rc == 0:
        return True, current_branch(top)
    git(top, "merge", "--abort")
    return False, ("conflito ao mesclar" if "CONFLICT" in out + err else (err or out).strip().splitlines()[-1] if (err or out).strip() else "falhou")[:300]

def _blob(top: str, tree: str, path: str) -> str:
    rc, out, _ = git(top, "rev-parse", "--verify", "-q", f"{tree}:{path}")
    return out.strip() if rc == 0 else ""

def _current_blob(top: str, path: str) -> str:
    full = os.path.join(top, path)
    if not os.path.isfile(full):
        return ""
    rc, out, _ = git(top, "hash-object", "--", path)
    return out.strip() if rc == 0 else ""

def undo_plan(cwd: str, before: str, after: str, changes: list) -> tuple:
    """Para desfazer o que um agente fez: -> (reverter, conflitos). So reverte o arquivo se ele ainda esta exatamente como o agente o deixou;
    se voce mexeu depois, vai para os conflitos e nao e tocado."""
    top = toplevel(cwd); todo, skipped = [], []
    for c in changes:
        p = c["path"]
        if is_sensitive(p):
            skipped.append((p, "arquivo sensível: o pet não mexe")); continue
        b, a, now = _blob(top, before, p), _blob(top, after, p), _current_blob(top, p)
        if now != a:
            skipped.append((p, "você alterou depois do agente")); continue
        todo.append((p, b))
    return todo, skipped

def undo_apply(cwd: str, todo: list) -> tuple:
    """Restaura cada arquivo ao estado de antes do agente (ou apaga o que ele criou). -> (ok, quantos, erro)"""
    top = toplevel(cwd); n = 0
    for p, blob in todo:
        full = os.path.join(top, p)
        try:
            if blob:
                rc, out, err = git(top, "cat-file", "blob", blob)
                if rc: return False, n, err.strip()[:200]
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8", newline="") as f:
                    f.write(out)
            elif os.path.isfile(full):
                os.unlink(full)
            n += 1
        except OSError as e:
            return False, n, str(e)[:200]
    return True, n, ""

def commit(cwd: str, paths: list, message: str):
    """Commita SO esses caminhos (o que o agente mudou), sem tocar no resto do que voce ja tinha alterado. -> (ok, texto)"""
    top = toplevel(cwd)
    safe = [p for p in paths if not is_sensitive(p)]
    if not safe:
        return False, "nenhum arquivo seguro para commitar"
    rc, out, err = git(top, "add", "-A", "--", *safe)
    if rc:
        return False, (err or out).strip()[:300]
    rc, out, err = git(top, "commit", "-m", message, "--", *safe)
    if rc:
        return False, (err or out).strip().splitlines()[-1][:300] if (err or out).strip() else "falhou"
    rc, sha, _ = git(top, "rev-parse", "--short", "HEAD")
    return True, sha.strip()

import subprocess
import pytest
from claude_pet import gitutil as g

def sh(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True)

@pytest.fixture
def repo(tmp_path):
    sh(tmp_path, "init", "-q", "-b", "main"); sh(tmp_path, "config", "user.name", "T"); sh(tmp_path, "config", "user.email", "t@t.test")
    (tmp_path / "a.txt").write_text("um\n"); (tmp_path / "pre.txt").write_text("base\n")
    sh(tmp_path, "add", "-A"); sh(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path

def test_snapshot_not_a_repo(tmp_path):
    assert g.snapshot(str(tmp_path)) == ""

def test_snapshot_does_not_touch_real_index(repo):
    (repo / "novo.txt").write_text("x")
    g.snapshot(str(repo))
    out = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True).stdout
    assert "?? novo.txt" in out                       # continua nao rastreado: o indice real nao foi alterado

def test_changes_between_snapshots_ignore_preexisting_dirty_files(repo):
    (repo / "pre.txt").write_text("base\nsujo antes do agente\n")      # voce ja tinha alterado isto
    before = g.snapshot(str(repo))
    (repo / "a.txt").write_text("um\ndois\n"); (repo / "novo.py").write_text("print(1)\n"); (repo / "pre.txt").write_text("base\nsujo antes do agente\n")
    after = g.snapshot(str(repo))
    ch = {c["path"]: c for c in g.changes(str(repo), before, after)}
    assert set(ch) == {"a.txt", "novo.py"}             # pre.txt nao entra: nao foi o agente
    assert ch["a.txt"]["status"] == "M" and ch["a.txt"]["add"] == 1 and ch["novo.py"]["status"] == "A"

def test_no_changes(repo):
    a = g.snapshot(str(repo)); assert g.changes(str(repo), a, g.snapshot(str(repo))) == []

def test_diff_text(repo):
    before = g.snapshot(str(repo)); (repo / "a.txt").write_text("um\ndois\n"); after = g.snapshot(str(repo))
    assert "+dois" in g.diff_text(str(repo), before, after)

def test_sensitive_files():
    for p in (".env", "config/.env.local", "chave.pem", "secrets/mlkem.json", "id_rsa", "meu_secret.txt", "a/.ssh/config"):
        assert g.is_sensitive(p), p
    for p in ("src/app.py", "README.md", "environment.ts"):
        assert not g.is_sensitive(p), p

def test_commit_only_agent_files_and_skips_secrets(repo):
    (repo / "pre.txt").write_text("base\nsujo antes\n")
    before = g.snapshot(str(repo))
    (repo / "a.txt").write_text("um\ndois\n"); (repo / ".env").write_text("TOKEN=abc\n")
    after = g.snapshot(str(repo))
    paths = [c["path"] for c in g.changes(str(repo), before, after)]
    assert ".env" in paths
    ok, sha = g.commit(str(repo), paths, "feat: teste")
    assert ok and sha
    files = subprocess.run(["git", "-C", str(repo), "show", "--name-only", "--format=", "HEAD"], capture_output=True, text=True).stdout.split()
    assert files == ["a.txt"]                                           # nem .env, nem pre.txt
    st = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True).stdout
    assert " M pre.txt" in st and "?? .env" in st                       # o que nao era do agente continua como estava

def test_commit_refuses_when_only_secrets(repo):
    ok, msg = g.commit(str(repo), [".env"], "x")
    assert not ok

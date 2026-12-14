import hashlib, io, json, subprocess

import pytest

from claude_pet import drafts, extras, mood, recommended, report, spend, updater


# ---- humor
def test_mood_states():
    t = [0.0]; m = mood.Mood(now=lambda: t[0])
    assert m.idle_anim() == "idle"
    for _ in range(3): m.event("fail")
    assert m.state() == "sad" and m.idle_anim() == "error"
    t[0] += mood.SAD_S + 1; assert m.state() == "normal"
    m.event("ok"); m.event("ok"); assert m.state() == "happy"
    t[0] += mood.TIRED_S + mood.HAPPY_S; assert m.state() == "tired" and "pausa" in m.tired_message() and m.tired_message() is None

def test_greeting_by_hour():
    assert mood.greeting(8) == "Bom dia!" and mood.greeting(15) == "Boa tarde!" and mood.greeting(22) == "Boa noite!"


# ---- gasto
def test_spend_alerts_once_per_day(tmp_path, monkeypatch):
    monkeypatch.setattr(spend, "PATH", tmp_path / "spend.json")
    tr = spend.Tracker()
    assert tr.poll(1.0, 0.5, 5)[1] is False
    total, warn = tr.poll(4.0, 2.5, 5); assert total == pytest.approx(6.5) and warn is True
    assert tr.poll(4.5, 2.5, 5)[1] is False           # ja avisou hoje
    assert tr.poll(9.0, 2.5, 0)[1] is False           # limite 0 = desligado


# ---- atualizacao
def test_version_compare_and_sums():
    assert updater.newer("v1.1.0", "0.1.0") and not updater.newer("v0.1.0", "0.1.0") and updater.newer("v0.10.0", "0.9.9")
    assert updater.expected_sum("abc123  claude-pet-1.1-linux.tar.gz\nff  other", "claude-pet-1.1-linux.tar.gz") == "abc123"

class _Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False

def test_download_verifies_sha256(tmp_path):
    data = b"pacote"; name = "claude-pet-1.1-linux.tar.gz"
    good = hashlib.sha256(data).hexdigest()
    def opener_for(sums):
        def op(req, timeout=0):
            return _Resp(sums.encode() if req.full_url.endswith("SUMS") else data)
        return op
    info = {"package": name, "package_url": "https://x/pkg", "sums_url": "https://x/SUMS"}
    path, ok, _ = updater.download(info, tmp_path, opener_for(f"{good}  {name}\n")); assert ok and path.read_bytes() == data
    path, ok, msg = updater.download(info, tmp_path, opener_for(f"{'0' * 64}  {name}\n")); assert not ok and not path.exists() and "não bate" in msg
    path, ok, msg = updater.download(info, tmp_path, opener_for("")); assert not ok


# ---- relatorio
def test_report_scrubs_home_and_user(monkeypatch):
    import pathlib
    home = str(pathlib.Path.home())
    assert home not in report.scrub(f"erro em {home}/projeto/a.py") and "~/projeto/a.py" in report.scrub(f"erro em {home}/projeto/a.py")
    assert report.issue_url("x").startswith(report.ISSUES)


# ---- rascunho
def test_drafts_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(drafts, "PATH", tmp_path / "d.json")
    drafts.save("/p", "oi"); assert drafts.load("/p") == "oi" and drafts.load("/outro") == ""
    drafts.save("/p", "  "); assert drafts.load("/p") == ""


# ---- projeto novo e git
def test_create_project_from_template(tmp_path):
    path, prompt = extras.create_project(str(tmp_path), "Meu App", "Python")
    assert path.endswith("meu-app") and (tmp_path / "meu-app" / "main.py").exists() and (tmp_path / "meu-app" / ".git").exists() and "Python" in prompt
    with pytest.raises(FileExistsError):
        extras.create_project(str(tmp_path), "Meu App", "Python")

def test_changed_paths_skip_sensitive(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.py").write_text("x"); (tmp_path / ".env").write_text("SEGREDO=1"); (tmp_path / "id_rsa").write_text("k")
    got = extras.changed_paths(str(tmp_path))
    assert "a.py" in got and ".env" not in got and "id_rsa" not in got


# ---- plugins recomendados
def test_recommended_list_and_missing():
    ids = [r["id"] for r in recommended.RECOMMENDED]
    assert ids == ["diagram-design@diagram-design", "rea@rea", "humanizer@humanizer"]
    assert all(r["license"] == "MIT" and "/" in r["market"] for r in recommended.RECOMMENDED)
    left = recommended.missing([{"id": "rea@rea"}])
    assert [r["id"] for r in left] == ["diagram-design@diagram-design", "humanizer@humanizer"]

def test_install_runs_market_then_plugin_in_order():
    calls = []
    class Svc:
        def run(self, args, done=None, parse_json=False):
            calls.append(args); done(True, "", "")
    out = {}
    recommended.install(Svc(), recommended.RECOMMENDED[:2], done=lambda ok, failed: out.update(ok=ok, failed=failed))
    assert calls == [["marketplace", "add", "cathrynlavery/diagram-design"], ["install", "diagram-design@diagram-design"],
                     ["marketplace", "add", "morluto/rea"], ["install", "rea@rea"]] and out == {"ok": True, "failed": []}

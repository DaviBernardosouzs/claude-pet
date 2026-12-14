import json
from claude_pet import usage

REAL = """You are currently using your subscription to power your Claude Code usage

Current session: 76% used · resets Dec 14, 12:29am (America/Sao_Paulo)
Current week (all models): 50% used · resets Dec 16, 1:59pm (America/Sao_Paulo)

What's contributing to your usage?
Approximate · sessions on this machine only · shares overlap

Last 24h · 832 requests · 35 sessions
  99%  Check which models your subagents use · share covers whole sessions, not only subagents
  95%  Start fresh when you switch tasks · run /clear
  11%  Turn off skills you don't use · 18k tokens per request
  Top skills: /artifact-design 5%
"""

def test_parse_matches_claudes_own_text_exactly():
    u = usage.parse(REAL)
    assert [l.line for l in u.limits] == ["Current session: 76% used · resets Dec 14, 12:29am (America/Sao_Paulo)", "Current week (all models): 50% used · resets Dec 16, 1:59pm (America/Sao_Paulo)"]
    assert u.session.pct == 76 and u.header.startswith("You are currently using your subscription") and len(u.tips) == 3 and u.tips[0].startswith("99%")
    assert usage.level(10) == "#6fbf73" and usage.level(70) == "#e5b94e" and usage.level(90) == "#e5645c"

def test_api_account_has_no_limits():
    u = usage.parse("You are currently using the API\n\nNo plan limits apply.")
    assert u.limits == [] and u.session is None

def test_service_applies_json_caches_and_warns_once_per_window(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    s = usage.UsageService(auto=False); got = []; s.crossed.connect(lambda l, m: got.append((l.pct, m)))
    raw = lambda pct: json.dumps({"result": REAL.replace("76%", f"{pct}%")})
    s.apply(raw(76)); assert s.data.session.pct == 76 and not got
    s.apply(raw(82)); s.apply(raw(83)); assert got == [(82, 80)]                       # 80% avisa uma vez so
    s.apply(raw(96)); assert got[-1] == (96, 95)
    s2 = usage.UsageService(auto=False); assert s2.data.session.pct == 96                  # abre ja com o ultimo valor, antes de consultar
    s.apply(""); assert s.error and s.data.session.pct == 96                              # falha: mantem o ultimo valor

def test_usage_call_really_costs_zero_tokens():
    import shutil, subprocess
    import pytest
    if not shutil.which("claude"):
        pytest.skip("sem Claude Code")
    r = subprocess.run(["claude", "-p", "/usage", "--output-format", "json", "--no-session-persistence"], capture_output=True, text=True, timeout=60)
    if r.returncode != 0 or not r.stdout.strip():
        pytest.skip("Claude nao respondeu")
    d = json.loads(r.stdout)
    assert d["total_cost_usd"] == 0 and d["num_turns"] == 0 and d["usage"]["input_tokens"] == 0 and d["usage"]["output_tokens"] == 0     # /usage e local: nao chama o modelo

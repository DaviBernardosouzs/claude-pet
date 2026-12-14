"""Gera as capturas de tela do README (docs/screens/*.png) com os widgets REAIS do app e dados de mentira (nada do seu computador aparece).

uso: python tools/make_screenshots.py
"""
import os, pathlib, sys, tempfile, time

TMP = pathlib.Path(tempfile.mkdtemp(prefix="shots-"))
for k, v in (("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
    os.environ[k] = str(TMP / v)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); os.environ["QT_SCALE_FACTOR"] = "2"
os.environ["HOME"] = str(TMP / "home"); (TMP / "home").mkdir(exist_ok=True)       # nada do HOME de verdade
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "screens"; OUT.mkdir(parents=True, exist_ok=True)

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication

app = QApplication([]); app.setApplicationName("claude-pet")
from claude_pet import history, mcps, usage as U
from claude_pet.settings import Settings
from claude_pet.tasks import Task

NOW = time.time()
def mins(n): return NOW - n * 60
def day(n, h=15): return time.mktime((__import__("datetime").datetime.now() - __import__("datetime").timedelta(days=n)).replace(hour=h, minute=0, second=0).timetuple())
C = lambda p, s="M", a=0, d=0, sens=False: {"path": p, "status": s, "add": a, "del": d, "sensitive": sens}

def mock_projects():
    P = history.Project; S = lambda t, h: history.Session(t[:8].replace(" ", "-"), pathlib.Path("/mock") / (t[:6] + ".jsonl"), t, h)
    return [P("loja-online", "/home/voce/loja-online", pathlib.Path("/mock/a"), [S("Adicionar login com Google na tela de entrada", NOW - 600), S("Corrigir o cálculo de frete para CEPs do interior", NOW - 5400),
                                                                         S("Por que o checkout devolve 500 em produção?", NOW - 86400 * 1.2), S("Migrar o banco para Postgres 17", NOW - 86400 * 3)], [("Índice (MEMORY.md)", "/mock/m")], NOW - 600),
            P("api-pagamentos", "/home/voce/api-pagamentos", pathlib.Path("/mock/b"), [S("Refatorar o módulo de reembolso", NOW - 7200), S("Escrever testes para o webhook", NOW - 86400 * 2)], [], NOW - 7200),
            P("site-institucional", "/home/voce/site", pathlib.Path("/mock/c"), [S("Ajustar o menu no celular", NOW - 86400 * 4)], [], NOW - 86400 * 4)]

def fake_tasks(wt: str):
    mk = lambda **k: Task(id=os.urandom(4).hex(), prompt="x", cwd="/home/voce/loja-online", origin_cwd="/home/voce/loja-online", **{"project": "loja-online", **k})
    return [mk(title="Atualizar a documentação da API", status="running", started=mins(3), tools=14),
            mk(title="Corrigir o teste de checkout", status="waiting", started=mins(6), tools=9),
            mk(title="Rodar a suíte completa de testes", status="queued"),
            mk(title="Adicionar login com Google", status="done", started=mins(40), finished=mins(22), cost=0.41, worktree=wt, branch="claude-pet/a1b2c3", before="b", after="a",
               changes=[C("src/auth/google.py", "A", 96, 0), C("src/routes.py", "M", 12, 2), C("tests/test_google.py", "A", 41, 0), C("uv.lock", "M", 130, 8), C("README.md", "M", 6, 0)],
               review="RISCO: src/auth/google.py não valida o campo `state` do OAuth.\nOK: testes cobrem o fluxo feliz e o erro de token."),
            mk(title="Refatorar o módulo de reembolso", project="api-pagamentos", status="done", started=mins(95), finished=mins(80), cost=0.27, changes=[C("api/refund.py", "M", 38, 51), C("tests/test_refund.py", "D", 0, 44)]),
            mk(title="Resumo do dia", status="done", started=mins(300), finished=mins(296), cost=0.05, committed="9f3e2c1", changes=[C("NOTAS.md", "M", 9, 1)]),
            mk(title="Corrigir o cálculo de frete", status="done", started=mins(500), finished=mins(470), cost=0.33, committed="4d8a7b0", changes=[C("frete.py", "M", 21, 9)])]

def stats_tasks():
    out = []
    for n, (tasks, secs, cost, files, ok) in enumerate([(3, 1500, 0.9, 7, 2), (5, 2800, 1.6, 14, 4), (2, 900, 0.4, 3, 2), (6, 3600, 2.1, 19, 5), (4, 2100, 1.2, 9, 3), (1, 400, 0.2, 1, 1), (4, 2500, 1.1, 8, 3)]):
        for i in range(tasks):
            t = Task(id=f"s{n}{i}", title="x", prompt="x", cwd="/x", project="x", status="done", finished=day(6 - n, 10 + i), started=day(6 - n, 10 + i) - secs / tasks, cost=cost / tasks,
                     changes=[C(f"f{j}.py", "M", 1, 1) for j in range(files // tasks)], committed="abc" if i < ok else "", reviewed=True)
            out.append(t)
    return out

def setup(pet):
    chat, hist = pet.chat, pet.chat.history
    history.projects = mock_projects; hist.projects = mock_projects(); chat.history.projects = hist.projects
    wt = tempfile.mkdtemp(dir=TMP)
    pet.tasks.tasks = stats_tasks() + fake_tasks(wt); pet.tasks._save = lambda: None
    tp = hist.tasks_panel; tp.bg.sessions = [{"id": "bg1", "kind": "background", "name": "Auditoria de dependências", "status": "busy", "cwd": "/home/voce/api-pagamentos", "startedAt": int((NOW - 600) * 1000)},
                                              {"id": "bg2", "kind": "background", "name": "Migração de schema", "status": "waiting", "state": "blocked", "waitingFor": "permission prompt", "cwd": "/home/voce/loja-online", "startedAt": int((NOW - 1500) * 1000)}]
    tp.bg.start_polling = lambda: None; tp.bg.poll = lambda: None
    from claude_pet.schedules import Schedule
    tp.sched.items = [Schedule(id="s1", name="Resumo do dia", prompt="x", cwd="/home/voce/loja-online", project="loja-online", kind="weekdays", time="08:30"),
                      Schedule(id="s2", name="Revisar PRs abertos", prompt="x", cwd="/home/voce/api-pagamentos", project="api-pagamentos", kind="daily", time="17:30", where="bg")]
    tp.sched.save = lambda: None
    ms = hist.mcp_panel; ms.loaded = True; ms.svc.refresh = lambda: None; ms.svc.stamp = NOW
    ms.svc.items = [mcps.Mcp("claude.ai Google Calendar", "https://calendar.example/mcp", "connected"), mcps.Mcp("claude.ai Gmail", "https://mail.example/mcp", "connected"),
                    mcps.Mcp("plugin:engineering:github", "https://github.example/mcp", "connected"), mcps.Mcp("plugin:engineering:slack", "https://slack.example/mcp", "needs-auth"),
                    mcps.Mcp("context7", "npx -y @upstash/context7-mcp", "connected"), mcps.Mcp("playwright", "npx -y @playwright/mcp@latest", "connected"), mcps.Mcp("figma", "https://figma.example/mcp", "connected")]
    pet.settings.mcp_off = ["claude.ai Gmail"]
    pet.usage.timer.stop(); pet.usage.refresh = lambda: None
    pet.usage.data = U.Usage(limits=[U.Limit("Current session", 46, "Dec 14, 3:00pm (UTC)"), U.Limit("Current week (all models)", 31, "Dec 18, 9:00am (UTC)")],
                             header="You are currently using your subscription to power your Claude Code usage", fetched=NOW - 120,
                             tips=["62%  Start fresh when you switch tasks · run /clear", "41%  Turn off skills you don't use · 12k tokens per request", "18%  Review sessions active over many hours"])
    chat._show_usage()
    dp = hist.dash_panel; dp.gh = [{"title": "Corrige o arredondamento no cálculo de impostos", "url": "https://github.com/exemplo/api/pull/212", "repo": "exemplo/api", "number": 212, "updated": ""},
                                   {"title": "Adiciona cache nas consultas de produtos", "url": "https://github.com/exemplo/loja/pull/87", "repo": "exemplo/loja", "number": 87, "updated": ""}]
    dp.gh_state, dp.gh_at = "ok", NOW; dp.load_github = lambda force=False: None

def frame(w, shadow=True) -> QImage:
    """Janela sobre um fundo suave, com sombra, como numa foto de produto."""
    img = w.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32); img.setDevicePixelRatio(1.0); pad = 56
    out = QImage(img.width() + pad * 2, img.height() + pad * 2, QImage.Format.Format_ARGB32); g = QLinearGradient(0, 0, out.width(), out.height())
    g.setColorAt(0, QColor("#3a2f2a")); g.setColorAt(1, QColor("#1c1b1a")); p = QPainter(out); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.fillRect(out.rect(), g)
    if shadow:
        for i in range(14):
            c = QColor(0, 0, 0, 7); p.setBrush(c); p.setPen(Qt.PenStyle.NoPen); r = QRectF(pad - i * 2, pad + 14 - i * 2, img.width() + i * 4, img.height() + i * 4); p.drawRoundedRect(r, 44 + i, 44 + i)
    p.drawImage(pad, pad, img); p.end(); return out

def shot(name, widget):
    for _ in range(8):
        app.processEvents(); app.sendPostedEvents(None, QEvent.Type.DeferredDelete); time.sleep(0.02)      # widgets antigos so somem com o DeferredDelete
    frame(widget).save(str(OUT / f"{name}.png")); print("ok", name)

def main():
    from claude_pet.pet import Pet
    st = Settings(); st.notify = True; st.save()
    pet = Pet(cwd="/home/voce/loja-online"); pet.settings.notify = True; setup(pet)
    c = pet.chat; c.show(); c.setFixedSize(520, 880); app.processEvents()
    # 1) conversa
    c.runner.cwd = "/home/voce/loja-online"
    c.messages = [{"role": "user", "text": "Adicione o login com Google na tela de entrada e escreva os testes."},
                  {"role": "assistant", "parts": [("tool", "Lendo src/auth/session.py"), ("tool", "Editando src/auth/google.py"), ("tool", "Rodando pytest -q"),
                   ("text", "Pronto. Adicionei o login com Google:\n\n- `src/auth/google.py`: fluxo OAuth com validação do `state`\n- `src/routes.py`: rota `/auth/google` e retorno\n- `tests/test_google.py`: **6 testes**, todos passando\n\n```python\n@router.get(\"/auth/google\")\nasync def google_login(request: Request):\n    return await oauth.google.authorize(request)\n```\n\nQuer que eu abra um PR?")]}]
    c.status = ""; c.ctx_bar.set_pct(41); c._stick = True; c._enter_chat(); c._render(); c._label(); app.processEvents(); c.view.verticalScrollBar().setValue(0); shot("chat", c)
    # 2) agentes (com 'para revisar')
    c.stack.setCurrentIndex(1); hist = c.history; hist.set_mode("tasks"); app.processEvents(); hist.tasks_panel.refresh(); shot("agentes", c)
    # 3) painel
    hist.set_mode("dash"); app.processEvents(); hist.dash_panel.rebuild(); shot("painel", c)
    # 4) conexoes
    hist.set_mode("mcp"); app.processEvents(); hist.mcp_panel.rebuild(); shot("conexoes", c)
    # 5) recentes
    hist.set_mode("recent"); app.processEvents(); shot("recentes", c)
    # 6) caixa de aprovacao e aviso de resultado
    pet.askbox.ask("Rodar `pytest -q`?", "pytest -q tests/", False, "loja-online", "Permitir nesta sessão"); pet.askbox.show(); shot("aprovacao", pet.askbox)
    from claude_pet.tasks import risk_flags
    t = next(x for x in pet.tasks.tasks if x.title == "Adicionar login com Google"); pet.popup.show_task(t, risk_flags(t), True, ms=60000); shot("aviso", pet.popup)

if __name__ == "__main__":
    main()

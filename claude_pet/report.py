"""Relatorio de problema: junta o diagnostico, esconde dados pessoais e abre uma issue ja preenchida (voce revisa antes de enviar)."""
import io, os, pathlib, platform, sys, urllib.parse

ISSUES = "https://github.com/DaviBernardosouzs/claude-pet/issues/new"

def scrub(text: str) -> str:
    """Tira o caminho da sua pasta pessoal e o seu nome de usuario."""
    home = str(pathlib.Path.home()); user = os.environ.get("USER") or os.environ.get("USERNAME") or pathlib.Path.home().name
    out = text.replace(home, "~").replace(home.replace("\\", "/"), "~")
    if user and len(user) > 2:
        out = out.replace(user, "usuario")
    return out

def diagnostic() -> str:
    import contextlib
    from .install import doctor
    from .main import version
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            doctor()
    except Exception as e:                      # o diagnostico nunca pode quebrar o relatorio
        buf.write(f"(doctor falhou: {type(e).__name__})")
    head = f"claude-pet {version()}\nSistema: {platform.system()} {platform.release()} · Python {platform.python_version()} · {'pacote autônomo' if getattr(sys, 'frozen', False) else 'código-fonte'}\n"
    return scrub(head + "\n" + buf.getvalue())

def issue_url(what: str = "") -> str:
    body = f"**O que aconteceu**\n{what or '(descreva aqui)'}\n\n**Diagnóstico** (caminhos e usuário já foram escondidos)\n```\n{diagnostic()}\n```\n"
    q = urllib.parse.urlencode({"title": "Problema: ", "body": body[:6000]})
    return f"{ISSUES}?{q}"

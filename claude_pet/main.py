import os, sys

COMMANDS = ("install-hooks", "uninstall-hooks", "status", "install", "uninstall", "doctor")
WATCH = "watch"
HELP = """claude-pet: mascote que acompanha o seu Claude Code

uso: claude-pet [comando]

  (sem comando)   abre o pet (na primeira vez, abre o assistente de primeiros passos)
  setup           abre só o assistente de conta e configuração
  install         conecta ao Claude Code (hooks), inicia com o computador e cria a entrada no menu
  uninstall       desfaz o `install`
  watch           vigia leve: abre o pet quando o Claude Code ou o Claude Desktop abrirem (é o que o início automático usa)
  doctor          diagnostica o que falta (Claude Code, conta, hooks, terminal)
  brain           cerebro local (vault Obsidian): `brain export` exporta a memoria do Claude em notas pequenas, `brain search <texto>`, `brain connect | disconnect | status`
  install-hooks | uninstall-hooks | status    só os hooks do Claude Code
  --version
"""

def version() -> str:
    try:
        from importlib.metadata import version as v
        return v("claude-pet")
    except Exception:
        return "dev"

def _qt():
    # Wayland nao deixa o app posicionar a propria janela; XWayland deixa.
    if sys.platform.startswith("linux") and os.environ.get("XDG_SESSION_TYPE") == "wayland":
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    app.setApplicationName("claude-pet")       # classe X11: o KWin Better Blur exclui por ela
    from .ui import TOOLTIP_QSS
    app.setStyleSheet(TOOLTIP_QSS)
    app.setQuitOnLastWindowClosed(False)
    return app

def main():
    for stream in (sys.stdout, sys.stderr):                 # console do Windows usa cp1252 e quebra com ✓ e acentos
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg in ("-h", "--help", "help"):
        print(HELP); return
    if arg in ("-V", "--version", "version"):
        print("claude-pet", version()); return
    if arg == "server-computer" or arg == "computer-server":      # servidor MCP do controle do PC (no pacote autonomo nao ha "python -m")
        from .computer.server import main as computer_main
        return computer_main()
    if arg == "brain":
        from .brainui import cli
        return cli(sys.argv[2:])
    if arg == WATCH:
        from .watch import run as watch_run
        return watch_run()
    if arg in COMMANDS:
        from .install import run
        return run(arg)
    if arg not in ("", "setup"):
        print(f"comando desconhecido: {arg}\n\n{HELP}"); sys.exit(2)

    from .settings import Settings
    app = _qt()
    st = Settings.load()
    from . import i18n
    i18n.set_lang(st.lang); i18n.install()
    from . import a11y, privacy
    privacy.set_demo(st.demo_mode); a11y.install()
    if arg == "setup":
        from .setupui import SetupDialog
        SetupDialog(st).exec(); return
    if not st.onboarded:                      # primeira vez: sincroniza com o Claude da pessoa e mostra o assistente antes do pet
        from .install import auto_sync
        from .setupui import SetupDialog
        SetupDialog(st, auto=bool(auto_sync())).exec()
        from . import system
        if not system.autostart_enabled():          # primeira vez: passa a iniciar com o computador (desligue em Conta e configuração)
            system.set_autostart(True); system.install_menu_entry()
        st = Settings.load()
    from .pet import Pet
    pet = Pet(cwd=os.environ.get("CLAUDE_PET_CWD") or st.workdir or os.path.expanduser("~"))   # como o claude normal: parte da pasta pessoal
    pet.show()
    if not st.tour_done:                       # primeira vez: o tour mostra o essencial, uma vez so
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1500, pet.start_tour)
    app.aboutToQuit.connect(pet.runner.stop); app.aboutToQuit.connect(pet.tasks.shutdown)      # nao deixa um claude orfao rodando
    sys.exit(app.exec())

if __name__ == "__main__":
    main()

import os, sys

def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("install-hooks", "uninstall-hooks", "status"):
        from .install import run
        return run(sys.argv[1])
    # Wayland nao deixa o app posicionar a propria janela; XWayland deixa.
    if os.environ.get("XDG_SESSION_TYPE") == "wayland":
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    from PySide6.QtWidgets import QApplication
    from .pet import Pet
    app = QApplication(sys.argv)
    app.setApplicationName("claude-pet")
    from .ui import TOOLTIP_QSS
    app.setStyleSheet(TOOLTIP_QSS)  # classe X11: o KWin Better Blur exclui por ela
    app.setQuitOnLastWindowClosed(False)
    pet = Pet(cwd=os.environ.get("CLAUDE_PET_CWD") or os.path.expanduser("~"))   # como o claude normal: parte da sua pasta pessoal
    pet.show()
    app.aboutToQuit.connect(pet.runner.stop); app.aboutToQuit.connect(pet.tasks.shutdown)      # nao deixa um claude orfao rodando
    sys.exit(app.exec())

if __name__ == "__main__":
    main()

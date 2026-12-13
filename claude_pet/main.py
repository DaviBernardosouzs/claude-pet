import os, sys

def main():
    # Wayland nao deixa o app posicionar a propria janela; XWayland deixa.
    if os.environ.get("XDG_SESSION_TYPE") == "wayland":
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    from PySide6.QtWidgets import QApplication
    from .pet import Pet
    app = QApplication(sys.argv)
    app.setApplicationName("claude-pet")  # classe X11: o KWin Better Blur exclui por ela
    app.setQuitOnLastWindowClosed(False)
    pet = Pet(cwd=os.getcwd())
    pet.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()

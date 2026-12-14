"""Recursos pequenos da 1.1: notas rapidas, pergunta rapida pelo balao, projeto novo a partir de modelo e commit em um clique."""
import os, pathlib, subprocess

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from . import gitutil, llm, render

CONF = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet"
NOTES = CONF / "notes.md"

# ---- notas rapidas ------------------------------------------------------------------------------------------------
class NotesDialog(QDialog):
    """Um bloco de notas que salva sozinho. O botao anexa o arquivo ao chat para o Claude ler quando voce pedir."""
    ask = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("Notas rápidas"); self.resize(460, 380)
        self.edit = QPlainTextEdit(); self.edit.setPlaceholderText("Anote qualquer coisa. Salva sozinho.")
        try:
            self.edit.setPlainText(NOTES.read_text(encoding="utf-8"))
        except OSError:
            pass
        self.save_t = QTimer(self, singleShot=True, interval=600); self.save_t.timeout.connect(self.save)
        self.edit.textChanged.connect(self.save_t.start)
        ask = QPushButton("Perguntar ao Claude sobre as notas"); ask.clicked.connect(lambda: (self.save(), self.ask.emit(str(NOTES)), self.accept()))
        close = QPushButton("Fechar"); close.clicked.connect(self.accept)
        row = QHBoxLayout(); row.addWidget(ask); row.addStretch(); row.addWidget(close)
        lay = QVBoxLayout(self); lay.addWidget(self.edit); lay.addLayout(row)

    def save(self):
        try:
            CONF.mkdir(parents=True, exist_ok=True); NOTES.write_text(self.edit.toPlainText(), encoding="utf-8")
        except OSError:
            pass

    def done(self, r):
        self.save(); super().done(r)

# ---- pergunta rapida pelo balao -----------------------------------------------------------------------------------
class QuickAsk(QLineEdit):
    """Campo flutuante junto do bichinho: Enter manda uma pergunta curta ao Haiku e a resposta aparece no balao."""
    answered = Signal(str)

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setPlaceholderText("Pergunta rápida… (Enter envia, Esc fecha)"); self.setFixedWidth(340); self.setFixedHeight(40)
        self.setStyleSheet(f"QLineEdit {{ background:{render.PANEL}; color:{render.TEXT}; border:1px solid {render.ACCENT}; border-radius:20px; padding:0 16px; font-family:Inter; font-size:13px; }}")
        self.returnPressed.connect(self._go); self._p = None

    def open_at(self, p: QPoint):
        self.move(p); self.clear(); self.show(); self.raise_(); self.activateWindow(); self.setFocus()

    def _go(self):
        q = self.text().strip()
        if not q:
            return
        self.hide()
        prompt = "Responda em até 3 frases curtas, em português, sem markdown.\n\nPergunta: " + q
        self._p = llm.quick(self, "quick", prompt, lambda t: self.answered.emit(t or "Não consegui responder agora."))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)

# ---- projeto novo a partir de modelo ------------------------------------------------------------------------------
TEMPLATES = {
    "Vazio": ({"README.md": "# {name}\n"}, "Vamos começar este projeto. Pergunte o que eu quero construir antes de criar qualquer arquivo."),
    "Python": ({"README.md": "# {name}\n", "main.py": "def main():\n    print(\"olá\")\n\n\nif __name__ == \"__main__\":\n    main()\n", ".gitignore": "__pycache__/\n.venv/\n"},
               "Este é um projeto Python novo. Sugira a estrutura (pyproject, testes com pytest) e pergunte o que vamos construir."),
    "Node": ({"README.md": "# {name}\n", "package.json": "{{\n  \"name\": \"{slug}\",\n  \"version\": \"0.1.0\",\n  \"private\": true\n}}\n", ".gitignore": "node_modules/\n"},
             "Este é um projeto Node novo. Sugira a estrutura e pergunte o que vamos construir."),
    "Site estático": ({"README.md": "# {name}\n", "index.html": "<!doctype html>\n<html lang=\"pt-BR\">\n<meta charset=\"utf-8\">\n<title>{name}</title>\n<h1>{name}</h1>\n"},
                      "Este é um site estático novo (HTML, CSS e JS puros). Pergunte sobre o tema e monte a primeira página."),
}

def create_project(base: str, name: str, template: str) -> tuple:
    """Cria a pasta com os arquivos do modelo e roda `git init`. Devolve (pasta, prompt_inicial). Levanta FileExistsError se ja existir."""
    files, prompt = TEMPLATES[template]
    slug = "".join(c if c.isalnum() or c in "-_" else "-" for c in name.lower()).strip("-") or "projeto"
    path = pathlib.Path(base).expanduser() / slug
    path.mkdir(parents=True, exist_ok=False)
    for fn, body in files.items():
        (path / fn).write_text(body.format(name=name, slug=slug), encoding="utf-8")
    try:
        subprocess.run(["git", "init", "-q"], cwd=path, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        pass
    return str(path), prompt

class NewProjectDialog(QDialog):
    def __init__(self, base: str, parent=None):
        super().__init__(parent); self.setWindowTitle("Novo projeto"); self.base = base
        self.name = QLineEdit(); self.name.setPlaceholderText("meu-projeto")
        self.tpl = QComboBox(); self.tpl.addItems(list(TEMPLATES))
        self.where = QLabel(f"Será criado em {base}"); self.where.setWordWrap(True)
        ok = QPushButton("Criar e abrir o chat"); ok.clicked.connect(self.accept); no = QPushButton("Cancelar"); no.clicked.connect(self.reject)
        form = QFormLayout(); form.addRow("Nome", self.name); form.addRow("Modelo", self.tpl)
        row = QHBoxLayout(); row.addStretch(); row.addWidget(no); row.addWidget(ok)
        lay = QVBoxLayout(self); lay.addLayout(form); lay.addWidget(self.where); lay.addLayout(row)

# ---- git em um clique ---------------------------------------------------------------------------------------------
def changed_paths(cwd: str) -> list:
    """Arquivos alterados ou novos, sem os sensiveis (.env, chaves)."""
    top = gitutil.toplevel(cwd)
    if not top:
        return []
    rc, out, _ = gitutil.git(top, "status", "--porcelain")
    paths = []
    for line in out.splitlines():
        p = line[3:].strip().strip('"')
        if " -> " in p:
            p = p.split(" -> ")[-1]
        if p and not gitutil.is_sensitive(p):
            paths.append(p)
    return paths

def commit_all(parent: QWidget, cwd: str, toast=lambda m: None):
    """Pede ao Haiku uma mensagem, deixa voce editar e confirmar, e commita so os arquivos seguros. Nao faz push."""
    paths = changed_paths(cwd)
    if not paths:
        toast("Nada para commitar"); return
    top = gitutil.toplevel(cwd)
    rc, stat, _ = gitutil.git(top, "diff", "--stat", "HEAD")
    prompt = ("Escreva UMA linha de mensagem de commit no padrão Conventional Commits (em português, até 72 caracteres, sem aspas) para estas mudanças:\n"
              + "\n".join(paths[:40]) + "\n\n" + stat[:1500])
    def done(text):
        msg = (text or "chore: atualiza arquivos").strip().splitlines()[0].strip("`\" ")[:100] if text else "chore: atualiza arquivos"
        from . import secrets_scan
        leaks = []
        for p in paths:
            try:
                with open(os.path.join(top, p), "r", encoding="utf-8", errors="ignore") as fh:
                    leaks += [(p, k, v) for k, v, _n in secrets_scan.scan(fh.read(200_000))]
            except OSError:
                pass
        if leaks:
            lista = "\n".join(f"  • {p}: {k} {v}" for p, k, v in leaks[:8])
            r = QMessageBox.warning(parent, "Parece haver segredos", f"Encontrei possíveis chaves ou senhas nos arquivos:\n{lista}\n\nCommitar assim leva isso para o histórico do Git. Commitar mesmo assim?",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if r != QMessageBox.StandardButton.Yes:
                return
        msg, ok = QInputDialog.getText(parent, "Commitar tudo", f"{len(paths)} arquivo(s) (os sensíveis ficam de fora). Mensagem:", text=msg)
        if not ok or not msg.strip():
            return
        good, info = gitutil.commit(cwd, paths, msg.strip())
        toast(f"Commitado ✓ {info}" if good else f"Não consegui commitar: {info}")
    toast("Escrevendo a mensagem…")
    commit_all._p = llm.quick(parent, "commit", prompt, done)

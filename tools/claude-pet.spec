# PyInstaller: pacote autonomo (Python + Qt + o pet numa pasta). uso: pyinstaller tools/claude-pet.spec --noconfirm
import pathlib, sys
ROOT = pathlib.Path(SPECPATH).parent
IS_WIN = sys.platform.startswith("win"); IS_MAC = sys.platform == "darwin"

# o app so usa estes modulos do Qt; o resto do PySide6 fica de fora (o download leva so o que o pet precisa)
EXCLUDES = ["PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuickControls2", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
            "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDBus", "PySide6.QtHelp",
            "PySide6.QtDesigner", "PySide6.QtUiTools", "PySide6.QtXml", "PySide6.QtConcurrent", "PySide6.QtPrintSupport", "PySide6.QtWebEngineCore",
            "PySide6.QtMultimedia", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtBluetooth", "PySide6.QtNfc",
            "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtPositioning", "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtSpatialAudio",
            "PySide6.QtStateMachine", "PySide6.QtTextToSpeech", "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.QtWebView",
            "tkinter", "unittest", "pydoc", "doctest", "pytest", "test", "distutils", "setuptools", "pip"]
from PyInstaller.utils.hooks import copy_metadata
datas = copy_metadata("claude-pet") + [(str(ROOT / "claude_pet" / "assets"), "claude_pet/assets"), (str(ROOT / "claude_pet" / "hook.py"), "claude_pet")]

app = Analysis([str(ROOT / "tools" / "entry_pet.py")], pathex=[str(ROOT)], datas=datas, excludes=EXCLUDES, noarchive=False)
hook = Analysis([str(ROOT / "tools" / "entry_hook.py")], pathex=[str(ROOT)], datas=datas[1:], excludes=EXCLUDES + ["PySide6", "markdown_it"], noarchive=False)
MERGE((app, "claude-pet", "claude-pet"), (hook, "claude-pet-hook", "claude-pet-hook"))

def exe(a, name, console):
    return EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=name, console=console, strip=not IS_WIN, upx=False)

parts = [exe(app, "claude-pet", True), exe(hook, "claude-pet-hook", True)]
if IS_WIN:
    parts.append(exe(app, "claude-pet-gui", False))        # sem janela de console (inicio automatico e o proprio pet)
collect = [app.binaries, app.datas, hook.binaries, hook.datas]
coll = COLLECT(*parts, app.binaries, app.datas, hook.binaries, hook.datas, strip=not IS_WIN, upx=False, name="claude-pet")

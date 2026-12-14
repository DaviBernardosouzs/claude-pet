"""Idioma da interface (portugues e ingles). Os textos do codigo estao em portugues; no ingles cada texto passa por uma tabela (i18n_en.py).

Funciona sem mexer em cada tela: os setters de texto do Qt (rotulos, botoes, menus, dicas e campos) guardam o texto original e o traduzem, e
`retranslate()` refaz isso nos widgets abertos quando a pessoa troca de idioma. O que nao esta na tabela fica em portugues.
"""
import locale, re

LANG = "pt"
_PHRASES: list = []
_EN: dict = {}

def _load():
    global _EN, _PHRASES
    if not _EN:
        from .i18n_en import EN
        _EN = EN
        _PHRASES = sorted((k for k in EN if len(k) >= 8), key=len, reverse=True)

def detect(pref: str = "auto") -> str:
    if pref in ("pt", "en"):
        return pref
    try:
        loc = (locale.getlocale()[0] or locale.getdefaultlocale()[0] or "")          # noqa
    except Exception:
        loc = ""
    return "pt" if loc.lower().startswith("pt") else "en"

def set_lang(pref: str):
    global LANG
    LANG = detect(pref)
    if LANG == "en":
        _load()

def t(s: str) -> str:
    """Traduz um texto da interface (so no ingles) e, no modo demonstracao, esconde o usuario e as pastas. Texto desconhecido volta como veio."""
    if isinstance(s, str) and s:
        from . import privacy
        if privacy.DEMO:
            s = privacy.scrub(s)
    if LANG == "pt" or not s or not isinstance(s, str):
        return s
    hit = _EN.get(s)
    if hit is not None:
        return hit
    if s.endswith(" ▾") and s[:-2] in _EN:               # chips com seta: «Padrão ▾»
        return _EN[s[:-2]] + " ▾"
    out = s
    for k in _PHRASES:                           # textos montados («Contexto em 72%»): troca os pedacos conhecidos
        if k in out:
            out = out.replace(k, _EN[k])
    return out

_HOOKED = False
_FILTER = None

def install():
    """Liga a traducao nos setters de texto do Qt. Chamar uma vez, depois de criar o QApplication."""
    global _HOOKED
    if _HOOKED:
        return
    _HOOKED = True
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QAbstractButton, QGroupBox, QLabel, QLineEdit, QMenu, QPlainTextEdit, QWidget

    def wrap(cls, name, prop, arg=0):
        orig = getattr(cls, name)
        def f(self, *a, **k):
            if a and isinstance(a[arg], str):
                self.setProperty(prop, a[arg])
                a = a[:arg] + (t(a[arg]),) + a[arg + 1:]
            return orig(self, *a, **k)
        setattr(cls, name, f)
        return orig

    wrap(QLabel, "setText", "_i18n_text"); wrap(QAbstractButton, "setText", "_i18n_text"); wrap(QAction, "setText", "_i18n_text")
    wrap(QWidget, "setToolTip", "_i18n_tip"); wrap(QWidget, "setWindowTitle", "_i18n_title")
    wrap(QLineEdit, "setPlaceholderText", "_i18n_ph"); wrap(QPlainTextEdit, "setPlaceholderText", "_i18n_ph"); wrap(QGroupBox, "setTitle", "_i18n_text")
    o_add, o_menu = QMenu.addAction, QMenu.addMenu
    def add_action(self, *a, **k):
        r = o_add(self, *a, **k)
        if a and isinstance(a[0], str) and hasattr(r, "setText"):
            r.setProperty("_i18n_text", a[0]); r.setText(a[0])
        return r
    def add_menu(self, *a, **k):
        r = o_menu(self, *a, **k)
        if a and isinstance(a[0], str):
            r.menuAction().setProperty("_i18n_text", a[0]); r.setTitle(t(a[0]))
        return r
    QMenu.addAction = add_action; QMenu.addMenu = add_menu

    from PySide6.QtCore import QEvent, QObject
    class Show(QObject):
        """Widgets criados com o texto no construtor (QPushButton("...")) nao passam pelo setter: traduz quando aparecem."""
        def eventFilter(self, obj, ev):
            if LANG == "en" and ev.type() == QEvent.Type.Show and isinstance(obj, (QLabel, QAbstractButton, QGroupBox)) and obj.property("_i18n_text") is None:
                src = obj.text() if not isinstance(obj, QGroupBox) else obj.title()
                if src and t(src) != src:
                    obj.setProperty("_i18n_text", src)
                    (obj.setTitle if isinstance(obj, QGroupBox) else obj.setText)(src)
            return False
    from PySide6.QtWidgets import QApplication
    global _FILTER
    _FILTER = Show(QApplication.instance()); QApplication.instance().installEventFilter(_FILTER)

def retranslate():
    """Troca o idioma dos widgets que ja estao abertos."""
    from PySide6.QtWidgets import QAbstractButton, QApplication, QGroupBox, QLabel, QLineEdit, QPlainTextEdit
    app = QApplication.instance()
    if not app:
        return
    for w in app.allWidgets():
        if isinstance(w, (QLabel, QAbstractButton)) and w.property("_i18n_text") is None and w.text():
            w.setProperty("_i18n_text", w.text())
        for prop, setter in (("_i18n_text", "setText"), ("_i18n_tip", "setToolTip"), ("_i18n_title", "setWindowTitle"), ("_i18n_ph", "setPlaceholderText")):
            src = w.property(prop)
            if isinstance(src, str):
                getattr(w, setter)(src)                   # o setter embrulhado traduz de novo

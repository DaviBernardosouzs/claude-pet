"""Plugins recomendados que o pet oferece logo na primeira vez: ja vem marcados, e so sao instalados se a pessoa concordar.

Cada um e instalado pelo `claude plugin` (a fonte oficial do Claude Code), a partir do repositorio indicado abaixo. Plugin roda codigo na sua maquina:
por isso a lista mostra a origem e a licenca de cada um, e dá para desmarcar ou remover depois na aba Plugins."""
from PySide6.QtWidgets import QCheckBox, QFrame, QLabel, QVBoxLayout

RECOMMENDED = [
    {"id": "diagram-design@diagram-design", "market": "cathrynlavery/diagram-design", "name": "Diagram Design",
     "desc": "Cria diagramas editoriais (HTML e SVG) a partir da conversa: arquitetura, fluxos, sequências.", "license": "MIT"},
    {"id": "rea@rea", "market": "morluto/rea", "name": "REA (engenharia reversa com agentes)",
     "desc": "Dá ao Claude um kit de engenharia reversa: binários, apps Electron, APKs e sites, com evidência e limitações em cada resultado.", "license": "MIT"},
    {"id": "humanizer@humanizer", "market": "blader/humanizer", "name": "Humanizer",
     "desc": "Tira da escrita os sinais de texto feito por IA, sem mexer em código nem em dados.", "license": "MIT"},
]

def missing(installed: list) -> list:
    """Recomendados que ainda nao estao instalados. `installed` e a lista do `claude plugin list --json`."""
    have = {str(p.get("id") or p.get("name") or "") for p in installed or []}
    names = {h.split("@")[0] for h in have}
    return [r for r in RECOMMENDED if r["id"] not in have and r["id"].split("@")[0] not in names]

def install(svc, items: list, progress=lambda msg: None, done=lambda ok, failed: None):
    """Instala em fila: adiciona o marketplace e depois o plugin, um por vez. done(ok, [nomes que falharam])."""
    queue = list(items); failed = []
    def nxt():
        if not queue:
            done(not failed, failed); return
        r = queue.pop(0)
        progress(f"Instalando {r['name']}…")
        def after_market(ok, out, err):
            def after_install(ok2, out2, err2):
                if not ok2:
                    failed.append(r["name"])
                nxt()
            svc.run(["install", r["id"]], after_install)          # o marketplace ja existir nao e erro que importe: tenta instalar mesmo assim
        svc.run(["marketplace", "add", r["market"]], after_market)
    nxt()

class RecommendedBox(QFrame):
    """Lista com caixas marcadas. `checked()` devolve os itens que a pessoa deixou marcados."""
    def __init__(self, items=None):
        super().__init__(); self.setObjectName("recbox")
        lay = QVBoxLayout(self); lay.setContentsMargins(12, 10, 12, 10); lay.setSpacing(6)
        self.boxes = []
        for r in (items if items is not None else RECOMMENDED):
            cb = QCheckBox(f"{r['name']}  ·  {r['license']}  ·  github.com/{r['market']}"); cb.setChecked(True); cb.setProperty("rec", r)
            sub = QLabel(r["desc"]); sub.setWordWrap(True); sub.setObjectName("s"); sub.setContentsMargins(26, 0, 0, 4)
            lay.addWidget(cb); lay.addWidget(sub); self.boxes.append(cb)
        note = QLabel("Plugins rodam código na sua máquina. Eles vêm do GitHub pelo `claude plugin`, só entram se você deixar marcado, e dá para remover na aba Plugins."); note.setWordWrap(True); note.setObjectName("s")
        lay.addWidget(note)

    def checked(self) -> list:
        return [b.property("rec") for b in self.boxes if b.isChecked()]

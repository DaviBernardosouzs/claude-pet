import json, re

import pytest

from claude_pet import brain, brainui


def _mem(tmp, proj, name, kind, desc, body, mod="2026-12-01T10:00:00Z"):
    d = tmp / "src" / proj / "memory"; d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.md").write_text(f"---\nname: {name}\ndescription: {desc}\nmetadata:\n  type: {kind}\n  modified: {mod}\n---\n\n{body}\n", encoding="utf-8")
    (d / "MEMORY.md").write_text("- indice\n", encoding="utf-8")

@pytest.fixture()
def vault(tmp_path):
    _mem(tmp_path, "-home-user", "regra-commit", "feedback", "Commitar só os arquivos da tarefa", "Use git add por nome.\n\n**Why:** um add -A levou lixo.\n\n**How to apply:** conferir git status.")
    long = "\n\n".join(f"Update 2026-11-0{i} (fase {i}): " + "palavra " * 90 for i in range(1, 6))
    _mem(tmp_path, "-home-user", "ultron", "project", "Ultron roda em duas máquinas", long)
    _mem(tmp_path, "-home-user-Documentos-Servla-ryvix-painel", "vps", "project", "VPS de homologação (185.225.22.43)",
         "Acesso por deploy@187.127.50.13 com chave id_ed25519_hostinger e e-mail admin@exemplo.com.br. C:\\Users\\fulano\\app. Token ghp_" + "a" * 36 + ". Ouve em 127.0.0.1.")
    return brain.Brain(tmp_path / "vault"), tmp_path / "src"

def test_export_splits_small_linked_notes_and_resolves_every_link(vault):
    b, src = vault
    st = b.export_memory(src)
    assert st["files"] == 3 and st["notes"] >= 8 and st["new"] >= 8
    notes = list((b.wiki / "memoria").rglob("*.md")); assert notes
    for p in notes:
        assert len(re.sub(r"^---.*?---", "", p.read_text(encoding="utf-8"), flags=re.S).split()) <= 300, p.name        # nota pequena: poucas centenas de palavras
    stems = {p.stem for p in b.wiki.rglob("*.md")}
    for p in b.wiki.rglob("*.md"):
        for link in re.findall(r"\[\[([^\]|#]+)", p.read_text(encoding="utf-8")):
            assert link.rsplit("/", 1)[-1] in stems, (p.name, link)

def test_export_hides_personal_data(vault):
    b, src = vault; b.export_memory(src)
    text = "\n".join(p.read_text(encoding="utf-8") for p in b.wiki.rglob("*.md"))
    for leak in ("185.225.22.43", "187.127.50.13", "id_ed25519_hostinger", "admin@exemplo.com.br", "fulano", "ghp_aaaa"):
        assert leak not in text, leak
    assert "127.0.0.1" in text and "[ip omitido]" in text and "[e-mail omitido]" in text

def test_frontmatter_has_summary_type_and_tags(vault):
    b, src = vault; b.export_memory(src)
    p = next((b.wiki / "memoria" / "regras").glob("*.md"))
    meta, _ = brain.parse_front(p.read_text(encoding="utf-8"))
    assert meta["type"] in ("concept", "entity", "session") and meta["summary"] and meta["generated_by"] == "claude-pet"

def test_idempotent_and_hand_edits_survive(vault):
    b, src = vault; b.export_memory(src)
    again = b.export_memory(src); assert again["new"] == 0 and again["updated"] == 0 and again["same"] > 0
    p = next((b.wiki / "memoria" / "regras").glob("*.md")); p.write_text(p.read_text(encoding="utf-8") + "\nminha anotação\n", encoding="utf-8")
    _mem(src.parent, "-home-user", "regra-commit", "feedback", "Commitar só os arquivos da tarefa", "Texto novo da memória.")
    st = b.export_memory(src)
    assert any(p.name in k for k in st["kept"]) and "minha anotação" in p.read_text(encoding="utf-8")

def test_removed_memory_removes_generated_notes(vault):
    b, src = vault; b.export_memory(src)
    for f in (src / "-home-user" / "memory").glob("ultron.md"):
        f.unlink()
    st = b.export_memory(src)
    assert st["removed"] >= 3 and not list((b.wiki / "memoria" / "projetos").glob("ultron*.md"))

def test_obsidian_config_merges_without_losing_user_settings(vault):
    b, src = vault
    (b.root / ".obsidian").mkdir(parents=True); (b.root / ".obsidian" / "graph.json").write_text(json.dumps({"showOrphans": True, "colorGroups": [{"query": "tag:#meu", "color": {"a": 1, "rgb": 1}}]}))
    b.export_memory(src)
    g = json.loads((b.root / ".obsidian" / "graph.json").read_text())
    qs = [c["query"] for c in g["colorGroups"]]
    assert "tag:#meu" in qs and "path:wiki/memoria/projetos" in qs and g["showOrphans"] is True
    assert json.loads((b.root / ".obsidian" / "app.json").read_text())["useMarkdownLinks"] is False
    assert {i["path"] for i in json.loads((b.root / ".obsidian" / "bookmarks.json").read_text())["items"]} >= {"wiki/busca-rapida.md"}

def test_search_and_session_save(vault):
    b, src = vault; b.export_memory(src)
    hits = b.search("commitar arquivos git"); assert hits and "regra" in hits[0]["path"]
    name = b.save_session("Corrigir o login", "Corrigir o login", "1. **Corrige o login** (Edit)\n   → feito", project="meu-app")
    assert (b.wiki / "sessoes" / f"{name}.md").exists() and name in (b.wiki / "busca-rapida.md").read_text(encoding="utf-8")
    assert b.search("login")[0]["name"] == name

def test_connect_is_idempotent_reversible_and_keeps_backup(vault, tmp_path):
    b, _ = vault; md = tmp_path / "CLAUDE.md"; md.write_text("# Minhas regras\n\nSeja breve.\n", encoding="utf-8")
    assert "conectado" in b.connect(md) and b.connected(md) and "Seja breve." in md.read_text()
    assert b.connect(md) == "já estava conectado" and md.read_text().count(brain.BLOCK_START) == 1
    assert (tmp_path / "CLAUDE.md.bak-claude-pet").read_text() == "# Minhas regras\n\nSeja breve.\n"
    assert brain.Brain.disconnect(md) == "desconectado" and not b.connected(md) and md.read_text().strip() == "# Minhas regras\n\nSeja breve."

def test_cli_status_export_search(vault, monkeypatch, capsys, tmp_path):
    b, src = vault
    monkeypatch.setattr(brainui, "open_brain", lambda settings=None: b)
    brainui.cli(["status"]); assert "0 notas" in capsys.readouterr().out
    b.export_memory(src); brainui.cli(["search", "ultron"]); assert "ultron" in capsys.readouterr().out.lower()

def test_session_text_from_chat_messages():
    title, body = brainui.session_text([{"role": "user", "text": "Corrige o login"}, {"role": "assistant", "parts": [("tool", "Edit auth.py"), ("text", "Pronto.")]}])
    assert title == "Corrige o login" and "Edit" in body and "Pronto." in body

def test_memory_wikilinks_are_retargeted_or_flattened(tmp_path):
    _mem(tmp_path, "-home-user", "a", "project", "A", "Veja [[b]] e [[nao-existe]] e [[b|o B]].")
    _mem(tmp_path, "-home-user-Documentos-X-proj", "b", "project", "B", "texto b")
    b = brain.Brain(tmp_path / "v"); b.export_memory(tmp_path / "src")
    a = next((b.wiki / "memoria").rglob("a.md")).read_text(encoding="utf-8")
    assert "[[x-proj--b|b]]" in a and "[[x-proj--b|o B]]" in a and "[[nao-existe" not in a and "nao-existe" in a

from claude_pet import render

KEYS = set(render.DEFAULT)

def test_every_theme_has_all_colors():
    for key, (label, pal) in render.UI_THEMES.items():
        assert KEYS <= set(pal), key
        assert label

def test_default_theme_has_no_remap():
    render.apply_theme("claude")
    assert render.REMAP == {} and render.C("#4a4945") == "#4a4945"

def test_light_theme_swaps_neutrals_without_double_mapping():
    render.apply_theme("claro")
    try:
        assert render.BG == "#faf9f5"
        assert render.C("#262624") == "#faf9f5"           # fundo escuro padrao -> fundo claro
        assert "#faf9f5" not in render.REMAP              # cor que ja e do tema nao passa de novo
        assert render.remap("background:#4a4945;") != "background:#4a4945;"
    finally:
        render.apply_theme("claude")

def test_unknown_theme_falls_back():
    render.apply_theme("nao-existe")
    assert render.THEME == "claude"

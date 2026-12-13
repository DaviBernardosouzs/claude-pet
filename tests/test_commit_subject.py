from claude_pet.tasks import clean_subject

FB = "titulo da tarefa"

def test_plain_line():
    assert clean_subject("feat: adiciona o hello.py", FB) == "feat: adiciona o hello.py"

def test_strips_quotes_ticks_and_prefix():
    assert clean_subject('Mensagem: `docs: atualiza o README`', FB) == "docs: atualiza o README"
    assert clean_subject('"fix(auth): corrige o login"', FB) == "fix(auth): corrige o login"

def test_takes_first_useful_line():
    assert clean_subject("\n\nchore: limpa logs\nexplicacao longa que nao importa", FB) == "chore: limpa logs"

def test_fallback_when_empty_or_tiny():
    assert clean_subject("", FB) == FB and clean_subject("   \n ", FB) == FB and clean_subject("ok", FB) == FB

def test_truncates_long():
    assert len(clean_subject("feat: " + "x" * 200, FB)) <= 72

import datetime as dt
from claude_pet import dayplan, mcps

def test_find_only_connected_relevant_connectors_and_prompt_is_read_only():
    items = mcps.parse_list("""claude.ai Google Calendar: https://x - ✔ Connected
claude.ai Gmail: https://y - ! Needs authentication
plugin:finance:slack: https://z - ✔ Connected
context7: npx -y c - ✔ Connected
claude.ai Metricool Social Media Management: https://m - ✔ Connected
""")
    found = dayplan.find(items); assert [m.title for m in found] == ["Google Calendar", "Slack"]      # Gmail nao logado e context7/Metricool nao entram
    p = dayplan.prompt(found, dt.date(2026, 12, 14))
    assert "segunda, 14/12/2026" in p and "Google Calendar, Slack" in p and "Só leitura" in p and "não envie" in p and "3 prioridades" in p
    assert "nenhuma conexão" in dayplan.prompt([], dt.date(2026, 12, 14))

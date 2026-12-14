"""'Preparar meu dia': um agente que le agenda, e-mail e o que ficou pendente nos projetos e devolve as prioridades de hoje."""
import datetime as dt

KEYWORDS = ("calendar", "agenda", "gmail", "mail", "outlook", "slack", "linear", "notion", "jira", "atlassian", "asana", "trello", "drive")
DAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

def find(items: list) -> list:
    """Conexoes (lista de mcps.Mcp) uteis para o dia e que estao conectadas."""
    return [m for m in items if m.state == "connected" and any(k in m.name.lower() for k in KEYWORDS)]

def prompt(connectors: list, today: dt.date = None) -> str:
    today = today or dt.date.today()
    names = ", ".join(m.title for m in connectors) or "nenhuma conexão de agenda ou e-mail"
    return (f"Prepare o meu dia de hoje ({DAYS[today.weekday()]}, {today.strftime('%d/%m/%Y')}). Só leitura: não envie, responda, crie nem apague nada em nenhum serviço.\n"
            f"Conexões disponíveis para você: {names}.\n"
            "1) Se houver agenda: liste os compromissos de hoje com horário e quanto tempo livre sobra entre eles.\n"
            "2) Se houver e-mail ou chat: liste só o que precisa de resposta ou decisão minha hoje (quem, assunto, urgência), ignorando promoções e avisos automáticos.\n"
            "3) Na pasta atual, se for um repositório git: veja `git log --since=yesterday --oneline` e `git status` e liste o que ficou pendente.\n"
            "Termine com as 3 prioridades que eu deveria fazer hoje, em ordem, cada uma em uma linha. Seja direto e curto; se algo não estiver disponível, diga em uma linha o que faltou.")

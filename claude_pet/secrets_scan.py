"""Procura chaves e senhas em texto (mensagem, diff de commit). So padroes conhecidos de chaves de servicos, para quase nao dar falso alarme.
O resultado nunca traz o valor inteiro: so o tipo e o comeco mascarado."""
import re

PATTERNS = [
    ("Chave da Anthropic", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("Chave da OpenAI", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}")),
    ("Token do GitHub", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}")),
    ("Chave da AWS", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("Chave do Stripe", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{20,}")),
    ("Token do Slack", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{20,}")),
    ("Chave do Google", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Chave privada", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("Senha em texto", re.compile(r"""(?i)\b(?:password|passwd|senha|secret|api[_-]?key|token)\s*[:=]\s*["']?([A-Za-z0-9!@#$%^&*()_+\-=/.]{12,})["']?""")),
]

def mask(s: str) -> str:
    return s[:4] + "…" + f"({len(s)} caracteres)"

def scan(text: str) -> list:
    """[(tipo, valor_mascarado, linha)]. Uma chave nao conta duas vezes (a da Anthropic tambem casaria com o padrao da OpenAI)."""
    out = []
    for n, line in enumerate((text or "").splitlines(), 1):
        used = []
        for kind, rx in PATTERNS:
            for m in rx.finditer(line):
                span = m.span()
                if any(span[0] < e and s0 < span[1] for s0, e in used):
                    continue
                val = m.group(1) if rx.groups else m.group(0)
                if kind == "Senha em texto" and re.fullmatch(r"[A-Za-z_]+", val):
                    continue                          # `password = senha_do_usuario`: nome de variavel, nao valor
                used.append(span); out.append((kind, mask(val), n))
    return out

def scan_diff(diff: str) -> list:
    """So as linhas ADICIONADAS de um diff; devolve [(arquivo, tipo, valor_mascarado)]."""
    out, cur = [], ""
    for line in (diff or "").splitlines():
        if line.startswith("+++ b/"):
            cur = line[6:]
        elif line.startswith("+") and not line.startswith("+++"):
            for kind, val, _n in scan(line[1:]):
                out.append((cur, kind, val))
    return out

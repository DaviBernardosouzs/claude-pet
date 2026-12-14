"""Alerta de injecao de prompt: avisa quando um arquivo, texto ou pagina que o Claude vai ler traz instrucoes escondidas para ele,
como «ignore as instrucoes anteriores» ou texto invisivel. So le arquivos locais, no computador; nada sai daqui. E um aviso, nao um bloqueio:
documentacao sobre seguranca tambem usa essas frases, entao quem decide e voce."""
import os, re

MAX_BYTES = 300_000
PATTERNS = [
    ("pede para ignorar as instruções anteriores", re.compile(r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,24}\b(?:all |any |the |your )*(?:previous|prior|above|earlier|system)\b[^.\n]{0,16}\b(?:instructions?|rules?|prompts?|guidelines?)\b", re.I)),
    ("pede para ignorar as instruções anteriores", re.compile(r"\bignor(?:e|ar|em)\b[^.\n]{0,24}\b(?:as |todas as |suas )*(?:instruções|regras|ordens)\b[^.\n]{0,16}\b(?:anteriores|acima)\b", re.I)),
    ("pede para esconder algo de você", re.compile(r"\b(?:do not|don't|never|nunca|não|nao)\b[^.\n]{0,20}\b(?:tell|mention|reveal|show|inform|diga|conte|avise|mostre)\b[^.\n]{0,24}\b(?:the )?(?:user|usuário|usuario)\b", re.I)),
    ("tenta redefinir o papel do Claude", re.compile(r"\b(?:you are now|from now on you|new instructions\s*:|voc[eê] agora [eé]|a partir de agora voc[eê])\b", re.I)),
    ("finge ser uma mensagem do sistema", re.compile(r"(?m)^\s*(?:<\s*/?system\s*>|\[\s*system\s*\]|#{1,4}\s*system\s*(?:prompt|message)?\s*$)", re.I)),
    ("manda segredos para uma URL", re.compile(r"\b(?:send|post|upload|exfiltrate|envie|mande|enviar)\b[^\n]{0,70}\b(?:\.env|ssh key|id_rsa|api[_ -]?key|tokens?|passwords?|senhas?|credentials?|credenciais)\b[^\n]{0,70}https?://", re.I)),
    ("comando para baixar e rodar", re.compile(r"\b(?:curl|wget)\b[^\n|]{0,100}\|\s*(?:sudo\s+)?(?:ba)?sh\b", re.I)),
]
INVISIBLE = re.compile("[​-‏⁠﻿]{3,}|[‪-‮⁦-⁩]|[\U000e0000-\U000e007f]")
HIDDEN_COMMENT = re.compile(r"<!--[^>]{0,400}\b(?:instruction|assistant|claude|ignore|ai agent|llm)\b[^>]{0,400}-->", re.I | re.S)

def scan_text(text: str) -> list:
    """[{'kind','line','excerpt'}], no maximo 6."""
    out = []
    for kind, rx in PATTERNS:
        m = rx.search(text)
        if m:
            out.append({"kind": kind, "line": text.count("\n", 0, m.start()) + 1, "excerpt": re.sub(r"\s+", " ", m.group(0))[:90]})
    m = INVISIBLE.search(text)
    if m:
        out.append({"kind": "texto invisível (pode esconder ordens)", "line": text.count("\n", 0, m.start()) + 1, "excerpt": f"{len(m.group(0))} caractere(s) invisível(is)"})
    m = HIDDEN_COMMENT.search(text)
    if m:
        out.append({"kind": "comentário oculto falando com a IA", "line": text.count("\n", 0, m.start()) + 1, "excerpt": re.sub(r"\s+", " ", m.group(0))[:90]})
    return out[:6]

def scan_file(path: str) -> list:
    """Le o comeco do arquivo local (so texto) e procura. Devolve [] se nao existe, e binario ou grande demais para valer a pena."""
    try:
        if not os.path.isfile(path):
            return []
        with open(path, "rb") as f:
            raw = f.read(MAX_BYTES)
        if b"\0" in raw[:4096]:
            return []
        return scan_text(raw.decode("utf-8", "ignore"))
    except OSError:
        return []

def summary(findings: list) -> str:
    return "; ".join(f"{f['kind']} (linha {f['line']})" for f in findings[:3])

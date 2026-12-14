"""Aviso de versao nova: consulta o ultimo release do GitHub, baixa o pacote do seu sistema e CONFERE a soma SHA-256 contra o SHA256SUMS.txt do release.

Isso garante que o arquivo veio inteiro e igual ao publicado; nao e uma assinatura digital do autor. So fala com api.github.com e github.com,
no maximo uma vez por dia, e da para desligar (check_updates = false)."""
import hashlib, json, os, pathlib, re, sys, urllib.request

API = "https://api.github.com/repos/DaviBernardosouzs/claude-pet/releases/latest"
UA = {"User-Agent": "claude-pet-updater"}

def _ver(s: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", s)[:3]) or (0,)

def current() -> str:
    from .main import version
    return version()

def newer(latest: str, now: str) -> bool:
    return _ver(latest) > _ver(now)

def platform_suffix() -> str:
    return "windows.zip" if sys.platform.startswith("win") else "macos.tar.gz" if sys.platform == "darwin" else "linux.tar.gz"

def fetch_latest(opener=urllib.request.urlopen) -> dict:
    with opener(urllib.request.Request(API, headers=UA), timeout=8) as r:
        j = json.loads(r.read().decode("utf-8"))
    assets = {a["name"]: a["browser_download_url"] for a in j.get("assets", [])}
    pkg = next((n for n in assets if n.endswith(platform_suffix())), "")
    return {"tag": j.get("tag_name", ""), "url": j.get("html_url", ""), "package": pkg, "package_url": assets.get(pkg, ""), "sums_url": assets.get("SHA256SUMS.txt", "")}

def expected_sum(sums_text: str, name: str) -> str:
    for line in sums_text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].lstrip("*") == name:
            return parts[0].lower()
    return ""

def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def download(info: dict, dest_dir, opener=urllib.request.urlopen) -> tuple:
    """Baixa o pacote e confere a soma. Devolve (caminho, ok, mensagem). Se a soma nao bater, apaga o arquivo."""
    dest = pathlib.Path(dest_dir) / info["package"]
    with opener(urllib.request.Request(info["sums_url"], headers=UA), timeout=15) as r:
        want = expected_sum(r.read().decode("utf-8", "replace"), info["package"])
    if not want:
        return dest, False, "o release não traz a soma de verificação deste pacote"
    with opener(urllib.request.Request(info["package_url"], headers=UA), timeout=60) as r, open(dest, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    got = sha256(dest)
    if got != want:
        dest.unlink(missing_ok=True)
        return dest, False, "a soma de verificação não bate: o arquivo foi apagado"
    return dest, True, "soma de verificação conferida"

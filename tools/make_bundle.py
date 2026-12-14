"""Monta o pacote de instalacao de um sistema: o instalador + o .whl do claude-pet + um LEIA-ME curto, num .tar.gz (Linux, macOS) ou .zip (Windows).

uso: python tools/make_bundle.py <linux|macos|windows> <pasta-com-o-whl> <pasta-de-saida>
"""
import io, pathlib, sys, tarfile, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILES = {"linux": ["install-linux.sh", "install-unix.sh"], "macos": ["install-macos.command", "install-unix.sh"], "windows": ["install-windows.cmd", "install-windows.ps1"]}
HOW = {"linux": "Abra um terminal nesta pasta e rode:\n    ./install-linux.sh",
       "macos": "De dois cliques em install-macos.command (ou, no Terminal, rode ./install-macos.command).\nSe o macOS bloquear por vir da internet:\n    xattr -d com.apple.quarantine install-macos.command install-unix.sh",
       "windows": "De dois cliques em install-windows.cmd."}

def version() -> str:
    import tomllib
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]

def readme(os_name: str, ver: str) -> str:
    return (f"claude-pet {ver} para {os_name}\n\n{HOW[os_name]}\n\n"
            "O instalador instala o pet numa pasta propria, oferece instalar o Claude Code se faltar, conecta o pet ao seu Claude Code, liga o inicio automatico e abre o pet.\n"
            "Opcoes: --yes (nao pergunta nada), --no-claude, --no-launch. No Windows: -Yes -NoClaude -NoLaunch.\nPara desinstalar: claude-pet uninstall\n")

def build(os_name: str, wheel_dir: pathlib.Path, out_dir: pathlib.Path) -> pathlib.Path:
    wheels = sorted(wheel_dir.glob("claude_pet-*.whl"))
    if not wheels:
        raise SystemExit(f"nenhum claude_pet-*.whl em {wheel_dir}")
    ver = version(); out_dir.mkdir(parents=True, exist_ok=True); top = f"claude-pet-{ver}-{os_name}"
    members = [(f"{top}/{n}", (ROOT / "installers" / n).read_bytes(), 0o755) for n in FILES[os_name]]
    members += [(f"{top}/{wheels[-1].name}", wheels[-1].read_bytes(), 0o644), (f"{top}/LEIA-ME.txt", readme(os_name, ver).encode("utf-8"), 0o644)]
    if os_name == "windows":
        path = out_dir / f"{top}.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data, _mode in members:
                z.writestr(name, data)
    else:
        path = out_dir / f"{top}.tar.gz"
        with tarfile.open(path, "w:gz") as t:
            for name, data, mode in members:
                ti = tarfile.TarInfo(name); ti.size = len(data); ti.mode = mode; ti.mtime = 0; t.addfile(ti, io.BytesIO(data))
    return path

if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in FILES:
        raise SystemExit(__doc__)
    print(build(sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])))

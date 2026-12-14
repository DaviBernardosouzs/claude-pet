"""Monta o pacote de instalacao de um sistema, num .tar.gz (Linux, macOS) ou .zip (Windows).

Pacote autonomo (padrao, NAO precisa de Python): o app feito pelo PyInstaller + o instalador + um LEIA-ME curto.
    python tools/make_bundle.py <linux|macos|windows> <pasta-com-o-whl> <pasta-de-saida> --app <dist/claude-pet>
Pacote com .whl (precisa de Python 3.11+): o instalador que cria um venv + o .whl.
    python tools/make_bundle.py <linux|macos|windows> <pasta-com-o-whl> <pasta-de-saida>
"""
import io, os, pathlib, sys, tarfile, zipfile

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

APP_FILES = {"linux": ("app-install.sh", "install-linux.sh"), "macos": ("app-install.sh", "install-macos.command"), "windows": ("app-install.ps1", "install-windows.ps1")}
APP_WRAP = {"linux": "#!/usr/bin/env bash\nexec bash \"$(dirname \"${BASH_SOURCE[0]}\")/install-app.sh\" \"$@\"\n",
            "macos": "#!/usr/bin/env bash\ncd \"$(dirname \"$0\")\"\nbash ./install-app.sh \"$@\"\nstatus=$?\nif [ -t 0 ] && [ -z \"${CI:-}\" ]; then echo; read -r -p \"Pressione Enter para fechar…\" _ ; fi\nexit $status\n"}
APP_README = {"linux": "Abra um terminal nesta pasta e rode:\n    ./install-linux.sh",
              "macos": "De dois cliques em install-macos.command (ou, no Terminal, rode ./install-macos.command).\nSe o macOS bloquear por vir da internet:\n    xattr -dr com.apple.quarantine .",
              "windows": "De dois cliques em install-windows.cmd."}

def build_app(os_name: str, app_dir: pathlib.Path, out_dir: pathlib.Path) -> pathlib.Path:
    """Pacote autonomo: a pasta do PyInstaller vai inteira, ao lado do instalador. Nao precisa de Python na maquina da pessoa."""
    ver = version(); out_dir.mkdir(parents=True, exist_ok=True); top = f"claude-pet-{ver}-{os_name}"
    exe = "claude-pet.exe" if os_name == "windows" else "claude-pet"
    if not (app_dir / exe).exists():
        raise SystemExit(f"{app_dir / exe} nao existe: rode o PyInstaller antes")
    members = []                                       # (nome, dados, modo)
    for f in sorted(p for p in app_dir.rglob("*") if p.is_file() or p.is_symlink()):
        rel = f.relative_to(app_dir).as_posix()
        mode = 0o755 if (f.stat().st_mode & 0o111) else 0o644
        members.append((f"{top}/claude-pet/{rel}", f, mode))
    ins = (ROOT / "installers" / APP_FILES[os_name][0]).read_bytes()
    readme = (f"claude-pet {ver} para {os_name}\n\n{APP_README[os_name]}\n\n"
              "Este pacote ja traz tudo o que o pet precisa: nao e preciso instalar Python.\n"
              "O instalador copia o app para uma pasta propria, oferece instalar o Claude Code se faltar, conecta o pet ao seu Claude Code, liga o inicio automatico e abre o pet.\n"
              "Opcoes: --yes (nao pergunta nada), --no-claude, --no-launch. No Windows: -Yes -NoClaude -NoLaunch.\nPara desinstalar: claude-pet uninstall\n").encode("utf-8")
    extra = [(f"{top}/LEIA-ME.txt", readme, 0o644)]
    if os_name == "windows":
        extra += [(f"{top}/install-windows.ps1", ins, 0o644),
                  (f"{top}/install-windows.cmd", (ROOT / "installers" / "install-windows.cmd").read_bytes(), 0o644)]
        path = out_dir / f"{top}.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, src, _m in members:
                z.write(src, name)
            for name, data, _m in extra:
                z.writestr(name, data)
    else:
        extra += [(f"{top}/install-app.sh", ins, 0o755), (f"{top}/{APP_FILES[os_name][1]}", APP_WRAP[os_name].encode("utf-8"), 0o755)]
        path = out_dir / f"{top}.tar.gz"
        with tarfile.open(path, "w:gz") as t:
            for name, src, mode in members:
                if src.is_symlink():
                    ti = tarfile.TarInfo(name); ti.type = tarfile.SYMTYPE; ti.linkname = os.readlink(src); ti.mode = 0o755; ti.mtime = 0; t.addfile(ti)
                else:
                    ti = tarfile.TarInfo(name); ti.size = src.stat().st_size; ti.mode = mode; ti.mtime = 0
                    with open(src, "rb") as fh:
                        t.addfile(ti, fh)
            for name, data, mode in extra:
                ti = tarfile.TarInfo(name); ti.size = len(data); ti.mode = mode; ti.mtime = 0; t.addfile(ti, io.BytesIO(data))
    return path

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
    args = sys.argv[1:]
    app = None
    if "--app" in args:
        i = args.index("--app"); app = pathlib.Path(args[i + 1]); del args[i:i + 2]
    if len(args) != 3 or args[0] not in FILES:
        raise SystemExit(__doc__)
    print(build_app(args[0], app, pathlib.Path(args[2])) if app else build(args[0], pathlib.Path(args[1]), pathlib.Path(args[2])))

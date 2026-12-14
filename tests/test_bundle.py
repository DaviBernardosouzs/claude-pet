import sys, tarfile, zipfile, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
import make_bundle

def test_bundles_contain_installer_wheel_and_exec_bits(tmp_path):
    w = tmp_path / "w"; w.mkdir(); (w / "claude_pet-9.9.9-py3-none-any.whl").write_bytes(b"whl")
    ver = make_bundle.version()
    lin = make_bundle.build("linux", w, tmp_path / "o")
    with tarfile.open(lin) as t:
        names = {m.name: m for m in t.getmembers()}
        top = f"claude-pet-{ver}-linux"
        assert set(names) == {f"{top}/install-linux.sh", f"{top}/install-unix.sh", f"{top}/claude_pet-9.9.9-py3-none-any.whl", f"{top}/LEIA-ME.txt"}
        assert names[f"{top}/install-linux.sh"].mode & 0o111 and not names[f"{top}/claude_pet-9.9.9-py3-none-any.whl"].mode & 0o111        # instalador executavel
        assert b"./install-linux.sh" in t.extractfile(names[f"{top}/LEIA-ME.txt"]).read()
    mac = make_bundle.build("macos", w, tmp_path / "o")
    with tarfile.open(mac) as t:
        assert any(m.name.endswith("install-macos.command") and m.mode & 0o111 for m in t.getmembers())
    win = make_bundle.build("windows", w, tmp_path / "o")
    assert win.suffix == ".zip" and {n.split("/")[-1] for n in zipfile.ZipFile(win).namelist()} == {"install-windows.cmd", "install-windows.ps1", "claude_pet-9.9.9-py3-none-any.whl", "LEIA-ME.txt"}

def test_installers_prefer_the_wheel_next_to_them():
    root = pathlib.Path(__file__).resolve().parent.parent / "installers"
    assert 'ls "$HERE"/claude_pet-*.whl' in (root / "install-unix.sh").read_text(encoding="utf-8")
    assert 'Filter "claude_pet-*.whl"' in (root / "install-windows.ps1").read_text(encoding="utf-8")

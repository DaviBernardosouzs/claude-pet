import sys
import pytest
from claude_pet.computer import keys, quartz, winput

def test_every_key_name_has_a_code_on_windows_and_mac():
    assert not (keys.NAMES - set(winput.VK))                        # todo nome conhecido existe no Windows
    assert keys.NAMES - set(quartz.KC) <= {"insert"}                # o Mac nao tem a tecla Insert
    assert keys.normalize("Cmd+Shift+T") == ["super", "shift", "t"] and keys.normalize("Return") == ["enter"]
    with pytest.raises(ValueError):
        keys.normalize("ctrl+nada")

def test_windows_extended_keys_flagged():
    assert {"left", "delete", "super"} <= winput.EXTENDED and "a" not in winput.EXTENDED

@pytest.mark.skipif(not sys.platform.startswith("win"), reason="so no Windows")
def test_windows_pointer_really_moves():
    from claude_pet.computer.winput import Virtual
    import ctypes
    v = Virtual(); w, h = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
    v.move(0.25, 0.75); x, y = v.cursor()
    assert abs(x - w * 0.25) <= 3 and abs(y - h * 0.75) <= 3, (x, y, w, h)
    v.click("left"); v.scroll(1); v.keys("shift")                    # nao levantam erro

@pytest.mark.skipif(sys.platform != "darwin", reason="so no macOS")
def test_mac_pointer_really_moves():
    from claude_pet.computer import available
    ok, why = available()
    if not ok:
        pytest.skip(why)                                            # sem permissao de Acessibilidade (ex.: maquina de CI)
    from claude_pet.computer.quartz import Virtual
    v = Virtual(); v.move(0.25, 0.75); x, y = v.cursor()
    assert abs(x - v.w * 0.25) <= 3 and abs(y - v.h * 0.75) <= 3, (x, y, v.w, v.h)

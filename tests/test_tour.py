from types import SimpleNamespace

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from claude_pet import tour
from claude_pet.settings import Settings


def _fake_pet(saved):
    rects = {k: QRect(400, 300, 200, 80) for k in ("chat", "chips", "input", "menu")}
    chat = SimpleNamespace(_pinned=False, isVisible=lambda: False, show_near=lambda x, y: None, hide=lambda: None,
                           tour_rects=lambda: rects, frameGeometry=lambda: QRect(300, 100, 440, 600))
    st = Settings(); st.save = lambda: saved.append(True)
    return SimpleNamespace(tour=False, chat=chat, settings=st, bubble=SimpleNamespace(say=lambda *a: None), set_mode=lambda *a: None,
                           x_center=lambda: 500, y=lambda: 700, frameGeometry=lambda: QRect(450, 800, 96, 114))


def test_tour_walks_all_steps_and_marks_done():
    app = QApplication.instance() or QApplication([])
    saved = []; pet = _fake_pet(saved)
    t = tour.Tour(pet); t.start()
    assert pet.tour is True and t.i == 0
    for _ in range(len(tour.STEPS) - 1):
        t.advance()
    assert t.i == len(tour.STEPS) - 1 and t.next_b.text() == "Começar a usar"
    t.advance()
    assert pet.tour is False and pet.settings.tour_done is True and saved


def test_skip_ends_tour_and_back_stops_at_first_step():
    app = QApplication.instance() or QApplication([])
    pet = _fake_pet([]); t = tour.Tour(pet); t.start()
    t.go(-3); assert t.i == 0 and not t.back_b.isVisibleTo(t)
    t.skip_b.click(); assert pet.settings.tour_done is True

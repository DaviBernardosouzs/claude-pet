import datetime as dt
from claude_pet.schedules import Schedule, describe, is_due, next_occurrence, prev_occurrence, valid_time, when_text

def S(**kw):
    base = dict(id="1", name="n", prompt="p", cwd="/x", project="x", kind="daily", time="08:00")
    base.update(kw); return Schedule(**base)

D = lambda s: dt.datetime.fromisoformat(s)   # 2026-12-13 e domingo

def test_valid_time():
    assert valid_time("08:00") and valid_time("23:59") and not valid_time("24:00") and not valid_time("8h") and not valid_time("")

def test_daily_next_is_tomorrow_when_already_past():
    assert next_occurrence(S(), D("2026-12-13 09:00")) == D("2026-12-14 08:00")
    assert next_occurrence(S(), D("2026-12-13 07:00")) == D("2026-12-13 08:00")

def test_weekdays_skip_weekend():
    assert next_occurrence(S(kind="weekdays"), D("2026-12-13 09:00")) == D("2026-12-14 08:00")       # domingo -> segunda
    assert next_occurrence(S(kind="weekdays"), D("2026-12-11 09:00")) == D("2026-12-14 08:00")       # sexta depois da hora -> segunda

def test_weekly_specific_days():
    s = S(kind="weekly", days=[4])                                                                    # sexta
    assert next_occurrence(s, D("2026-12-13 09:00")) == D("2026-12-18 08:00")

def test_once_future_then_done():
    s = S(kind="once", date="2026-12-14")
    assert next_occurrence(s, D("2026-12-13 09:00")) == D("2026-12-14 08:00")
    s.last_run = 1.0
    assert next_occurrence(s, D("2026-12-13 09:00")) is None

def test_due_only_once_per_occurrence():
    s = S()
    now = D("2026-12-13 08:00:30")
    assert is_due(s, now)
    s.last_run = now.timestamp()
    assert not is_due(s, now + dt.timedelta(seconds=20))

def test_not_due_before_time():
    assert not is_due(S(), D("2026-12-13 07:59"))

def test_catch_up_window():
    s = S()
    assert is_due(s, D("2026-12-13 11:00"))                  # 3 h depois: ainda roda ao abrir o pet
    assert not is_due(s, D("2026-12-13 15:00"))              # 7 h depois: perdeu, espera o proximo

def test_disabled_never_due():
    assert not is_due(S(enabled=False), D("2026-12-13 08:01"))

def test_once_due_then_not_again():
    s = S(kind="once", date="2026-12-13")
    assert is_due(s, D("2026-12-13 08:05"))
    s.last_run = D("2026-12-13 08:05").timestamp()
    assert not is_due(s, D("2026-12-13 08:10"))

def test_text():
    assert describe(S()) == "todo dia às 08:00"
    assert describe(S(kind="weekly", days=[0, 4])) == "toda seg, sex às 08:00"
    assert when_text(D("2026-12-14 08:00"), D("2026-12-13 09:00")) == "amanhã 08:00"
    assert when_text(D("2026-12-13 20:00"), D("2026-12-13 09:00")) == "hoje 20:00"

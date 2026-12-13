import datetime as dt, time
from claude_pet import stats
from claude_pet.tasks import Task

def mk(days_ago, secs, cost, files, committed="", today=dt.date(2026, 12, 13)):
    end = dt.datetime.combine(today - dt.timedelta(days=days_ago), dt.time(15, 0)).timestamp()
    return Task(id=str(days_ago), title="t", prompt="p", cwd="/x", project="x", status="done", started=end - secs, finished=end, cost=cost, changes=[{"path": f"f{i}"} for i in range(files)], committed=committed)

def test_week_groups_by_day_and_totals():
    today = dt.date(2026, 12, 13)
    tasks = [mk(0, 600, 0.5, 3, "abc"), mk(0, 60, 0.1, 0), mk(2, 120, 0.2, 1), mk(9, 999, 9.0, 9)]       # o de 9 dias atras fica fora
    tasks.append(Task(id="f", title="t", prompt="p", cwd="/x", project="x", status="failed", finished=time.time()))
    sess = [dt.datetime.combine(today, dt.time(9)).timestamp(), dt.datetime.combine(today - dt.timedelta(days=1), dt.time(9)).timestamp()]
    days = stats.week(tasks, sess, today=today)
    assert len(days) == 7 and days[-1].date == today and days[0].date == today - dt.timedelta(days=6)
    d = days[-1]; assert (d.tasks, d.files, d.approved, d.chats) == (2, 3, 1, 1) and round(d.seconds) == 660
    t = stats.total(days); assert (t.tasks, t.files, t.chats) == (3, 4, 2) and round(t.cost, 2) == 0.8
    assert stats.hm(660) == "11 min" and stats.hm(4000) == "1h06"

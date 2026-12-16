from datetime import datetime, timedelta
import pytest
import bot
import scheduler
from permissions import PermissionManager


def test_next_run():
    t = datetime(2026, 10, 28, 10, 0)
    assert scheduler.next_run("every 30m", t) == t + timedelta(minutes=30)
    assert scheduler.next_run("daily 09:00", t) == datetime(2026, 10, 29, 9, 0)   # 今天已过，排到明天
    assert scheduler.next_run("daily 11:30", t) == datetime(2026, 10, 28, 11, 30)
    for bad in ("every 1m", "daily 25:00", "每天九点"):
        with pytest.raises(ValueError):
            scheduler.next_run(bad, t)


def test_no_catch_up_and_preauth(tmp_path):
    now = [datetime(2026, 10, 28, 8, 0)]
    s = scheduler.Scheduler(tmp_path / "t.json", now=lambda: now[0])
    task = s.add("every 1h", "看看", chat_id=1, allow={"fetch_url"})
    with pytest.raises(ValueError):
        s.add("every 1h", "x", 1, allow={"run_shell"})     # run_shell 不能预授权
    now[0] = datetime(2026, 10, 28, 13, 5)                  # 停机 5 小时
    assert len(s.due()) == 1                                # 只到期一次，不是五次
    s.mark_started(task)
    assert s.due() == [] and task["next_run"] == "2026-10-28T14:05:00"


def test_task_cannot_schedule_tasks_or_shell():
    pm = PermissionManager(ask=scheduler.make_task_ask({"allow": ["fetch_url"]}))
    assert pm.check("fetch_url", {"url": "https://x"}).allowed          # 预授权过
    assert not pm.check("run_shell", {"command": "ls"}).allowed         # 没有人能确认
    assert not pm.check("schedule_task", {"spec": "every 5m", "prompt": "x"}).allowed
    assert pm.check("read_file", {"path": "a.txt"}).allowed             # SAFE 照常放行


def test_heartbeat_task_input_and_format(tmp_path):
    now = datetime(2026, 10, 28, 8, 0)
    s = scheduler.Scheduler(tmp_path / "t.json", now=lambda: now)
    hb = s.add("every 10m", "检查磁盘", chat_id=1, kind="heartbeat")
    normal = s.add("every 10m", "生成日报", chat_id=1, kind="task")

    hb_input = scheduler.task_input(hb)
    normal_input = scheduler.task_input(normal)

    assert scheduler.HEARTBEAT_PROMPT in hb_input
    assert "检查磁盘" in hb_input
    assert "生成日报" in normal_input
    assert scheduler.HEARTBEAT_OK not in normal_input

    assert "[心跳] " in scheduler.format_tasks([hb])
    assert "[心跳] " not in scheduler.format_tasks([normal])


@pytest.mark.parametrize(
    "kind, reply, should_send",
    [
        ("heartbeat", "HEARTBEAT_OK", False),
        ("heartbeat", "  HEARTBEAT_OK\n", False),
        ("heartbeat", "发现异常：磁盘使用率 95%", True),
        ("heartbeat", "HEARTBEAT_OK 但有新日志", True),
        ("task", "HEARTBEAT_OK", True),
    ],
)
def test_heartbeat_dispatch_policy(tmp_path, monkeypatch, kind, reply, should_send):
    now = [datetime(2026, 10, 28, 8, 0)]
    s = scheduler.Scheduler(tmp_path / "t.json", now=lambda: now[0])
    task = s.add("every 10m", "检查磁盘", chat_id=42, kind=kind)
    now[0] += timedelta(minutes=10)

    monkeypatch.setattr(scheduler, "get_scheduler", lambda: s)

    seen_runs = []

    def fake_run(session, user_input, client):
        seen_runs.append((session, user_input))
        return reply

    sent = []

    class FakeTG:
        def send(self, chat_id, text):
            sent.append((chat_id, text))

    monkeypatch.setattr(bot, "run", fake_run)
    bot.run_due_task(FakeTG(), client=object())

    assert len(seen_runs) == 1
    session, user_input = seen_runs[0]
    assert session.persist is False
    assert (scheduler.HEARTBEAT_OK in user_input) is (kind == "heartbeat")
    assert s.due() == []

    if should_send:
        assert len(sent) == 1
        assert sent[0][0] == 42
        assert task["id"] in sent[0][1]
        assert reply in sent[0][1]
    else:
        assert sent == []


def test_heartbeat_error_notifies_and_advances(tmp_path, monkeypatch):
    now = [datetime(2026, 10, 28, 8, 0)]
    s = scheduler.Scheduler(tmp_path / "t.json", now=lambda: now[0])
    task = s.add("every 10m", "检查磁盘", chat_id=99, kind="heartbeat")
    now[0] += timedelta(minutes=10)

    monkeypatch.setattr(scheduler, "get_scheduler", lambda: s)

    def boom(session, user_input, client):
        raise RuntimeError("网络超时")

    sent = []

    class FakeTG:
        def send(self, chat_id, text):
            sent.append((chat_id, text))

    monkeypatch.setattr(bot, "run", boom)
    bot.run_due_task(FakeTG(), client=object())

    assert len(sent) == 1
    assert sent[0][0] == 99
    assert task["id"] in sent[0][1]
    assert "RuntimeError: 网络超时" in sent[0][1]
    assert s.due() == []

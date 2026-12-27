"""대화 횟수 제한을 Solar와 DB 없이 확인합니다."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import chat
import limits
import main

client = TestClient(main.app)
BODY = {"messages": [{"role": "user", "text": "지금 경복궁 가도 돼?"}]}


@pytest.fixture
def solar_calls(monkeypatch):
    calls = []

    def invoke(state):
        calls.append(state["question"])
        return {"replies": [{"text": "답"}]}

    monkeypatch.setattr(chat.chat_graph, "invoke", invoke)
    return calls


@pytest.fixture
def clock(monkeypatch):
    """now를 바꿔 시간이 지난 것처럼 만듭니다."""
    class Clock(datetime):
        value = datetime(2026, 12, 27, 14, 0)

        @classmethod
        def now(cls, tz=None):
            return cls.value

    monkeypatch.setattr(limits, "datetime", Clock)
    return Clock


def ask(address="1.1.1.1", **headers):
    return client.post("/chat", json=BODY, headers={"x-client-address": address, **headers})


def test_minute_limit_blocks_before_solar(solar_calls, clock):
    assert [ask().status_code for _ in range(limits.MINUTE_LIMIT)] == [200] * limits.MINUTE_LIMIT
    blocked = ask()
    assert blocked.status_code == 429
    assert blocked.json() == {"detail": limits.MESSAGES["minute"], "canRetry": True}
    assert len(solar_calls) == limits.MINUTE_LIMIT
    assert ask("2.2.2.2").status_code == 200  # 다른 사람은 물어볼 수 있습니다
    clock.value = datetime(2026, 12, 27, 14, 1)
    assert ask().status_code == 200


def test_day_limit_resets_tomorrow(solar_calls, clock, monkeypatch):
    monkeypatch.setattr(limits, "DAY_LIMIT", 2)
    assert [ask().status_code for _ in range(3)] == [200, 200, 429]
    assert ask().json() == {"detail": limits.MESSAGES["day"], "canRetry": False}
    clock.value = datetime(2026, 12, 28, 0, 0)
    assert ask().status_code == 200
    assert all(bucket.startswith("2026-12-28") for bucket, _ in limits._memory)  # 지난 기록은 지웁니다


def test_blocked_questions_do_not_use_up_the_total(solar_calls, clock, monkeypatch):
    monkeypatch.setattr(limits, "DAY_LIMIT", 1)
    monkeypatch.setattr(limits, "TOTAL_LIMIT", 2)
    assert [ask().status_code for _ in range(5)] == [200, 429, 429, 429, 429]
    assert ask("2.2.2.2").status_code == 200
    assert ask("3.3.3.3").json()["detail"] == limits.MESSAGES["total"]


def test_bad_question_is_not_counted(solar_calls):
    client.post("/chat", json={"messages": [{"role": "user", "text": " "}]})
    assert not limits._memory


def test_address_is_not_stored(solar_calls):
    ask("203.0.113.7")
    assert "203.0.113.7" not in str(limits._memory)
    assert limits.client_id("203.0.113.7", "2026-12-27") != limits.client_id("203.0.113.7", "2026-12-28")


def test_only_the_web_server_can_ask(solar_calls, monkeypatch):
    monkeypatch.setenv("CHAT_PROXY_SECRET", "test-secret")
    assert ask().status_code == 403
    assert ask(**{"x-chat-secret": "wrong"}).status_code == 403
    assert not solar_calls
    assert ask(**{"x-chat-secret": "test-secret"}).status_code == 200


def test_deployed_server_needs_secret(solar_calls, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    assert ask().status_code == 503
    assert not solar_calls


def test_db_failure_still_counts_in_memory(solar_calls, clock, monkeypatch):
    def fail(steps, today):
        raise ConnectionError

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("CHAT_PROXY_SECRET", "test-secret")
    monkeypatch.setattr(limits, "_count_in_db", fail)
    codes = [ask(**{"x-chat-secret": "test-secret"}).status_code for _ in range(limits.MINUTE_LIMIT + 1)]
    assert codes == [200] * limits.MINUTE_LIMIT + [429]

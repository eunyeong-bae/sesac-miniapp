import pytest

import main  # noqa: F401  맨 위 폴더의 파일을 찾을 수 있게 먼저 부릅니다
import limits


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    """테스트마다 횟수를 0에서 시작하고, 내 컴퓨터처럼 메모리에 셉니다."""
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("CHAT_PROXY_SECRET", raising=False)
    limits._memory.clear()

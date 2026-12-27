"""대화 호출 횟수 제한입니다. 질문마다 Solar 요금이 들어 답을 만들기 전에 셉니다.

배포한 서버는 여러 대로 나뉘고 자주 꺼지므로 Supabase에 셉니다. 내 컴퓨터에서는 메모리에 셉니다.
"""
import asyncio
import hashlib
import hmac
import logging
import os
from collections import Counter
from datetime import datetime
from functools import lru_cache
from threading import Lock
from zoneinfo import ZoneInfo

from sqlalchemy import text

import rag

logger = logging.getLogger(__name__)

MINUTE_LIMIT = 6  # 한 사람이 1분 동안
DAY_LIMIT = 40  # 한 사람이 하루 동안
TOTAL_LIMIT = 300  # 모든 사람이 하루 동안. 요금이 이만큼을 넘지 않게 합니다
TABLE = "outing_chat_usage"
DB_SECONDS = 5

# 한도에 이르면 늘리지 않고 아무 행도 돌려주지 않습니다. 한 문장이라 동시에 물어도 한도를 넘지 않습니다.
COUNT_SQL = f"""
INSERT INTO {TABLE} AS used (bucket, client, count) VALUES (:bucket, :client, 1)
ON CONFLICT (bucket, client) DO UPDATE SET count = used.count + 1 WHERE used.count < :limit
RETURNING count
"""
CLEAN_SQL = f"DELETE FROM {TABLE} WHERE bucket < :today"

MESSAGES = {
    "minute": "질문이 조금 빨라요. 1분 뒤에 다시 물어봐 주세요.",
    "day": "오늘 대화로 물어볼 수 있는 횟수를 다 썼어요. 같은 와이파이를 쓰는 사람과 함께 세고, 내일 다시 물어볼 수 있어요. "
    "장소와 행사는 홈에서 계속 볼 수 있어요.",
    "total": "오늘 준비한 대화를 모두 썼어요. 내일 다시 물어봐 주세요. 장소와 행사는 홈에서 계속 볼 수 있어요.",
}


class LimitReached(Exception):
    def __init__(self, kind):
        super().__init__(MESSAGES[kind])
        self.can_retry = kind == "minute"  # 오늘은 더 물을 수 없으면 다시 묻기 버튼을 보여 주지 않습니다


def is_deployed():
    return bool(os.getenv("VERCEL"))


def client_id(address, today):
    """IP 주소를 저장하지 않도록, 날마다 바뀌고 되돌릴 수 없는 글자로 바꿉니다."""
    secret = os.getenv("CHAT_PROXY_SECRET", "").strip()
    return hmac.new(secret.encode(), f"{today}|{address}".encode(), hashlib.sha256).hexdigest()[:32]


def _steps(address, now, today):
    """(종류, 기간, 누구, 한도) 목록입니다. 전체 횟수는 앞의 둘을 통과했을 때만 셉니다."""
    client = client_id(address, today)
    return [
        ("minute", f"{now:%Y-%m-%dT%H:%M}", client, MINUTE_LIMIT),
        ("day", today, client, DAY_LIMIT),
        ("total", today, "all", TOTAL_LIMIT),
    ]


_memory = Counter()
_lock = Lock()


def _count_in_memory(steps, today):
    with _lock:
        for key in [key for key in _memory if key[0] < today]:
            del _memory[key]
        for kind, bucket, client, limit in steps:
            if _memory[bucket, client] >= limit:
                raise LimitReached(kind)
        _memory.update((bucket, client) for _, bucket, client, _ in steps)


async def count_steps(connection, steps, today):
    """connection의 트랜잭션 안에서 셉니다. 하나라도 한도에 이르면 오류를 내서 앞에서 센 것도 되돌립니다."""
    for kind, bucket, client, limit in steps:
        result = await connection.execute(text(COUNT_SQL), {"bucket": bucket, "client": client, "limit": limit})
        count = result.scalar()
        if count is None:
            raise LimitReached(kind)
        if kind == "total" and count == 1:  # 그날의 첫 질문에서 지난 기록을 지웁니다
            await connection.execute(text(CLEAN_SQL), {"today": today})


@lru_cache(maxsize=1)
def _engine():
    return rag._connect()


def _count_in_db(steps, today):
    engine = _engine()

    async def run():
        async with asyncio.timeout(DB_SECONDS):
            async with engine._pool.begin() as connection:
                await count_steps(connection, steps, today)

    engine._run_as_sync(run())


def use_chat(address):
    """질문 하나를 셉니다. 한도를 넘으면 LimitReached를 냅니다."""
    now = datetime.now(ZoneInfo("Asia/Seoul"))
    today = f"{now:%Y-%m-%d}"
    steps = _steps(address, now, today)
    if is_deployed():
        try:
            return _count_in_db(steps, today)
        except LimitReached:
            raise
        except Exception as error:  # DB가 쉬고 있어도 대화는 되도록, 이 서버의 메모리에라도 셉니다
            logger.error("대화 횟수를 DB에 세지 못함: %s", type(error).__name__)
    _count_in_memory(steps, today)

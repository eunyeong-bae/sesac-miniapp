"""대화 횟수를 세는 테이블을 Supabase에 만듭니다. 배포하기 전에 한 번만 실행합니다. 이미 있으면 그대로 둡니다.

실행: cd api && uv run python prepare_limit.py
"""
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
load_dotenv(ROOT_DIR / ".env")

import rag  # noqa: E402
from limits import TABLE  # noqa: E402

COLUMNS = "(bucket text NOT NULL, client text NOT NULL, count integer NOT NULL, PRIMARY KEY (bucket, client))"


def main():
    engine = rag._connect()

    async def run():
        async with engine._pool.begin() as connection:
            await connection.execute(text(f"CREATE TABLE IF NOT EXISTS public.{TABLE} {COLUMNS}"))
            # 웹 API로 읽고 쓸 수 없게 행 보안(RLS)을 켭니다.
            await connection.execute(text(f"ALTER TABLE public.{TABLE} ENABLE ROW LEVEL SECURITY"))

    engine._run_as_sync(run())
    print(f"{TABLE} 테이블을 준비했습니다")


if __name__ == "__main__":
    main()

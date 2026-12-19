"""안내 문서를 Supabase에 적재합니다. 문서를 고칠 때마다 다시 실행합니다.

실행: uv run python load_guides.py
"""
from dotenv import load_dotenv
from langchain_postgres import Column
from sqlalchemy import text

import rag


def prepare_table(engine, vector_size):
    """테이블이 없을 때만 만들고, 웹 API로 읽고 쓸 수 없게 행 보안(RLS)을 켭니다."""

    async def run(sql):
        async with engine._pool.begin() as connection:
            result = await connection.execute(text(sql))
            return result.scalar() if result.returns_rows else None

    if engine._run_as_sync(run(f"SELECT to_regclass('public.{rag.TABLE}')::text")) is None:
        engine.init_vectorstore_table(
            table_name=rag.TABLE,
            vector_size=vector_size,
            metadata_columns=[Column("guide", "TEXT", nullable=False), Column("paragraph", "INTEGER", nullable=False)],
        )
    engine._run_as_sync(run(f"ALTER TABLE public.{rag.TABLE} ENABLE ROW LEVEL SECURITY"))


def main():
    load_dotenv(".env", override=True)
    chunks = rag.guide_chunks()
    prepare_table(rag._connect(), len(rag._embeddings().embed_query("크기 확인")))
    store = rag.get_store()
    for guide_id, guide in rag.GUIDES.items():
        # 벡터는 궁 이름을 붙인 글로 만들고, 테이블에는 원래 문단을 넣습니다.
        # 지운 뒤에 만들다 실패하면 앱이 빈 테이블을 찾게 되므로 벡터를 먼저 만듭니다.
        guide_chunks = [chunk for chunk in chunks if chunk.metadata["guide"] == guide_id]
        vectors = rag._embeddings().embed_documents([rag.search_text(chunk) for chunk in guide_chunks])
        # 문단 수가 줄어도 옛 문단이 남지 않게 그 문서의 행을 지우고 넣습니다.
        store.delete(filter={"guide": guide_id})
        store.add_embeddings(
            texts=[chunk.page_content for chunk in guide_chunks],
            embeddings=vectors,
            metadatas=[chunk.metadata for chunk in guide_chunks],
            ids=[rag.chunk_id(chunk) for chunk in guide_chunks],
        )
        print(f"{guide['title']}: {len(guide_chunks)}개")
    print(f"모두 {len(chunks)}개를 {rag.TABLE} 테이블에 적재했습니다")


if __name__ == "__main__":
    main()

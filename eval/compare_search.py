"""검색 방법을 비교합니다. Supabase 테이블은 건드리지 않고 메모리에서 유사도를 계산합니다.

실행: uv run python -m eval.compare_search
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor

from dotenv import load_dotenv

import rag

PARKS = ("여의도한강공원", "반포한강공원", "뚝섬한강공원", "망원한강공원", "잠실한강공원")
# 골든셋에 없는 장소와 표현으로 만든 검색 문장입니다. 값은 정답 문단이고 여럿이면 하나만 찾아도 됩니다.
PALACE_RULES = {
    "{} 돗자리 깔아도 되나요": ("palace-14",), "{} 강아지 데려가도 되나요": ("palace-13",),
    "{} 도시락 먹어도 되나요": ("palace-14",), "{} 흡연 가능한가요": ("palace-14",),
    "{} 예매 취소 환불": ("palace-15",), "{} 비 많이 오면 문 닫나요": ("palace-16",),
    "{} 한복 입으면 무료인가요": ("palace-11", "palace-10"),
}
PARK_RULES = {
    "{} 돗자리 깔아도 되나요": ("hangang-2",), "{} 강아지 데려가도 되나요": ("hangang-7",),
    "{} 고기 구워 먹어도 되나요": ("hangang-8",), "{} 낚시해도 되나요": ("hangang-14",),
    "{} 겨울에 텐트 쳐도 되나요": ("hangang-1",),
}


def guide_of(query):
    """검색 문장에 한쪽 장소만 나오면 그 문서를 돌려줍니다."""
    palace, hangang = bool(re.search(r"궁|종묘", query)), "한강" in query
    return None if palace == hangang else ("palace" if palace else "hangang")


def main():
    load_dotenv(".env", override=True)
    chunks = rag.guide_chunks()
    ids = [f"{chunk.metadata['guide']}-{chunk.metadata['paragraph']}" for chunk in chunks]
    embeddings = rag._embeddings()
    vectors = {
        "원래 문단": embeddings.embed_documents([chunk.page_content for chunk in chunks]),
        "궁 이름 넣은 문단": embeddings.embed_documents([rag.search_text(chunk) for chunk in chunks]),
    }

    saved = json.loads((rag.DATA_DIR.parent / "eval/results/before_1.json").read_text(encoding="utf-8"))["문항"]
    goldens = json.loads((rag.DATA_DIR.parent / "eval/golden_guide.json").read_text(encoding="utf-8"))
    golden_queries = [(row["검색 문장"], golden["doc_ids"], all) for row, golden in zip(saved, goldens) if golden["in_doc"]]
    variants = [
        (pattern.format(place), answer, any)
        for places, rules in ((rag.PALACE_NAMES, PALACE_RULES), (PARKS, PARK_RULES))
        for pattern, answer in rules.items() for place in places
    ]
    queries = golden_queries + variants
    with ThreadPoolExecutor(4) as pool:
        query_vectors = list(pool.map(embeddings.embed_query, [query for query, _, _ in queries]))

    def ranking(vector, documents, only):
        scores = [sum(a * b for a, b in zip(vector, document)) for document in documents]
        order = sorted(range(len(ids)), key=lambda index: -scores[index])
        return [ids[index] for index in order if only is None or ids[index].startswith(only)]

    print("| 문단 | 장소 필터 | 문단 수 | 골든셋 20 | 바꾼 문장 60 | 바꾼 문장 MRR |\n|---|---|---|---|---|---|")
    for text_name, documents in vectors.items():
        for use_filter in (False, True):
            ranked = [ranking(vector, documents, guide_of(query) if use_filter else None)
                      for vector, (query, _, _) in zip(query_vectors, queries)]
            for count in (4, 6):
                hits = [check(item in order[:count] for item in answer) for order, (_, answer, check) in zip(ranked, queries)]
                size = len(golden_queries)
                mrr = sum(1 / min(order.index(item) + 1 for item in answer) for order, (_, answer, _) in zip(ranked[size:], variants)) / len(variants)
                print(f"| {text_name} | {'씀' if use_filter else '안 씀'} | {count} | {sum(hits[:size])}/{size} | {sum(hits[size:])}/{len(variants)} | {mrr:.2f} |")
                missed = [query for hit, (query, _, _) in zip(hits, queries) if not hit]
                if count == 4 and missed:
                    print(f"<!-- 못 찾음: {missed[:8]} -->")


if __name__ == "__main__":
    main()

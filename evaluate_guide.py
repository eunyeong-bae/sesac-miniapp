"""골든셋으로 이용 안내 RAG를 코드로 채점합니다.

실행: uv run python evaluate_guide.py 이름      (결과는 eval/results/이름.json)
      이름 뒤에 --plain 을 붙이면 궁 이름을 붙이지 않은 벡터로 검색합니다(개선 전 방식).
검색은 data/ 문서로 메모리에서 합니다. 공개된 앱이 쓰는 Supabase 테이블을 바꾸지 않고 비교하기 위해서입니다.
챗봇과 같은 순서(질문 분류 → 검색 → 답변)로 돌리고, 기준 시각은 골든셋의 now로 고정합니다.
"""
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from openai import RateLimitError

import core
import rag
from chat_graph import guide_graph

EVAL_DIR = Path(__file__).resolve().parent / "eval"
WAITS = (5, 10, 20, 40)  # 요청 한도(429)에 걸렸을 때 차례로 기다릴 초


def retry(function, *args):
    for wait in WAITS:
        try:
            return function(*args)
        except RateLimitError:
            time.sleep(wait)
    return function(*args)


class MemoryStore:
    """Supabase 테이블 대신 쓰는 검색기입니다. 코사인 거리로 가까운 문단을 찾습니다."""

    def __init__(self, plain=False):
        self.embeddings = rag._embeddings()
        self.chunks = rag.guide_chunks()
        self.vectors = retry(self.embeddings.embed_documents, [
            chunk.page_content if plain else rag.search_text(chunk) for chunk in self.chunks
        ])
        self.saved = {}

    def similarity_search_with_score(self, question, k):
        if question not in self.saved:
            self.saved[question] = retry(self.embeddings.embed_query, question)
        query = self.saved[question]

        def distance(vector):
            dot = sum(a * b for a, b in zip(query, vector))
            return 1 - dot / (math.hypot(*query) * math.hypot(*vector))

        pairs = zip(self.chunks, map(distance, self.vectors))
        return sorted(pairs, key=lambda pair: pair[1])[:k]


def document_id(document):
    return f"{document.metadata['guide']}-{document.metadata['paragraph']}"


def run_golden(golden):
    """질문 하나를 챗봇과 같은 순서로 실행하고 채점합니다."""
    question = golden["input"]
    route = retry(core.route_question, [{"role": "user", "text": question}])
    row = {"id": golden["id"], "질문": question, "기능": route["action"], "검색": [], "근거": [], "답": ""}
    if route["action"] == "guide":
        result = retry(guide_graph.invoke, {
            "query": route["query"], "user_text": question, "now": datetime.fromisoformat(golden["now"]),
        })
        # 요금처럼 코드가 답하면 그래프가 검색을 건너뛰므로, 검색 점수를 위해 따로 찾습니다.
        documents = result["documents"] or [document for document, _ in retry(rag.search_guides, route["query"])]
        answer = result["answer"] or rag.NOT_FOUND_MESSAGE
        row.update({
            "검색 문장": route["query"],
            "검색": [document_id(document) for document in documents],
            "근거": [document_id(document) for document in result["evidence"]],
            "답": answer,
            "다시 찾음": result["rewrites"],
            "실시간도 조회": bool(route["live"]),
            "문맥": [document.page_content for document in documents],
        })
    refused = row["답"] == rag.NOT_FOUND_MESSAGE
    if golden["in_doc"]:
        wanted = set(golden["doc_ids"])
        ranks = [row["검색"].index(item) + 1 for item in wanted if item in row["검색"]]
        row["검색 성공"] = wanted <= set(row["검색"])
        row["순위 점수"] = 1 / min(ranks) if ranks else 0
        row["근거 정확"] = wanted <= set(row["근거"])
        row["결론 정확"] = not refused and all(any(word in row["답"] for word in group) for group in golden["has"])
    else:
        row["거절 정확"] = refused
    return row


METRICS = {
    "분류(문서 검색을 고름)": lambda row: row["기능"] == "guide",
    "검색 성공(정답 문단이 상위 4개에 모두 있음)": lambda row: row.get("검색 성공"),
    "순위 점수(MRR)": lambda row: row.get("순위 점수"),
    "근거 정확(정답 문단을 근거로 씀)": lambda row: row.get("근거 정확"),
    "결론 정확(답에 정답 값이 있음)": lambda row: row.get("결론 정확"),
    "거절 정확(문서에 없을 때)": lambda row: row.get("거절 정확"),
}


def main():
    arguments = [argument for argument in sys.argv[1:] if argument != "--plain"]
    label = arguments[0] if arguments else "latest"
    load_dotenv(".env", override=True)
    goldens = json.loads((EVAL_DIR / "golden_guide.json").read_text(encoding="utf-8"))
    rag._store = MemoryStore(plain="--plain" in sys.argv)
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(run_golden, goldens))

    scores = {}
    print(f"## {label}\n\n| 지표 | 점수 | 문항 수 |\n|---|---|---|")
    for name, pick in METRICS.items():
        values = [float(value) for value in map(pick, rows) if value is not None]
        scores[name] = round(sum(values) / len(values), 3)
        print(f"| {name} | {scores[name]:.2f} | {len(values)} |")
    print("\n점수가 깎인 문항")
    for row in rows:
        failed = [key for key in ("검색 성공", "근거 정확", "결론 정확", "거절 정확") if row.get(key) is False]
        if failed or row["기능"] != "guide":
            print(f"- {row['id']}. {row['질문']} | {row['기능']} | {failed} | 검색 {row['검색']} 근거 {row['근거']} | {row['답'][:120]}")

    path = EVAL_DIR / "results" / f"{label}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"점수": scores, "문항": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

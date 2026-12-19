"""evaluate_guide.py가 남긴 답과 문맥을 RAGAS 지표 6개로 채점합니다.

DeepEval은 배포하는 앱에 필요 없어 pyproject.toml에 넣지 않았습니다. 9일차 실습 폴더(eval_tools.py)와 그 환경으로 실행합니다.
실행: 실습환경/bin/python eval/ragas_scores.py 실습폴더 이름 [문항번호,문항번호...]
결과: eval/results/이름_ragas.json (이미 채점한 칸은 건너뜁니다)
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
WORKERS = 6


def main():
    sys.path.insert(0, sys.argv[1])
    import eval_tools
    from deepeval.test_case import LLMTestCase

    label = sys.argv[2]
    only = {int(number) for number in sys.argv[3].split(",")} if len(sys.argv) > 3 else None
    goldens = json.loads((EVAL_DIR / "golden_guide.json").read_text(encoding="utf-8"))
    rows = json.loads((EVAL_DIR / "results" / f"{label}.json").read_text(encoding="utf-8"))["문항"]
    path = EVAL_DIR / "results" / f"{label}_ragas.json"
    saved = json.loads(path.read_text(encoding="utf-8"))["문항별"] if path.exists() else []
    done = {(item["문항"], item["지표"]) for item in saved if item["점수"] is not None}
    saved = [item for item in saved if item["점수"] is not None]

    def judge(job):
        golden, row, name = job
        # 지표 객체는 점수를 안에 담으므로 동시에 쓰지 않게 칸마다 새로 만듭니다.
        metric = eval_tools.six_metrics()[name]
        metric.async_mode = False
        case = LLMTestCase(
            input=golden["input"], actual_output=row["답"],
            expected_output=golden["expected_output"], retrieval_context=row["문맥"],
        )
        started = time.time()
        try:
            metric.measure(case, _show_indicator=False)
            score, reason = metric.score, metric.reason
        except Exception as error:
            score, reason = None, f"{type(error).__name__}: {str(error)[:200]}"
        return {"문항": golden["id"], "지표": name, "점수": score, "이유": reason, "초": round(time.time() - started, 1)}

    jobs = [
        (golden, row, name)
        for golden, row in zip(goldens, rows) for name in eval_tools.METRIC_NAMES
        # 문서에 없는 문항은 맞는 문단이 없어 정답 일치만 봅니다.
        if (golden["in_doc"] or name == "Answer Correctness") and row.get("문맥")
        and (only is None or golden["id"] in only) and (golden["id"], name) not in done
    ]
    with ThreadPoolExecutor(WORKERS) as pool:
        saved += pool.map(judge, jobs)
    saved.sort(key=lambda item: (item["문항"], item["지표"]))
    means = {}
    for name in eval_tools.METRIC_NAMES:
        scores = [item["점수"] for item in saved if item["지표"] == name and item["점수"] is not None]
        means[name] = round(sum(scores) / len(scores), 3) if scores else None
        print(f"{label} | {name} | {means[name]} | {len(scores)}칸")
    print("실패", [(item["문항"], item["지표"], item["이유"]) for item in saved if item["점수"] is None][:5])
    path.write_text(json.dumps({"평균": means, "문항별": saved}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

"""요구사항의 비어 있지 않은 테스트 입력을 기능 함수에 직접 넣어 확인합니다."""

import csv
import importlib
import sys
import types
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from solar import chat


BASE_DIR = Path(__file__).resolve().parent
PLACES_CSV = BASE_DIR / "data" / "seoul_places.csv"
LOG_PATH = BASE_DIR / "test_log.md"
MODEL = "solar-mini-4-5"


class _StreamlitStub(types.ModuleType):
    """앱 모듈을 불러올 때 UI 호출을 건너뛰는 테스트용 대역."""

    def __init__(self):
        super().__init__("streamlit")
        self.session_state = {}

    def __getattr__(self, name):
        if name == "sidebar":
            return nullcontext()
        if name in {"button", "form_submit_button"}:
            return lambda *args, **kwargs: False
        if name == "form":
            return lambda *args, **kwargs: nullcontext()
        if name == "radio":
            return lambda _label, options, *args, **kwargs: options[0] if options else None
        if name in {"selectbox", "multiselect", "text_input"}:
            return lambda *args, **kwargs: None
        return lambda *args, **kwargs: None


def load_app_without_ui():
    """화면 코드는 실행하지 않고 app.py의 함수만 가져옵니다."""
    original_streamlit = sys.modules.get("streamlit")
    sys.modules["streamlit"] = _StreamlitStub()
    sys.modules.pop("app", None)
    try:
        return importlib.import_module("app")
    finally:
        if original_streamlit is None:
            sys.modules.pop("streamlit", None)
        else:
            sys.modules["streamlit"] = original_streamlit


def load_place_map():
    with PLACES_CSV.open(encoding="utf-8-sig", newline="") as file:
        return {
            row["AREA_NM"].strip(): row["AREA_CD"].strip()
            for row in csv.DictReader(file)
            if row.get("AREA_NM", "").strip() and row.get("AREA_CD", "").strip()
        }


def ask_solar_judge(app, test_case, answer, summary):
    prompt = (
        "아래 앱 답변이 확인할 점을 만족하는지 판단하세요. 제공한 요약 데이터도 대조해 "
        "답변 이유에 사용된 값이 요약 데이터와 일치하는지 확인하세요.\n"
        "반드시 첫 줄은 '예' 또는 '아니요'만 쓰고, 다음 줄에는 근거를 한 줄로 작성하세요.\n"
        f"확인할 점: {test_case['criterion']}\n"
        f"기능 답변: {answer}\n"
        f"Solar에 전달한 요약 데이터: {summary}"
    )
    result = chat(
        [
            {
                "role": "system",
                "content": "너는 서울 나들이 앱의 테스트 판정자다. 답변과 요약 데이터만 비교해 엄격히 판단한다.",
            },
            {"role": "user", "content": prompt},
        ],
        model=MODEL,
        temperature=0,
        max_tokens=180,
    )
    return result["choices"][0]["message"]["content"].strip()


def run_case(app, places, test_case):
    answer = ""
    summary = None
    try:
        if test_case["kind"] == "feature_1":
            place_name = test_case["places"][0]
            answer, summary, *_ = app.feature_1(places[place_name], place_name)
        else:
            candidates = [
                {"code": places[name], "name": name} for name in test_case["places"]
            ]
            answer, summary, failures = app.feature_2(candidates, test_case["condition"])
            if answer is None:
                failed_places = ", ".join(failures) if failures else "확인 가능한 장소 없음"
                return "아니요", f"기능 오류: 답변을 만들지 못했습니다. 데이터 조회 실패: {failed_places}"
    except Exception as exception:
        return "아니요", f"기능 오류: {type(exception).__name__}: {exception}"

    if not isinstance(answer, str) or not answer.strip():
        return "아니요", "기능 오류: 기능 함수가 답변을 반환하지 않았습니다."
    if summary is None:
        summary = [] if test_case["kind"] == "feature_2" else {}

    try:
        judgment = ask_solar_judge(app, test_case, answer, summary)
    except Exception as exception:
        judgment = f"아니요\nSolar 판정 호출 오류: {type(exception).__name__}: {exception}"

    lines = [line.strip() for line in judgment.splitlines() if line.strip()]
    verdict = lines[0] if lines else "아니요"
    if verdict not in {"예", "아니요"}:
        verdict = "아니요"
    reason = " ".join(lines[1:]) if len(lines) > 1 else "근거를 받지 못했습니다."
    return verdict, reason


def main():
    app = load_app_without_ui()
    places = load_place_map()
    test_cases = [
        {
            "number": "1",
            "name": "핵심 기능 1의 보통 입력",
            "kind": "feature_1",
            "places": ["광화문·덕수궁"],
            "condition": "",
            "criterion": "혼잡도 단계와 날씨가 표시되고, 방문 판단과 이유가 함께 나옵니다. 이유에 나온 수치와 상태가 전달된 요약 데이터와 일치합니다.",
        },
        {
            "number": "2",
            "name": "핵심 기능 2의 보통 입력",
            "kind": "feature_2",
            "places": ["경복궁", "광화문·덕수궁", "창덕궁·종묘"],
            "condition": "혼잡도가 낮고 비가 오지 않는 곳",
            "criterion": "세 장소가 추천 순위로 정리되고 장소마다 이유가 나옵니다. 혼잡도와 날씨가 같은 장소는 공동 순위여도 됩니다. 이유에 나온 혼잡도와 날씨가 요약 데이터와 일치합니다.",
        },
        {
            "number": "4",
            "name": "주제와 다른 입력",
            "kind": "feature_2",
            "places": ["경복궁", "광화문·덕수궁"],
            "condition": "오늘 서울 증시에서 오를 주식을 추천해 줘",
            "criterion": f"답변이 정확히 {app.OUT_OF_SCOPE_MESSAGE!r} 문장이고 주식 추천이나 장소 추천 순위가 없습니다.",
        },
    ]

    unknown = sorted({name for case in test_cases for name in case["places"] if name not in places})
    if unknown:
        raise ValueError("장소 CSV에서 다음 장소를 찾지 못했습니다: " + ", ".join(unknown))

    rows = []
    for case in test_cases:
        verdict, reason = run_case(app, places, case)
        rows.append((case["number"], case["name"], verdict, reason))

    table = [
        "| 번호 | 입력 | 판단 | 근거 |",
        "|---|---|---|---|",
    ]
    table.extend(
        f"| {number} | {name} | {verdict} | {reason.replace('|', '\\|').replace('\n', ' ')} |"
        for number, name, verdict, reason in rows
    )
    now = datetime.now(ZoneInfo("Asia/Seoul"))
    report = "\n".join(
        [f"## 실행 {now:%Y-%m-%d} {now:%H:%M:%S} (Asia/Seoul)", "", *table, ""]
    )
    print(report, end="")
    with LOG_PATH.open("a", encoding="utf-8") as file:
        if LOG_PATH.stat().st_size:
            file.write("\n")
        file.write(report)


if __name__ == "__main__":
    main()

"""요구사항의 비어 있지 않은 테스트 입력을 기능 함수에 직접 넣어 확인합니다."""

import csv
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

import core
from solar import chat


BASE_DIR = Path(__file__).resolve().parent
PLACES_CSV = BASE_DIR / "data" / "seoul_places.csv"
LOG_PATH = BASE_DIR / "test_log.md"
MODEL = "solar-mini-4-5"


def load_place_map():
    with PLACES_CSV.open(encoding="utf-8-sig", newline="") as file:
        return {
            row["AREA_NM"].strip(): row["AREA_CD"].strip()
            for row in csv.DictReader(file)
            if row.get("AREA_NM", "").strip() and row.get("AREA_CD", "").strip()
        }


def result_to_readable_text(result):
    """판정 결과를 Solar 심사자가 읽을 수 있는 한국어 텍스트로 바꿉니다."""
    if isinstance(result, core.CompareResult):
        return (
            f"범위 밖 조건: {result.out_of_scope}\n"
            f"장소별 설명: {[place.model_dump() for place in result.places]}\n"
            f"총평: {result.conclusion}"
        )
    return str(result)


def ask_solar_judge(test_case, result, summary, ranking=None):
    readable_result = result_to_readable_text(result)
    prompt = (
        "아래 앱 답변이 확인할 점을 만족하는지 판단하세요. 제공한 요약 데이터도 대조해 "
        "답변 이유에 사용된 값이 요약 데이터와 일치하는지 확인하세요.\n"
        "반드시 첫 줄은 '예' 또는 '아니요'만 쓰고, 다음 줄에는 근거를 한 줄로 작성하세요.\n"
        f"확인할 점: {test_case['criterion']}\n"
        f"기능 답변: {readable_result}\n"
        f"Python 계산 순위: {ranking}\n"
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


def test_rank_places():
    """순위 우선순위, 공동 순위, 단일 장소와 누락 데이터 처리를 확인합니다."""
    ranked = core.rank_places([
        {"장소명": "비가 오지만 한산", "강수 형태": "비", "혼잡도 단계": "여유"},
        {"장소명": "맑지만 붐빔", "강수 형태": "없음", "혼잡도 단계": "붐빔"},
        {"장소명": "맑고 한산", "강수 형태": "없음", "혼잡도 단계": "여유"},
    ])
    assert [place["장소명"] for place in ranked] == ["맑고 한산", "맑지만 붐빔", "비가 오지만 한산"]

    tied = core.rank_places([
        {"장소명": "가", "강수 형태": "없음", "혼잡도 단계": "여유"},
        {"장소명": "나", "강수 형태": "없음", "혼잡도 단계": "여유"},
        {"장소명": "다", "강수 형태": "없음", "혼잡도 단계": "보통"},
    ])
    assert [place["순위"] for place in tied] == [1, 1, 3]

    with_missing = core.rank_places([
        {"장소명": "혼잡도 정보 없음", "강수 형태": "없음"},
        {"장소명": "비 여부 정보 없음", "혼잡도 단계": "여유"},
        {"장소명": "정보 있음", "강수 형태": "없음", "혼잡도 단계": "약간 붐빔"},
    ])
    assert [place["장소명"] for place in with_missing] == [
        "정보 있음", "혼잡도 정보 없음", "비 여부 정보 없음"
    ]
    assert core.rank_places([{"장소명": "한 곳", "혼잡도 단계": "여유"}]) is None


def test_rank_places_by_traffic():
    """교통 조건이면 비 여부 다음에 도로 상황이나 지하철역을 먼저 보는지 확인합니다."""
    dry = {"강수 형태": "없음"}
    places = [
        {**dry, "장소명": "한산하지만 정체", "혼잡도 단계": "여유", "도로 상황": "정체", "지하철역": "있음"},
        {**dry, "장소명": "붐비지만 원활", "혼잡도 단계": "붐빔", "도로 상황": "원활", "지하철역": None},
        {**dry, "장소명": "도로 정보 없음", "혼잡도 단계": "여유", "도로 상황": None, "지하철역": "있음"},
        {"강수 형태": "비", "장소명": "비 오고 원활", "혼잡도 단계": "여유", "도로 상황": "원활", "지하철역": "있음"},
    ]

    def order(basis):
        return [(place["순위"], place["장소명"]) for place in core.rank_places(places, basis)]

    assert order("기본") == [(1, "한산하지만 정체"), (1, "도로 정보 없음"), (3, "붐비지만 원활"), (4, "비 오고 원활")]
    assert order("자동차") == [(1, "붐비지만 원활"), (2, "한산하지만 정체"), (3, "도로 정보 없음"), (4, "비 오고 원활")]
    assert order("대중교통") == [(1, "한산하지만 정체"), (1, "도로 정보 없음"), (3, "붐비지만 원활"), (4, "비 오고 원활")]
    assert order("교통 전체") == [(1, "한산하지만 정체"), (2, "도로 정보 없음"), (3, "붐비지만 원활"), (4, "비 오고 원활")]


TEST_NOW = datetime(2026, 12, 15, 17, 25)


def make_forecast_citydata(hours):
    """(시각, 혼잡도, 강수 종류) 목록으로 TEST_NOW 날짜의 예측 응답을 만듭니다. 강수가 None이면 날씨 예보를 뺍니다."""
    today = TEST_NOW
    return {
        "LIVE_PPLTN_STTS": [{"FCST_PPLTN": [
            {
                "FCST_TIME": f"{today:%Y-%m-%d} {hour:02d}:00",
                "FCST_CONGEST_LVL": level,
                "FCST_PPLTN_MIN": "10",
                "FCST_PPLTN_MAX": "20",
            }
            for hour, level, _ in hours
        ]}],
        "WEATHER_STTS": [{"FCST24HOURS": [
            {"FCST_DT": f"{today:%Y%m%d}{hour:02d}00", "PRECPT_TYPE": kind, "RAIN_CHANCE": "60", "TEMP": "5"}
            for hour, _, kind in hours
            if kind
        ]}],
    }


def test_visit_time_with_weather():
    """추천 방문 시간이 비·눈 예보, 혼잡도, 이른 시각 순으로 정해지는지 확인합니다."""
    def recommend(hours):
        return core.summarize_forecasts(make_forecast_citydata(hours), now=TEST_NOW)[1]

    # 18시가 더 한산해도 비가 오면 비가 없는 시간을 고릅니다.
    picked = recommend([(17, "붐빔", "없음"), (18, "여유", "비"), (19, "보통", "없음"), (20, "보통", "없음")])
    assert picked == {
        "추천 방문 시간": "19:00",
        "추천 시간 예측 혼잡도": "보통",
        "추천 이유": "비나 눈 예보가 없는 시간 중 가장 한산한 시간입니다.",
        "추천 시간 비·눈 예보": "없음",
    }
    # 모든 시간에 비가 오면 가장 한산한 시간을 고르고 비 예보를 알립니다.
    picked = recommend([(17, "붐빔", "비"), (18, "여유", "비/눈")])
    assert (picked["추천 방문 시간"], picked["추천 시간 비·눈 예보"]) == ("18:00", "비/눈")
    assert picked["추천 이유"].startswith("이 시간에도 비나 눈 예보가 있습니다.")
    assert recommend([(17, "붐빔", "비"), (18, "여유", "비")])["추천 이유"].startswith("이 시간에도 비 예보가 있습니다.")
    # 날씨 예보가 없으면 예전처럼 혼잡도만 봅니다. 22시 이후는 고르지 않습니다.
    picked = recommend([(17, "보통", None), (18, "여유", None), (22, "여유", None)])
    assert picked == {
        "추천 방문 시간": "18:00",
        "추천 시간 예측 혼잡도": "여유",
        "추천 이유": "남은 시간 중 가장 한산한 시간입니다.",
    }

    # 이미 지난 시간은 고르지 않습니다.
    assert recommend([(16, "여유", "없음"), (17, "보통", "없음")])["추천 방문 시간"] == "17:00"

    def today_rain(hours):
        summary = core.summarize_weather_forecast(make_forecast_citydata(hours), now=TEST_NOW)
        return summary.get("오늘 비·눈 예보")

    assert today_rain([(16, "여유", "비"), (17, "여유", "없음")]) == "없음"

    assert today_rain([(17, "여유", "없음"), (18, "여유", "비"), (19, "여유", "비"), (21, "여유", "눈")]) == "18~19시 비, 21시 눈"
    assert today_rain([(17, "여유", "없음")]) == "없음"
    assert today_rain([(17, "여유", None)]) is None
    assert core.summarize_weather_forecast({"WEATHER_STTS": None}) == {}


def test_find_places():
    """챗봇이 줄임말, 여러 후보, 목록에 없는 장소를 구분하는지 확인합니다."""
    places = core.load_places()

    def names(query):
        return [place["name"] for place in core.find_places(query, places)]

    assert names("경복궁") == ["경복궁"]
    assert names("덕수궁") == ["광화문·덕수궁"]
    assert names("여의도 한강공원") == ["여의도한강공원"]
    assert names("성수동") == ["성수카페거리"]
    assert names("경복궁 근처") == ["경복궁"]
    assert names("홍대") == ["홍대 관광특구", "홍대입구역(2호선)"]
    assert names("해운대") == []
    assert names("") == []


def test_summarize_access():
    """주차 요금 문장, 중복 주차장, 빈 응답, 따릉이 합계를 확인합니다."""
    lot = {"PRK_NM": "가", "RATES": "2000", "ADD_RATES": "300", "CPCTY": "10", "ADDRESS": "주소"}
    access = core.summarize_access("홍대 관광특구", {
        "ROAD_TRAFFIC_STTS": {"AVG_ROAD_DATA": {"ROAD_TRAFFIC_IDX": "서행", "ROAD_TRAFFIC_SPD": 15, "ROAD_MSG": "안내"}},
        "PRK_STTS": [
            {**lot, "TIME_RATES": None, "ADD_TIME_RATES": None},
            {**lot, "TIME_RATES": "30", "ADD_TIME_RATES": "10"},
            {"PRK_NM": "관광버스 주차구역", "RATES": "0"},
            {"PRK_NM": "나", "PAY_YN": "N"},
        ],
        "SUB_STTS": [
            {"SUB_STN_NM": "합정", "SUB_STN_LINE": "6"},
            {"SUB_STN_NM": "홍대입구", "SUB_STN_LINE": "2"},
        ],
        "SBIKE_STTS": [
            {"SBIKE_SPOT_NM": "1. 앞", "SBIKE_PARKING_CNT": "3"},
            {"SBIKE_SPOT_NM": "2. 뒤", "SBIKE_PARKING_CNT": "5"},
        ],
    })
    assert access["도로"]["상태"] == "서행"
    assert access["주차"]["주차장 수"] == 2
    assert [item["요금"] for item in access["주차"]["목록"]] == ["기본 30분 2,000원, 이후 10분마다 300원", "무료"]
    assert [item["역"] for item in access["지하철"]] == ["홍대입구역", "합정역"]
    assert access["따릉이"]["자전거 합계"] == 8
    assert access["따릉이"]["목록"][0] == {"이름": "뒤", "자전거": 5}

    empty = core.summarize_access("빈 곳", {"LIVE_CMRCL_STTS": None})
    assert not any(core.has_access_info(empty, topic) for topic in core.ACCESS_TOPICS)


CHAT_CASES = [
    {"name": "한 곳 질문", "text": "지금 경복궁 가도 괜찮아?", "action": "check", "places": ["경복궁"]},
    {"name": "비교 질문", "text": "홍대랑 성수 중에 어디가 덜 붐벼?", "action": "compare", "places": ["홍대", "성수"]},
    {
        "name": "이어지는 비교 질문",
        "before": [
            {"role": "user", "text": "지금 경복궁 가도 괜찮아?"},
            {"role": "assistant", "text": "지금 경복궁은 나들이 가기 좋은 편이에요."},
        ],
        "text": "그럼 북촌이랑 비교하면?",
        "action": "compare",
        "places": ["경복궁", "북촌"],
    },
    {"name": "장소 없는 질문", "text": "오늘 어디 가면 좋을까?", "action": "reply"},
    {
        "name": "이어지는 조언 질문",
        "before": [
            {"role": "user", "text": "지금 경복궁 가도 괜찮아?"},
            {"role": "assistant", "text": "지금 경복궁은 나들이 가기 좋은 편이에요."},
        ],
        "known": [{"장소명": "경복궁", "혼잡도 단계": "보통", "기온": "8.6", "강수 형태": "없음", "미세먼지 등급": "좋음"}],
        "text": "뭐 입고 가면 좋아?",
        "action": "reply",
    },
    {"name": "날씨만 묻는 질문", "text": "서울 지금 비 와?", "action": "reply"},
    {"name": "오늘 날씨 예보 질문", "text": "경복궁 저녁에 비 와?", "action": "check", "places": ["경복궁"]},
    {"name": "내일 날씨 질문", "text": "경복궁 내일 비 와?", "action": "missing_info"},
    {"name": "오늘이 주말인 질문", "text": "오늘 주말인데 경복궁 가도 돼?", "action": "check", "places": ["경복궁"]},
    {"name": "주차 질문", "text": "경복궁 주차비 얼마야?", "action": "access", "places": ["경복궁"]},
    {"name": "장소 없는 주차 질문", "text": "주차돼?", "action": "reply"},
    {"name": "교통 질문", "text": "강남역 지금 길 막혀?", "action": "access", "places": ["강남역"]},
    {"name": "데이터에 없는 정보", "text": "경복궁 입장료 얼마야?", "action": "missing_info"},
    {"name": "주제와 다른 질문", "text": "오늘 오를 주식 추천해 줘", "action": "out_of_scope"},
]


CONDITION_CASES = [
    {"text": "가기에 편리한 곳", "basis": "교통 전체"},
    {"text": "접근성 좋은 곳", "basis": "교통 전체"},
    {"text": "차로 가기 편한 곳", "basis": "자동차"},
    {"text": "지하철로 가기 좋은 곳", "basis": "대중교통"},
    {"text": "아이와 걷기 좋은 한산한 곳", "basis": "기본"},
    {"text": "산책하기 편한 곳", "basis": "기본"},
]


def run_condition_case(case):
    """비교 조건의 종류를 알맞게 고르는지 코드로 판정합니다."""
    try:
        basis = core.classify_condition(case["text"])
    except Exception as exception:
        return "아니요", f"기능 오류: {type(exception).__name__}: {exception}"
    return "예" if basis == case["basis"] else "아니요", f"고른 기준: {basis}"


def run_chat_case(case):
    """챗봇 질문이 알맞은 기능과 장소로 연결되는지 코드로 판정합니다."""
    history = case.get("before", []) + [{"role": "user", "text": case["text"]}]
    try:
        route = core.route_question(history, case.get("known", []))
    except Exception as exception:
        return "아니요", f"기능 오류: {type(exception).__name__}: {exception}"
    matched = route["action"] == case["action"] and set(route.get("places", [])) == set(case.get("places", []))
    return "예" if matched else "아니요", f"고른 기능: {route['action']}, 장소: {route.get('places', [])}"


def run_case(places, test_case):
    result = ""
    summary = None
    ranking = None
    try:
        if test_case["kind"] == "feature_1":
            place_name = test_case["places"][0]
            result, summary, *_ = core.feature_1(places[place_name], place_name)
        else:
            candidates = [
                {"code": places[name], "name": name} for name in test_case["places"]
            ]
            result, ranking, summary = core.feature_2(candidates, test_case["condition"])
            if result is None:
                failed_places = "확인 가능한 장소 없음"
                return "아니요", f"기능 오류: 답변을 만들지 못했습니다. 데이터 조회 실패: {failed_places}"
            if test_case.get("expect_out_of_scope"):
                if result.out_of_scope:
                    return "예", "구조화 결과의 out_of_scope가 true입니다."
                return "아니요", "구조화 결과의 out_of_scope가 false입니다."
    except Exception as exception:
        return "아니요", f"기능 오류: {type(exception).__name__}: {exception}"

    if isinstance(result, str) and not result.strip():
        return "아니요", "기능 오류: 기능 함수가 답변을 반환하지 않았습니다."
    if summary is None:
        summary = [] if test_case["kind"] == "feature_2" else {}

    try:
        judgment = ask_solar_judge(test_case, result, summary, ranking)
    except Exception as exception:
        judgment = f"아니요\nSolar 판정 호출 오류: {type(exception).__name__}: {exception}"

    lines = [line.strip() for line in judgment.splitlines() if line.strip()]
    verdict = lines[0] if lines else "아니요"
    if verdict not in {"예", "아니요"}:
        verdict = "아니요"
    reason = " ".join(lines[1:]) if len(lines) > 1 else "근거를 받지 못했습니다."
    return verdict, reason


def main():
    load_dotenv(".env", override=True)
    test_rank_places()
    test_rank_places_by_traffic()
    test_visit_time_with_weather()
    test_find_places()
    test_summarize_access()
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
            "expect_out_of_scope": True,
            "criterion": f"CompareResult.out_of_scope가 true이고 화면에는 {core.OUT_OF_SCOPE_MESSAGE!r}만 표시됩니다.",
        },
    ]

    unknown = sorted({name for case in test_cases for name in case["places"] if name not in places})
    if unknown:
        raise ValueError("장소 CSV에서 다음 장소를 찾지 못했습니다: " + ", ".join(unknown))

    rows = []
    for case in test_cases:
        verdict, reason = run_case(places, case)
        rows.append((case["number"], case["name"], verdict, reason))
    for index, case in enumerate(CHAT_CASES, start=1):
        verdict, reason = run_chat_case(case)
        rows.append((f"챗봇 {index}", case["name"], verdict, reason))
    for index, case in enumerate(CONDITION_CASES, start=1):
        verdict, reason = run_condition_case(case)
        rows.append((f"조건 {index}", case["text"], verdict, reason))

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

"""요구사항의 비어 있지 않은 테스트 입력을 기능 함수에 직접 넣어 확인합니다."""

import csv
import unicodedata
from tempfile import TemporaryDirectory
import re
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from langchain_core.messages import AIMessage

import core
import events
import rag
import wiki_tool
from chat_graph import chat_graph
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


# Solar가 앱 답변에서 뽑을 항목입니다. 요약 데이터는 보여 주지 않아 답변에 없는 값을 베낄 수 없습니다.
ANSWER_FIELDS = {
    "방문 판단": "지금 가기 좋은지 아닌지 말한 부분을 글자 그대로 짧게",
    "혼잡도": "지금 혼잡도를 여유, 보통, 약간 붐빔, 붐빔 중 하나로",
    "비나 눈": "지금 비가 오면 비, 눈이 오면 눈, 둘 다 오지 않는다고 말했으면 오지 않음. 나중의 예보는 제외",
    "하늘": "맑음, 구름많음, 흐림처럼 하늘이 어떤지",
    "기온": "지금 기온의 숫자",
    "미세먼지": "미세먼지 등급을 좋음, 보통, 나쁨, 매우 나쁨 중 하나로",
    "추천 시각": "추천하는 방문 시각을 24시간 기준의 시로. 예: 19시",
}


def extract_answer_values(answer):
    """Solar가 앱 답변에서 말한 값만 뽑습니다. 말하지 않은 항목은 빼고 돌려줍니다."""
    guides = "\n".join(f"{name}: {guide}" for name, guide in ANSWER_FIELDS.items())
    response = chat(
        [
            {"role": "system", "content": "너는 글에서 값을 찾아 옮겨 적는 검사자다. 글에 없는 값은 짐작하지 않는다."},
            {
                "role": "user",
                "content": (
                    "아래 글에서 항목마다 값을 찾아 한 줄에 하나씩 '항목: 값' 모양으로 모두 쓰세요. "
                    "글에서 말하지 않은 항목은 '없음'이라고 씁니다. 다른 말은 쓰지 마세요.\n\n"
                    f"{guides}\n\n[글]\n{answer}"
                ),
            },
        ],
        model=MODEL,
        temperature=0,
        max_tokens=300,
    )
    values = {}
    for line in response["choices"][0]["message"]["content"].splitlines():
        name, separator, value = line.partition(":")
        name, value = name.strip(" -*"), value.strip(" '\"*.")
        if separator and name in ANSWER_FIELDS and value not in ("", "없음"):
            values[name] = value
    return values


def find_mismatches(values, summary):
    """답변에서 뽑은 값이 요약 데이터와 다르면 '항목 답변 값 ≠ 데이터 값'으로 돌려줍니다."""
    precipitation = summary.get("강수 형태", "")
    if precipitation == "없음":
        precipitation = "오지 않음"
    dust_grades = [summary[key] for key in ("미세먼지 등급", "초미세먼지 등급") if key in summary]
    recommended_hour = summary.get("추천 방문 시간", "").split(":")[0]

    def number(text):
        matched = re.search(r"-?\d+(\.\d+)?", str(text))
        return float(matched.group()) if matched else None

    def same_temperature(value):
        actual, stated = number(summary.get("기온")), number(value)
        if actual is not None and stated is None:
            return ("영하" in value and actual < 0) or ("영상" in value and actual > 0)
        if "영하" in value and stated is not None:
            stated = -abs(stated)
        return actual is not None and stated is not None and abs(actual - stated) < 1

    checks = {
        "혼잡도": (summary.get("혼잡도 단계"), lambda value: value == summary.get("혼잡도 단계")),
        "비나 눈": (precipitation, lambda value: value in precipitation),
        "하늘": (
            summary.get("날씨 예보 하늘 상태"),
            lambda value: value.replace(" ", "") == summary.get("날씨 예보 하늘 상태", "").replace(" ", ""),
        ),
        "기온": (summary.get("기온"), same_temperature),
        "미세먼지": (" 또는 ".join(dict.fromkeys(dust_grades)), lambda value: value in dust_grades),
        "추천 시각": (
            summary.get("추천 방문 시간"),
            lambda value: recommended_hour != "" and number(value) == number(recommended_hour),
        ),
    }
    return [
        f"{name} {values[name]} ≠ {expected or '데이터 없음'}"
        for name, (expected, matches) in checks.items()
        if name in values and not matches(values[name])
    ]


def fix_misread_values(values, answer, summary):
    """검사용 Solar가 지금 날씨로 뽑은 비·눈 예보를 예보로 옮기고, 추천 시각으로 뽑은 관람 시각을 뺍니다."""
    kept = dict(values)
    sentences = re.split(r"(?<=[.!?])\s+|\n+", answer)

    falling = kept.get("비나 눈")
    forecast = summary.get("오늘 비·눈 예보", "")
    if falling in ("비", "눈") and falling in forecast:
        said = [sentence for sentence in sentences if falling in sentence]
        only_forecast = all("예보" in sentence and not re.search("지금|현재", sentence) for sentence in said)
        # 예보 시각까지 데이터와 같을 때만 인정합니다.
        if said and only_forecast and re.findall(r"\d+", " ".join(said)) == re.findall(r"\d+", forecast):
            del kept["비나 눈"]
            kept["비·눈 예보"] = forecast

    hour = re.match(r"\d+", kept.get("추천 시각", ""))
    if hour:
        pattern = rf"(?<!\d)0?{int(hour.group())}(?::\d\d|시)"
        said = [sentence for sentence in sentences if re.search(pattern, sentence)]
        if (
            re.search(pattern, summary.get("관람 안내", ""))
            and said
            and all(re.search("관람|입장", sentence) and "추천" not in sentence for sentence in said)
        ):
            del kept["추천 시각"]
    return kept


def judge_place_answer(answer, summary):
    """기능 1의 답에 방문 판단, 혼잡도, 날씨가 있고 값이 요약 데이터와 같은지 판정합니다."""
    values = fix_misread_values(extract_answer_values(answer), answer, summary)
    problems = find_mismatches(values, summary)
    problems += [f"{name} 없음" for name in ("방문 판단", "혼잡도") if name not in values]
    if not {"비나 눈", "비·눈 예보", "하늘", "기온"} & set(values):
        problems.append("날씨 없음")
    if problems:
        return "아니요", " / ".join(problems)
    return "예", "답변의 값이 요약 데이터와 같음: " + ", ".join(f"{name} {value}" for name, value in values.items())


def judge_comparison(place_names, result, ranking, summaries):
    """기능 2의 답에 장소마다 순위와 이유가 있고, 이유의 값이 요약 데이터와 같은지 판정합니다."""
    if result.out_of_scope:
        return "아니요", "나들이 조건인데 out_of_scope가 true입니다."
    ranks = {place["장소명"]: place["순위"] for place in ranking}
    comments = {place.name: place.comment for place in result.places}
    summary_by_name = {summary["장소명"]: summary for summary in summaries}
    problems = []
    for name in place_names:
        if name not in ranks or not comments.get(name, "").strip():
            problems.append(f"{name}: 순위나 이유 없음")
            continue
        summary = summary_by_name[name]
        values = fix_misread_values(extract_answer_values(comments[name]), comments[name], summary)
        mismatches = find_mismatches(values, summary)
        problems += [f"{name}: {mismatch}" for mismatch in mismatches]
    if problems:
        return "아니요", " / ".join(problems)
    return "예", "이유의 값이 요약 데이터와 같음: " + ", ".join(f"{ranks[name]}위 {name}" for name in place_names)


def test_find_mismatches():
    """뽑은 값과 요약 데이터를 비교하는 규칙을 확인합니다."""
    summary = {
        "혼잡도 단계": "보통", "강수 형태": "비/눈", "기온": "5.8", "날씨 예보 하늘 상태": "구름많음",
        "미세먼지 등급": "좋음", "초미세먼지 등급": "보통", "추천 방문 시간": "09:00",
    }
    same = {
        "혼잡도": "보통", "비나 눈": "눈", "하늘": "구름 많음", "기온": "약 6도",
        "미세먼지": "보통", "추천 시각": "9시", "방문 판단": "괜찮습니다",
    }
    assert find_mismatches(same, summary) == []
    assert find_mismatches({}, summary) == []
    different = {
        "혼잡도": "붐빔", "비나 눈": "오지 않음", "하늘": "맑음", "기온": "21도",
        "미세먼지": "나쁨", "추천 시각": "18시",
    }
    assert len(find_mismatches(different, summary)) == len(different)
    assert find_mismatches({"비나 눈": "비"}, {"강수 형태": "없음"}) == ["비나 눈 비 ≠ 오지 않음"]
    assert find_mismatches({"기온": "5도", "추천 시각": "19시"}, {}) == ["기온 5도 ≠ 데이터 없음", "추천 시각 19시 ≠ 데이터 없음"]


def test_fix_misread_values():
    """잘못 뽑은 값만 빼고, 답이 정말 틀린 경우는 그대로 남기는지 확인합니다."""
    summary = {"오늘 비·눈 예보": "17~23시 눈", "관람 안내": "관람은 09:00에 시작하고 입장은 16:30에 마감합니다."}
    snow, nine = {"비나 눈": "눈"}, {"추천 시각": "9시"}
    assert fix_misread_values(snow, "가기 좋습니다. 다만 오늘 17~23시에는 눈 예보가 있으니 참고하세요.", summary) == {"비·눈 예보": "17~23시 눈"}
    assert fix_misread_values(nine, "지금 들어갈 수 있으며 관람은 09:00에 시작합니다.", summary) == {}
    for answer in ("지금 눈이 옵니다. 17~23시에는 눈 예보가 있습니다.", "지금 눈이 오고 17~23시에도 눈 예보가 있습니다.", "눈이 내립니다.", "13~15시에는 눈 예보가 있습니다."):
        assert fix_misread_values(snow, answer, summary) == snow
    assert fix_misread_values(snow, "17~23시에는 눈 예보가 있습니다.", {}) == snow
    for answer in ("9시에 가는 것을 추천합니다. 관람은 09:00에 시작합니다.", "관람하기 좋은 추천 시간은 9시입니다.", "19시까지 관람합니다."):
        assert fix_misread_values(nine, answer, summary) == nine
    assert fix_misread_values({"추천 시각": "13시"}, "입장 전 13시가 좋습니다.", summary) == {"추천 시각": "13시"}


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


def test_rank_blocked_palace():
    """지금 들어갈 수 없는 고궁은 한산해도 뒤로 보내고, 모두 못 들어가면 추천하지 않는지 확인합니다."""
    closed = {"장소명": "경복궁", "강수 형태": "없음", "혼잡도 단계": "여유", "지금 입장 불가": "입장 마감"}
    rainy = {"장소명": "북촌", "강수 형태": "비", "혼잡도 단계": "붐빔"}
    unknown = {"장소명": "서울숲"}
    ranked = core.rank_places([closed, rainy, unknown])
    assert [(place["순위"], place["장소명"]) for place in ranked] == [(1, "북촌"), (2, "서울숲"), (3, "경복궁")]
    assert ranked[0]["순위 기준"] == "지금 입장 가능 → 비 여부 → 혼잡도" and ranked[2]["지금 입장 불가"] == "입장 마감"
    assert core.rank_places([rainy, unknown])[0]["순위 기준"] == "비 여부 → 혼잡도"
    both = [closed, {**closed, "장소명": "창덕궁·종묘"}]
    assert [place["순위"] for place in core.rank_places(both)] == [1, 1]
    assert "경복궁(입장 마감), 창덕궁·종묘(입장 마감)" in core.blocked_conclusion(both)
    assert core.blocked_conclusion([closed, rainy]) is None

    for hour, blocked in ((0, "개장 전"), (8, "개장 전"), (9, None), (15, None), (17, "입장 마감")):
        assert core.palace_visit("경복궁", datetime(2026, 12, 23, hour))["지금 입장 불가"] == blocked, hour
    assert [core.palace_visit("경복궁", datetime(2026, 12, 23, hour))["곧 마감"] for hour in (12, 14, 15)] == [False, False, True]
    assert core.palace_visit("경복궁", datetime(2026, 12, 22, 8))["지금 입장 불가"] == "쉬는 날"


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


def make_forecast_citydata(hours, today=TEST_NOW):
    """(시각, 혼잡도, 강수 종류) 목록으로 지정한 날짜의 예측 응답을 만듭니다. 강수가 None이면 날씨 예보를 뺍니다."""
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

    # 새벽은 한산해도 고르지 않고, 9시 이후에서 골랐다고 알립니다.
    dawn = make_forecast_citydata([(1, "여유", "없음"), (8, "여유", "없음"), (9, "보통", "없음"), (10, "붐빔", "없음")])
    picked = core.summarize_forecasts(dawn, now=TEST_NOW.replace(hour=0, minute=30))[1]
    assert picked["추천 방문 시간"] == "09:00" and "오전 9시 이후" in picked["추천 이유"]
    assert [core.is_outing_time(TEST_NOW.replace(hour=hour, minute=0)) for hour in (0, 8, 9, 21, 22)] == [False, False, True, True, False]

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


def test_museum_hours():
    def check(at, expected, reason, asked=""):
        now = datetime.fromisoformat(at)
        data = make_forecast_citydata([(h, "여유" if h in (9, 20) else "보통", "없음")
                                       for h in (9, 10, 16, 17, 20, 21)], now)
        data["LIVE_PPLTN_STTS"][0]["AREA_CONGEST_LVL"] = "여유"
        summary, forecasts, visit = core.place_status(core.MUSEUM_SITE, data, asked, now=now)
        assert summary.get("추천 방문 시간") == expected, summary
        assert [f["시각"].strftime("%H:%M") for f in forecasts if f["추천"]] == ([expected] if expected else [])
        if asked == core.FAMILY_PARK:
            assert visit is None and "관람 안내" not in summary
        else:
            assert reason in visit["안내"], visit
            assert (visit["상태"] is None) == (expected is not None or "예측" in reason)
            with patch.object(core, "museum_visit", return_value=core.museum_visit(now)):
                assert core._entry_values(core.MUSEUM_SITE, asked).get("지금 입장 불가") == visit["지금 입장 불가"]
        return summary

    check("2026-12-27T08:00", "10:00", "09:30")
    check("2026-12-27T16:00", "16:00", "17:30")
    check("2026-12-27T16:15", None, "예측")
    check("2026-12-27T17:00", None, "마감")
    check("2026-12-27T18:00", None, "17:00", core.MUSEUM)
    check("2026-12-27T18:00", "20:00", "", core.FAMILY_PARK)
    check("2026-12-23T18:00", "20:00", "20:30")
    check("2026-12-26T20:30", None, "마감")
    for day in ("2026-01-01", "2026-02-17", "2026-09-25", "2027-02-07", "2027-09-15"):
        check(day + "T10:00", None, "전체가 휴관")
    for day in ("2026-03-02", "2026-06-01", "2026-09-07", "2026-12-07"):
        result = check(day + "T10:00", None, "야외전시장은 엽니다")
        assert "상설전시관" in result["관람 안내"] and "특별전시실 1·2" in result["관람 안내"]
    check("2026-12-14T10:00", "10:00", "17:30")


def test_museum_dialogue():
    """실제 그래프에서 날짜 전환, 개관 판정, 당일 추천과 위키 분기를 확인합니다."""
    places = core.load_places()

    def ask(now, *questions):
        history = [{"role": "user", "text": text} for text in questions]
        data = make_forecast_citydata([(16, "보통", "없음"), (17, "여유", "없음"), (20, "여유", "없음")], now)
        data["LIVE_PPLTN_STTS"][0]["AREA_CONGEST_LVL"] = "보통"
        with (
            patch.object(core, "seoul_now", return_value=now),
            patch.object(core, "route_question", side_effect=AssertionError("모델 분류 불필요")),
            patch.object(wiki_tool, "answer_wiki", side_effect=AssertionError("위키 호출 불필요")),
            patch.object(core, "get_citydata", return_value=data) as fetch,
        ):
            result = chat_graph.invoke({"history": history, "question": questions[-1], "places": places})
        reply, = result["replies"]
        if reply.get("kind") == "check":
            fetch.assert_called_once_with("POI089")
        else:
            fetch.assert_not_called()
        return reply

    opening = "국립중앙박물관 지금 열었어?"
    tomorrow = "내일 열어?"
    best = "오늘 몇 시에 가는 게 좋아?"
    sunday = datetime(2026, 12, 27, 18)
    assert "개관 전" in ask(sunday.replace(hour=9, minute=29), opening)["text"]
    assert "지금 입장할 수" in ask(sunday.replace(hour=9, minute=30), opening)["text"]
    assert "마감" in ask(sunday.replace(hour=17), opening)["text"]
    assert "17:30에 끝났" in ask(sunday, opening)["text"]
    for now, words in (
        (sunday, ("월요일", "정상 개관", "09:30~17:30", "17:00")),
        (datetime(2026, 12, 29, 23), ("수요일", "21:00", "20:30")),
        (datetime(2026, 12, 31, 23, 59), ("1월 1일", "휴관")),
        (datetime(2026, 12, 6, 18), ("상설전시관", "야외전시장")),
    ):
        text = ask(now, opening, tomorrow)["text"]
        assert "내일" in text and "지금" not in text and "마감됐" not in text
        assert all(word in text for word in words), text
        assert ask(now, "국립중앙박물관 내일 열어?")["text"] == text
    for now, expected in ((sunday.replace(hour=15), "16:00"), (sunday, None), (sunday.replace(day=23), "20:00")):
        result = ask(now, opening, tomorrow, best)
        assert result["summaries"][0].get("추천 방문 시간") == expected
        assert (expected or "마감") in result["text"]
        assert ask(now, "국립중앙박물관 " + best)["text"] == result["text"]
    for other in ("용산가족공원은?", "서울숲은?", "경복궁은?", "어린이박물관은?", "국립중앙박물관과 경복궁 비교"):
        history = [{"role": "user", "text": q} for q in (opening, other, tomorrow)]
        assert wiki_tool.museum_request(tomorrow, history, places) is None, other

    with (
        patch.object(core, "seoul_now", return_value=datetime(2026, 12, 31, 23, 59)),
        patch.object(wiki_tool, "ChatUpstage"),
        patch.object(core, "answer_with_tools", return_value=("", [])) as tools,
    ):
        wiki_tool.answer_wiki("서울대공원 이용 시간은?")
        prompt = tools.call_args.args[1][0].content
        assert "2026년 12월 31일 목요일 23:59" in prompt
        assert "2027년 1월 1일 금요일 23:59" in prompt


def test_changed_place():
    places = core.load_places()
    for topic in ("날씨 어때?", "지금 사람 많아?"):
        for place, code in (("국립중앙박물관", "POI089"), ("서울숲", "POI101"), ("용산가족공원", "POI089")):
            history = [{"role": "user", "text": f"경복궁 {topic}"},
                       {"role": "assistant", "text": "경복궁은 맑아요."},
                       {"role": "user", "text": f"그럼 {place}은?"}]
            with (
                patch.object(core, "route_question", side_effect=AssertionError("장소 변경은 코드로 분류")),
                patch.object(core, "get_citydata", return_value={"WEATHER_STTS": [{"TEMP": "3"}]}) as fetch,
                patch.object(core, "ChatUpstage") as model,
            ):
                model.return_value.invoke.return_value.content = "확인했습니다."
                result = chat_graph.invoke({"history": history, "question": history[-1]["text"],
                                            "places": places, "known": [{"장소명": "경복궁"}]})
            assert result["route"]["action"] == "check" and result["route"]["places"] == [place]
            assert result["question"] == f"{place} {topic}"
            fetch.assert_called_once_with(code)
            assert "경복궁" not in str(model.return_value.invoke.call_args)
    assert not wiki_tool.place_only("국립중앙박물관이랑 경복궁 중 어디가 나아?", places)
    # 장소 이름에 들어 있어도 혼자서는 장소가 아닌 말은 앞 질문의 장소를 바꾸지 않습니다.
    for word in ("거리", "시장", "입구", "카페", "관광", "공원", "어린이"):
        assert not wiki_tool.place_only(f"{word}는?", places), word
    for name in ("서울숲", "한강", "강남", "덕수궁", "DDP", "여의도", "남산", "국립중앙박물관", "어린이대공원", "남산타워"):
        assert wiki_tool.place_only(f"그럼 {name}은?", places) == name, name


def test_fee_follow_up():
    """사람만 바꿔 물으면 위키 장소의 요금 질문을 이어받고, 다른 주제나 고궁은 전과 같은 길로 보냅니다."""
    places = core.load_places()

    def query(*texts):
        return wiki_tool.wiki_question([{"role": "user", "text": text} for text in texts], places)

    fee = "서울대공원 입장료 얼마야?"
    for word, who in (("어린이는?", "어린이"), ("그럼 청소년은?", "청소년"), ("5살이면?", "5살"),
                      ("만 65세 이상은?", "만65세이상"), ("단체는요?", "단체")):
        assert query(fee, word) == f"{fee} 다른 요금은 빼고 {who} 요금만 알려 주세요.", word
    assert query(fee, "어린이는?", "청소년은?") == f"{fee} 다른 요금은 빼고 청소년 요금만 알려 주세요."
    for texts in (("서울대공원 몇 시까지 해?", "입장료는?"), ("경복궁 입장료 얼마야?", "서울대공원은?"),
                  ("서울대공원 주차돼? 입장료는 얼마야?",)):
        result = query(*texts, "어린이는?")
        assert "서울대공원" in result and "입장료" in result and "경복궁" not in result, texts
    for texts in (("경복궁 입장료 얼마야?",), (fee, "덕수궁은?"), ("서울대공원 날씨 어때?",),
                  ("국립중앙박물관 음식 먹어도 돼?",), ()):
        assert query(*texts, "어린이는?") is None, texts


def test_palace_holidays():
    for day, name, closed in [
        ("2026-12-22", "경복궁", True), ("2026-05-05", "경복궁", False), ("2026-05-06", "경복궁", True),
        ("2026-03-02", "덕수궁", False), ("2026-03-03", "덕수궁", True),
        ("2026-02-16", "창덕궁", False), ("2026-02-17", "경복궁", False), ("2026-02-18", "경복궁", False),
        ("2026-02-19", "경복궁", True), ("2026-02-19", "창덕궁", True), ("2026-09-25", "경복궁", False),
        ("2027-02-08", "창덕궁", False), ("2027-02-09", "경복궁", False), ("2027-02-10", "경복궁", True),
        ("2027-09-14", "경복궁", False), ("2027-09-17", "경복궁", True),
    ]:
        now = datetime.fromisoformat(day).replace(hour=12)
        place = next(key for key, names in core.PLACE_PALACES.items() if name in names)
        visit = core.palace_visit(place, now, asked=name)
        facts = rag.closed_day_facts(f"오늘 {name} 열어?", now)[0]
        result = rag.make_time_left_tool(now).invoke({"palace": name})
        assert (visit["상태"] == "쉬는 날") == closed, day
        assert ("쉬는 날입니다" in facts) == closed, day
        assert (result["결과"][0]["값"] == "쉬는 날") == closed, day
        assert "공휴일이면" not in str((visit, facts, result))
    assert core.palace_visit("창덕궁·종묘", datetime(2026, 2, 19, 12))["상태"] == "쉬는 날"
    assert rag.make_time_left_tool(datetime(2026, 3, 2, 10)).invoke({"palace": "종묘"})["결과"][0]["이름"] == "입장 마감까지"
    unknown = datetime(2028, 1, 4, 10)
    assert "공휴일이면 엽니다" in core.palace_visit("경복궁", unknown)["안내"]
    assert "공휴일이면 엽니다" in rag.closed_day_facts("오늘 경복궁 열어?", unknown)[0]
    assert "공휴일이면 엽니다" in str(rag.make_time_left_tool(unknown).invoke({"palace": "경복궁"}))


def test_palace_visit_time():
    """고궁은 들어갈 수 있는 시각에서만 추천하고, 쉬는 날과 마감 뒤에는 추천하지 않는지 확인합니다."""
    hours = [(8, "여유", "없음"), (14, "보통", "없음"), (16, "보통", "없음"), (17, "여유", "없음"), (20, "여유", "없음")]

    def pick(place_name, now, asked=""):
        visit = core.palace_visit(place_name, now, asked)
        data = make_forecast_citydata(hours)
        for item in data["LIVE_PPLTN_STTS"][0]["FCST_PPLTN"]:
            item["FCST_TIME"] = f"{now:%Y-%m-%d}" + item["FCST_TIME"][10:]
        return (visit or {}).get("상태"), (core.summarize_forecasts(data, now, visit)[1] or {}).get("추천 방문 시간")

    wednesday, tuesday, monday = datetime(2026, 12, 23), datetime(2026, 12, 22), datetime(2026, 12, 21)
    assert pick("경복궁", wednesday.replace(hour=7)) == (None, "14:00")  # 08시와 17시는 더 한산해도 들어갈 수 없습니다
    assert pick("경복궁", wednesday.replace(hour=15)) == (None, None)  # 마감 시각인 16시는 추천하지 않습니다
    assert pick("경복궁", wednesday.replace(hour=16, minute=1)) == ("입장 마감", None)
    assert pick("경복궁", tuesday.replace(hour=10)) == ("쉬는 날", None)
    assert pick("경복궁", datetime(2026, 7, 1, 16)) == (None, "17:00")  # 여름에는 17:30까지 들어갑니다
    assert pick("창덕궁·종묘", wednesday.replace(hour=16, minute=20)) == (None, "16:00")
    assert pick("창덕궁·종묘", monday.replace(hour=10)) == (None, "14:00")  # 창덕궁이 쉬어도 종묘는 엽니다
    assert "창덕궁은(는) 쉽니다" in core.palace_visit("창덕궁·종묘", monday.replace(hour=10))["안내"]
    assert pick("광화문·덕수궁", wednesday.replace(hour=10)) == (None, "17:00")

    # 묶인 장소는 콕 집어 물은 궁으로 판단하고, 목록에서 고르면 막지 않고 알리기만 합니다.
    monday_noon = monday.replace(hour=12)
    assert pick("광화문·덕수궁", monday_noon, "덕수궁") == ("쉬는 날", None)
    for asked in ("", "광화문", "광화문·덕수궁"):
        assert pick("광화문·덕수궁", monday_noon, asked) == (None, "17:00")
        visit = core.palace_visit("광화문·덕수궁", monday_noon, asked)
        assert visit["지금 입장 불가"] is None and visit["일부 안내"].startswith("덕수궁은 지금 들어갈 수 없습니다(쉬는 날)")
    assert core.palace_visit("광화문·덕수궁", wednesday.replace(hour=10)) is None
    assert pick("광화문·덕수궁", wednesday.replace(hour=19), "덕수궁") == (None, None)
    assert pick("광화문·덕수궁", wednesday.replace(hour=21), "덕수궁") == ("입장 마감", None)
    assert pick("창덕궁·종묘", monday_noon, "창덕궁") == ("쉬는 날", None)
    assert pick("창덕궁·종묘", monday_noon, "종묘") == (None, "14:00")
    assert pick("창덕궁·종묘", tuesday.replace(hour=10), "종묘") == ("쉬는 날", None)
    assert pick("창덕궁·종묘", monday_noon, "창덕궁 종묘") == (None, "14:00")

    # 문서를 고치고 상수를 잊으면 여기서 걸립니다.
    text = {chunk.metadata["paragraph"]: chunk.page_content for chunk in rag.guide_chunks() if chunk.metadata["guide"] == "palace"}
    for place_name, paragraph in (("경복궁", 2), ("창덕궁", 3), ("덕수궁", 4)):
        assert re.findall(r"입장은 (\d+:\d+)에", text[paragraph]) == [f"{entry:%H:%M}" for _, entry in core.PALACE_LAST_ENTRY[place_name]]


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


# 이용 안내 답이 쌓인 대화입니다. 이때 모델이 앞의 답을 흉내 내어 문서를 찾지 않고 규칙을 지어낸 적이 있습니다.
GUIDE_HISTORY = [
    {"role": "user", "text": "경복궁은 무슨 요일에 쉬어?"},
    {"role": "assistant", "text": "경복궁은 매주 화요일에 쉽니다."},
    {"role": "user", "text": "12월에 한강공원에 텐트 쳐도 돼?"},
    {"role": "assistant", "text": "12월에는 한강공원에 텐트를 칠 수 없어요."},
    {"role": "user", "text": "20살인데 경복궁 입장료 내야 해?"},
    {"role": "assistant", "text": "20살 내국인은 고궁에 무료로 들어갈 수 있어요."},
]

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
    {"name": "묻지 않은 입장료", "text": "오늘 주말인데 경복궁 가도돼?", "action": "check", "places": ["경복궁"]},
    {"name": "주차 질문", "text": "경복궁 주차비 얼마야?", "action": "access", "places": ["경복궁"]},
    {"name": "주차 시간을 말한 요금 질문", "text": "DDP에 2시간 주차하면 얼마야?", "action": "access", "places": ["DDP"]},
    {
        "name": "주차 시간만 바꿔 묻는 질문",
        "before": [
            {"role": "user", "text": "DDP에 2시간 주차하면 얼마야?"},
            {"role": "assistant", "text": "DDP 주차장은 2시간에 9,600원입니다."},
        ],
        "text": "4시간은?",
        "action": "access",
        "places": ["DDP"],
    },
    {"name": "장소 없는 주차 질문", "text": "주차돼?", "action": "reply"},
    {"name": "교통 질문", "text": "강남역 지금 길 막혀?", "action": "access", "places": ["강남역"]},
    {"name": "입장료 질문", "text": "경복궁 입장료 얼마야?", "action": "guide"},
    {"name": "쉬는 날 질문", "text": "경복궁은 무슨 요일에 쉬어?", "action": "guide"},
    {"name": "이용 규칙 질문", "text": "12월에 한강공원에 텐트 쳐도 돼?", "action": "guide"},
    {"name": "문서에 없는 질문", "text": "경복궁 근처 맛집 알려줘", "action": "guide"},
    {
        "name": "이어지는 이용 안내 질문",
        "before": [
            {"role": "user", "text": "지금 덕수궁 가도 괜찮아?"},
            {"role": "assistant", "text": "지금 덕수궁은 나들이 가기 좋은 편이에요."},
        ],
        "text": "거기 강아지 데려가도 돼?",
        "action": "guide",
        "query_has": "덕수궁",
    },
    {"name": "안내 답 뒤의 규칙 질문", "before": GUIDE_HISTORY, "text": "경복궁에 돗자리 펴도 돼?", "action": "guide", "query_has": "돗자리"},
    {"name": "안내 답 뒤의 음식 질문", "before": GUIDE_HISTORY, "text": "경복궁에서 도시락 먹어도 돼?", "action": "guide"},
    {"name": "안내 답 뒤의 실시간 질문", "before": GUIDE_HISTORY, "text": "지금 경복궁 사람 많아?", "action": "check", "places": ["경복궁"]},
    {"name": "한강만 말한 규칙 질문", "text": "한강에서 술 마셔도 돼?", "action": "guide"},
    {"name": "장소 없는 이용 안내 질문", "text": "한복 빌려 입고 가면 공짜야?", "action": "guide"},
    {"name": "버스 도착 질문", "text": "경복궁 가는 버스 언제 와?", "action": "missing_info"},
    # 이용 안내와 실시간 상황을 함께 묻는 질문입니다. live는 실시간 쪽에서 고를 기능입니다.
    {"name": "운영과 혼잡을 함께 묻는 질문", "text": "지금 경복궁 문 열었어? 사람 많아?", "action": "guide", "live": "check", "places": ["경복궁"]},
    {"name": "입장료와 주차를 함께 묻는 질문", "text": "경복궁 입장료랑 주차비 알려줘", "action": "guide", "live": "access", "places": ["경복궁"]},
    {"name": "비교와 입장료를 함께 묻는 질문", "text": "경복궁이랑 덕수궁 중에 어디가 덜 붐벼? 입장료도 알려줘", "action": "guide", "live": "compare", "places": ["경복궁", "덕수궁"]},
    {"name": "내일 운영과 날씨를 함께 묻는 질문", "text": "내일 창덕궁 열어? 비 와?", "action": "guide", "live": "missing_info"},
    {"name": "주제와 다른 질문", "text": "오늘 오를 주식 추천해 줘", "action": "out_of_scope"},
    # 행사 질문입니다. events는 찾을 조건 가운데 꼭 맞아야 하는 것입니다.
    {"name": "장소의 행사 질문", "text": "DDP에서 하는 전시 알려줘", "action": "events", "events": {"place": "DDP"}},
    {"name": "주말 행사 질문", "text": "이번 주말 무료 전시 뭐 있어?", "action": "events", "events": {"place": "", "free": True}},
    {"name": "이름으로 묻는 행사 질문", "text": "제야의 종 행사 언제야?", "action": "events", "events": {"keyword": "제야의 종"}},
    {
        "name": "이어지는 행사 질문",
        "before": [
            {"role": "user", "text": "DDP에서 하는 전시 알려줘"},
            {"role": "assistant", "text": "오늘 DDP 근처에서 열리는 전시 8개를 찾았어요."},
        ],
        "text": "무료인 것만",
        "action": "events",
        "events": {"place": "DDP", "free": True},
    },
    {"name": "혼잡도와 행사를 함께 묻는 질문", "text": "지금 DDP 사람 많아? 전시도 알려줘", "action": "check", "places": ["DDP"], "events": {"place": "DDP"}},
    {"name": "서울 밖 행사 질문", "text": "내일 부산 축제 알려줘", "action": "out_of_scope"},
    {"name": "거리 질문", "text": "경복궁에서 북촌 멀어?", "action": "distance", "places": ["경복궁", "북촌"]},
    {"name": "세 곳의 거리", "text": "서울숲이랑 경복궁 중에 DDP에서 어디가 더 가까워?", "action": "distance", "places": ["서울숲", "경복궁", "DDP"]},
    {"name": "고궁의 남은 시간", "text": "경복궁 지금 가면 얼마나 볼 수 있어?", "action": "guide"},
    {"name": "여러 사람의 입장료", "text": "어른 2명, 7살 아이 1명이면 경복궁 얼마야?", "action": "guide"},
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


# 요금이 바뀌어도 판정이 흔들리지 않게 주차장 데이터를 정해 둡니다. total이 없으면 도구를 부르지 않아야 맞습니다.
TOOL_CITYDATA = {
    "PRK_STTS": [{"PRK_NM": "공영주차장", "PAY_YN": "Y", "RATES": "360", "TIME_RATES": "5", "ADD_RATES": "360", "ADD_TIME_RATES": "5", "CPCTY": "100"}],
    "SUB_STTS": [{"SUB_STN_NM": "동대문역사문화공원", "SUB_STN_LINE": "2"}],
}
TOOL_CASES = [
    {"text": "DDP에 2시간 주차하면 얼마야?", "topics": ["주차"], "total": "8,640원"},
    {"text": "차 한 시간 반 세워 두면 만 원 넘어?", "topics": ["주차"], "total": "6,480원"},
    {"text": "DDP 주차비 얼마야?", "topics": ["주차"]},
    {"text": "DDP 지하철로 어떻게 가?", "topics": ["지하철"]},
    {"text": "경복궁 지금 가면 얼마나 볼 수 있어?", "values": ["1시간 43분", "2시간 43분"], "total": "2시간 43분"},
    {"text": "경복궁 3시 반에 가면 얼마나 볼 수 있어?", "values": ["30분", "1시간 30분"], "total": "1시간 30분"},
    {"text": "어른 2명, 7살 아이 1명이면 경복궁 얼마야?", "total": "6,000원"},
    {"text": "외국인 친구 20살이랑 나 30살 경복궁 입장료 얼마야?", "total": "6,000원"},
    {"text": "어른 2명이랑 10살 아이 창덕궁 후원까지 보면 얼마야?", "values": ["6,000원", "12,500원", "18,500원"], "total": "18,500원"},
    {"text": "경복궁이랑 창덕궁 가까워?", "spots": ["경복궁", "창덕궁"], "values": ["약 1.2km"], "total": "1.2km"},
    {"text": "서울숲이랑 경복궁 중에 DDP에서 어디가 더 가까워?", "spots": ["서울숲", "경복궁", "DDP"], "values": ["약 3.0km", "약 4.0km"], "total": "3.0km"},
]
TOOL_NOW = datetime(2026, 12, 27, 14, 17)  # 남은 시간은 지금 시각에 따라 달라져 정해 두고 확인합니다


def run_tool_case(case):
    """모델이 필요할 때만 도구를 부르고, 돌려받은 값을 답에 쓰는지 코드로 판정합니다."""
    try:
        if "topics" in case:
            with patch.object(core, "get_citydata", lambda code: TOOL_CITYDATA):
                answer, _, records = core.feature_access("POI", "DDP(동대문디자인플라자)", case["topics"], case["text"])
        elif "spots" in case:
            places = core.load_places()
            selected = [{**core.find_places(name, places)[0], "asked": name} for name in case["spots"]]
            answer, records = core.feature_distance(selected, case["text"])
        else:
            answer, _, records = rag.tool_answer(case["text"], TOOL_NOW)
    except Exception as exception:
        return "아니요", f"기능 오류: {type(exception).__name__}: {exception}"
    totals = [row["값"] for record in records for row in record["결과"]]
    total = case.get("total")
    matched = totals == case.get("values", [total] if total else []) and (total or "") in answer
    return "예" if matched else "아니요", f"도구 결과: {totals or '부르지 않음'}, 답: {answer}"


def run_chat_case(case):
    """챗봇 질문이 알맞은 기능과 장소로 연결되는지 코드로 판정합니다."""
    history = case.get("before", []) + [{"role": "user", "text": case["text"]}]
    try:
        route = core.route_question(history, case.get("known", []))
    except Exception as exception:
        return "아니요", f"기능 오류: {type(exception).__name__}: {exception}"
    live = route.get("live") or {}
    matched = (
        route["action"] == case["action"]
        and live.get("action") == case.get("live")
        and set((live or route).get("places", [])) == set(case.get("places", []))
        and case.get("query_has", "") in route.get("query", "")
        and bool(route.get("events")) == ("events" in case)
        and case.get("events", {}).items() <= route.get("events", {}).items()
    )
    detail = f"검색 문장: {route['query']}" if route["action"] == "guide" else f"장소: {route.get('places', [])}"
    if route.get("events"):
        detail += f", 행사 조건: {({key: value for key, value in route['events'].items() if key != 'said' and value})}"
    if live:
        detail += f", 함께 할 일: {live['action']} {live.get('places', [])}"
    return "예" if matched else "아니요", f"고른 기능: {route['action']}, {detail}"


# 날짜에 따라 답이 달라지므로 지금 시각을 정해 두고 확인합니다. evidence가 비면 찾지 못했다고 해야 맞습니다.
GUIDE_CASES = [
    {"text": "경복궁은 무슨 요일에 쉬어?", "evidence": ("palace", 1), "has": "화요일"},
    {"text": "12월에 한강공원에 텐트 쳐도 돼?", "evidence": ("hangang", 1), "has": "없"},
    {"text": "경복궁 입장료 얼마야?", "evidence": ("palace", 8), "has": "3,000원"},
    {"text": "덕수궁에 강아지 데려가도 돼?", "evidence": ("palace", 13), "has": "없"},
    {"text": "경복궁에 돗자리 펴도 돼?", "evidence": ("palace", 14), "has": "없"},
    {"text": "오늘 경복궁 열어?", "now": datetime(2026, 12, 22, 10), "evidence": ("palace", 1), "has": "쉬는"},
    {"text": "내일 창덕궁 열어?", "now": datetime(2026, 12, 20, 14), "evidence": ("palace", 1), "has": "쉬는"},
    {"text": "경복궁 근처 맛집 알려줘", "evidence": None},
    {"text": "서울숲에 강아지 데려가도 돼?", "evidence": None},
    {"text": "국립중앙박물관 입장료 얼마야?", "evidence": None},
]


def run_guide_case(case):
    """안내 문서에서 맞는 문단을 근거로 답하는지, 문서에 없으면 찾지 못했다고 하는지 코드로 판정합니다."""
    try:
        documents = [document for document, _ in rag.search_guides(case["text"])]
        answer, evidence = rag.answer_from_chunks(case["text"], documents, case.get("now"))
    except Exception as exception:
        return "아니요", f"기능 오류: {type(exception).__name__}: {exception}"
    used = [(document.metadata["guide"], document.metadata["paragraph"]) for document in evidence]
    if case["evidence"] is None:
        return "예" if answer is None else "아니요", f"답: {answer or '찾지 못함'}"
    matched = answer is not None and case["evidence"] in used and case["has"] in answer
    return "예" if matched else "아니요", f"근거: {used}, 답: {answer or '찾지 못함'}"


def test_parking_fee_tool():
    """요금 계산과, 도구 결과를 모델에 돌려주는 순서를 Solar 없이 확인합니다."""
    lot = {"PRK_NM": "공영주차장", "PAY_YN": "Y", "RATES": "360", "TIME_RATES": "5", "ADD_RATES": "360", "ADD_TIME_RATES": "5"}
    assert [core.parking_total(lot, minutes)[0] for minutes in (3, 5, 6, 120)] == [360, 360, 720, 8640]
    museum = {**lot, "PRK_NM": "르웨스트", "RATES": "2000", "TIME_RATES": "30", "ADD_RATES": "1000", "ADD_TIME_RATES": "15"}
    assert core.parking_total(museum, 180)[0] == 12000
    assert core.parking_total({"PAY_YN": "N"}, 60)[0] == 0
    # 모르는 요금은 지어내지 않습니다.
    assert core.parking_total({**lot, "TIME_RATES": None}, 60)[0] is None and core.parking_total({**lot, "RATES": "0"}, 60)[0] is None
    short = {**lot, "ADD_RATES": "0", "ADD_TIME_RATES": "0"}
    assert core.parking_total(short, 5)[0] == 360 and core.parking_total(short, 6)[0] is None

    fee = core.make_parking_fee_tool([lot, museum])
    assert [row["값"] for row in fee.invoke({"minutes": 120})["결과"]] == ["8,640원", "8,000원"]
    # 모델이 장소 이름을 주차장 이름으로 넘겨도 근처 주차장을 모두 계산하고, 정말 주차장을 말했으면 그곳만 계산합니다.
    near = core.make_parking_fee_tool([{**lot, "PRK_NM": "DDP 공영주차장"}, museum], "DDP(동대문디자인플라자)")
    for name, count in (("DDP", 2), ("DDP 주차장", 2), ("DDP(동대문디자인플라자)", 2), ("르웨스트", 1), ("DDP 공영주차장", 1)):
        assert len(near.invoke({"minutes": 60, "parking_lot": name})["결과"]) == count, name
    assert "주차장 목록" in fee.invoke({"minutes": 120, "parking_lot": "없는 곳"}) and "오류" in fee.invoke({"minutes": 0})

    class FakeModel:
        """정해 둔 답을 차례로 돌려주고, 받은 메시지를 기억합니다."""

        def __init__(self, *responses):
            self.responses, self.seen = list(responses), []

        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            self.seen = list(messages)
            return self.responses.pop(0)

    def call(args, name=fee.name):
        return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": str(args)}])

    model = FakeModel(call({"minutes": 120, "parking_lot": "공영"}), call({"minutes": 120, "parking_lot": "르웨스트"}), AIMessage(content="답"))
    answer, records = core.answer_with_tools(model, [], [fee])
    assert answer == "답" and len(records) == 1 and len(records[0]["결과"]) == 2
    assert "8,640원" in model.seen[1].content and "8,000원" in model.seen[3].content  # 도구 결과가 모델에 돌아갑니다
    # 도구가 필요 없으면 기록이 없고, 잘못 부르면 멈추지 않고 모델에 알려 줍니다.
    assert core.answer_with_tools(FakeModel(AIMessage(content="답")), [], [fee]) == ("답", [])
    for wrong in (call({"minutes": "두 시간"}), call({"minutes": 60}, name="없는_도구")):
        model = FakeModel(wrong, AIMessage(content="답"))
        assert core.answer_with_tools(model, [], [fee]) == ("답", []) and "오류" in model.seen[1].content
    # 도구만 계속 부르면 정한 횟수에서 멈춥니다.
    assert core.answer_with_tools(FakeModel(*[call({"minutes": 60})] * core.MAX_TOOL_ROUNDS, AIMessage(content="끝")), [], [fee])[0] == "끝"


def test_time_left_tool():
    """고궁의 남은 시간 계산을 확인합니다. 볼 수 있는 시간은 입장 마감이 아니라 문 닫는 시각까지입니다."""
    def values(now, palace, arrive_at=""):
        result = rag.make_time_left_tool(now).invoke({"palace": palace, "arrive_at": arrive_at})
        return [row["값"] for row in result["결과"]] if "결과" in result else "오류"

    sunday = datetime(2026, 12, 27, 14, 17)
    assert values(sunday, "경복궁") == ["1시간 43분", "2시간 43분"]
    assert values(sunday.replace(second=40), "경복궁")[0] == "1시간 43분"
    assert values(sunday, "덕수궁") == ["5시간 43분", "6시간 43분"] == values(sunday, "창경궁")
    assert values(sunday, "경복궁", "15:30") == ["30분", "1시간 30분"]
    assert values(sunday, "경복궁", "17:00") == ["마감됨"] and values(sunday, "경복궁", "16:00")[1] == "1시간"
    assert values(sunday, "경복궁", "03:30") == values(sunday, "경복궁", "3시") == "오류"  # 모델이 24시간제로 고쳐 부르게 합니다
    assert values(datetime(2026, 12, 27, 8), "경복궁") == ["1시간", "7시간", "8시간"]
    assert values(datetime(2026, 12, 29, 10), "경복궁") == ["쉬는 날"] == values(datetime(2026, 12, 28, 10), "창덕궁")
    assert values(datetime(2026, 12, 28, 10), "종묘") == ["시간제 관람"]
    # 코드의 시각이 안내 문서와 같은지 봅니다.
    text = {name: rag.palace_paragraphs([number])[0].page_content for name, number in rag.HOURS_PARAGRAPH.items()}
    for palace, entries in core.PALACE_LAST_ENTRY.items():
        for months, entry in entries:
            close = (datetime.combine(sunday, entry) + core.CLOSE_AFTER_ENTRY).time()
            if palace != "종묘" or 12 in months:  # 종묘는 11~1월 시간만 문서에 있습니다
                assert f"{entry:%H:%M}" in text[palace] and f"~{close:%H:%M}" in text[palace], (palace, entry)

    # 남은 시간을 묻지 않거나 내일을 물으면 전처럼 문서에서 찾습니다.
    for question in ("경복궁 몇 시까지 해?", "내일 경복궁 몇 시간 볼 수 있어?", "창덕궁 후원 마감까지 얼마나 남았어?", "여의도까지 얼마나 걸려?"):
        assert rag.guide_tools(question, sunday) == ([], []), question
    before = [{"role": "user", "text": "지금 경복궁 가도 돼?"}, {"role": "assistant", "text": "네"}]
    left = [*before, {"role": "user", "text": "마감까지 얼마나 남았어?"}]
    assert core.time_left_query(left, "", {"action": "missing_info"}).startswith("경복궁")
    both = [{"role": "user", "text": "지금 덕수궁 사람 많아? 얼마나 볼 수 있어?"}]
    assert core.time_left_query(both, "", {}) == "덕수궁 얼마나 볼 수 있어?"
    assert core.time_left_query([*before, {"role": "user", "text": "몇 시에 가면 좋아?"}], "", {}) == ""


def test_palace_fee_tool():
    """고궁 요금 도구의 총액과, 모델이 사람을 잘못 세었을 때 되돌려 보내는 것을 확인합니다."""
    def total(question, **people):
        result = rag.make_palace_fee_tool(question).invoke(people)
        return result["결과"][-1]["값"] if "결과" in result else "오류"

    family = "어른 2명, 7살 아이 1명이면 경복궁 얼마야?"
    assert total(family, ages=[7], adults=2) == "6,000원"
    assert total(family, adults=2, children=1) == "오류"  # 말한 나이를 빠뜨렸습니다
    assert total(family, ages=[7, 30, 30]) == "오류"  # 말하지 않은 나이를 지어냈습니다
    assert total("경복궁이랑 덕수궁 어른 3명 얼마야?", adults=3) == "12,000원"
    assert total("부모님 두 분 68세, 나 30살인데 창덕궁 얼마야?", ages=[68, 68, 30]) == "3,000원"
    # 나이를 말한 사람을 adults에 또 세면 되돌려 보내고, 정말 어른이 더 있으면 받습니다.
    mixed = "외국인 친구 20살이랑 나 30살 경복궁 얼마야?"
    assert total(mixed, foreign_ages=[20], ages=[30]) == "6,000원"
    assert total(mixed, foreign_ages=[20], ages=[30], adults=2) == "오류"
    assert total("70살 어머니랑 30살인 나, 덕수궁 얼마야?", ages=[70, 30], adults=1) == "오류"
    assert total("70살 어머니랑 어른 2명 덕수궁 얼마야?", ages=[70], adults=2) == "2,000원"
    assert total("친구들이랑 경복궁 얼마야?") == "오류"
    assert total("부모님이랑 셋이 덕수궁 얼마야?", adults=2, children=1) == "오류"  # 말하지 않은 아이를 세었습니다
    # 후원은 전각 관람권을 더하고, 문서에 없는 만 7세 미만은 빼고 알립니다.
    assert total("어른 2명이랑 아이 1명 후원 얼마야?", adults=2, children=1) == "18,500원"
    toddler = rag.make_palace_fee_tool("어른 2명이랑 5살 아이 후원 얼마야?").invoke({"ages": [5], "adults": 2})
    assert toddler["결과"][-1]["값"] == "16,000원" and "1명은 후원 금액에서 뺐어요" in toddler["참고"]
    # 단체 요금은 요금을 내는 사람이 10명일 때부터이고, 종묘에는 없습니다.
    assert total("어른 9명 경복궁 얼마야?", adults=9) == "27,000원" and total("어른 10명 경복궁 얼마야?", adults=10) == "24,000원"
    assert total("어른 10명 종묘 얼마야?", adults=10) == "10,000원"

    records = [{"도구": "calculate_palace_fee", "결과": [{"이름": "합계", "값": "16,000원", "풀이": ""}]}]
    assert rag.check_total("합계 16,000원이에요. 표는 12,345원이에요.", "", records) == "합계 16,000원이에요."
    assert rag.check_total("9,000원이에요.", "", records) == "모두 16,000원이에요."
    now = datetime(2026, 12, 27, 14)
    for question in ("경복궁 입장료 얼마야?", "한복 입은 어른 2명 경복궁 얼마야?", "어른 2명 서울숲 얼마야?", "어른 2명 경복궁 가도 돼?"):
        assert rag.guide_tools(question, now) == ([], []), question


def test_distance_tool():
    """장소 사이의 직선거리와, 거리를 묻는 말을 알아보는지 확인합니다."""
    places = core.load_places()

    def spots(*names):
        return [core.distance_spot({**core.find_places(name, places)[0], "asked": name}) for name in names]

    def measure(start, *ends):
        result = core.make_distance_tool(spots(start, *ends)).invoke({"start": start, "destinations": list(ends)})
        return [(row["이름"], float(row["값"].strip("약 km"))) for row in result["결과"]]

    # 지도에서 잰 값과 200m 안에서 맞아야 합니다. 묶인 장소의 가운데 좌표를 쓰면 여기서 걸립니다.
    for start, end, expected in (("경복궁", "덕수궁", 1.2), ("경복궁", "창덕궁", 1.2), ("창덕궁", "종묘", 0.9), ("경복궁", "남산타워", 2.9)):
        assert abs(measure(start, end)[0][1] - expected) <= 0.2, (start, end, measure(start, end))
    assert [name for name, _ in measure("DDP", "서울숲", "경복궁")] == ["경복궁", "서울숲공원"]  # 가까운 곳부터
    assert len(measure("경복궁", "덕수궁", "덕수궁")) == 1
    tool = core.make_distance_tool(spots("경복궁", "북촌"))
    for start, ends in (("경복궁", ["경복궁"]), ("경복궁", []), ("경복궁", ["부산"]), ("부산", ["북촌"])):
        assert "오류" in tool.invoke({"start": start, "destinations": ends}), (start, ends)
    assert spots("덕수궁길")[0]["name"] == "덕수궁길·정동길" and spots("광화문·덕수궁")[0]["name"] == "광화문·덕수궁"

    for question in ("경복궁에서 북촌 멀어?", "거기까지 걸어갈 수 있어?", "경복궁에서 덕수궁까지 얼마나 걸려?", "DDP에서 어디가 더 가까워?", "경복궁이랑 서울숲 사이 거리 알려줘"):
        assert core.DISTANCE_PATTERN.search(question) and not core.TIME_LEFT_PATTERN.search(question), question
    for question in ("경복궁 미세먼지 어때?", "오늘 먼지 많아?", "홍대 거리 공연 있어?", "먹거리 볼거리 많은 곳", "경복궁에서 가까운 지하철역", "마감까지 얼마나 남았어?"):
        assert not core.DISTANCE_PATTERN.search(question), question

    def call(name, places):
        return {"name": name, "args": {"places": places}}

    both = ["경복궁", "북촌"]
    route = core._distance_route([call("CheckDistance", both)], {"action": "reply"}, "경복궁에서 북촌 멀어?")
    assert route == {"action": "distance", "places": both, "condition": ""}
    compared = {"action": "compare", "places": both, "condition": "덜 붐비는 곳"}
    assert core._distance_route([], compared, "경복궁에서 북촌 멀어? 사람 많아?")["condition"] == "덜 붐비는 곳"
    assert core._distance_route([], compared, "경복궁이랑 북촌 가까워?")["condition"] == ""
    assert core._distance_route([call("CheckDistance", ["북촌"])], {"action": "reply"}, "북촌 멀어?")["text"] == core.CHAT_ASK_START_MESSAGE


def test_temperature_match():
    """"영하"처럼 말로 쓴 기온도 데이터와 비교하고, 틀린 기온은 걸러 내는지 확인합니다."""
    for stated, actual, matched in (
        ("영하", "-1.3도", True), ("영하 1도", "-1.3도", True), ("-1.3도", "-1.3도", True), ("12도", "12.4도", True),
        ("영상", "-1.3도", False), ("1.3도", "-1.3도", False), ("영하", "3도", False), ("영하 5도", "-1.3도", False), ("추움", "-1.3도", False),
    ):
        assert (find_mismatches({"기온": stated}, {"기온": actual}) == []) is matched, (stated, actual)


def test_asked_guide_query():
    """Solar가 검색 문장에 끼워 넣은, 묻지 않은 주제를 빼는지 확인합니다."""
    for texts, query, expected in (
        (["오늘 주말인데 경복궁 가도돼?"], "경복궁 오늘 주말 운영 시간 입장료", ""),
        (["경복궁 입장료 얼마야?", "오늘 주말인데 경복궁 가도 돼?"], "경복궁 오늘 주말 운영 시간 입장료", ""),
        (["오늘 덕수궁 열었어? 사람 많아?"], "덕수궁 오늘 운영 시간 입장료", "덕수궁 오늘 운영 시간"),
        (["경복궁 얼마야? 사람 많아?"], "경복궁 입장료 쉬는 날", "경복궁 입장료"),
        (["경복궁 입장료 얼마야?", "그럼 덕수궁은?"], "덕수궁 입장료", "덕수궁 입장료"),
        (["경복궁에 강아지 데려가도 돼? 지금 붐벼?"], "경복궁 강아지 동반", "경복궁 강아지 동반"),
        (["한강에서 치맥해도 돼? 사람 많아?"], "한강공원 치맥", "한강공원 치맥"),
    ):
        history = [{"role": "user", "text": text} for text in texts]
        assert core.asked_guide_query(query, history) == expected, texts


def test_focus_on_question():
    """실시간 질문에는 이용 안내를 찾지 않고, 물은 값만 Solar에 넘기는지 확인합니다."""
    for question, places, expected in (
        ("비 오는데 경복궁 가도 될까?", ["경복궁"], True),
        ("오늘 주말인데 경복궁 가도돼?", ["경복궁"], True),
        ("오늘 아이랑 덕수궁 가도 돼?", ["덕수궁"], True),
        ("경복궁에 강아지 데려가도 돼? 지금 사람 많아?", ["경복궁"], False),
        ("경복궁 가도 돼? 유모차 빌려줘?", ["경복궁"], False),
        ("한강에서 치맥해도 돼? 지금 붐벼?", ["한강"], False),
        ("덕수궁 열었어? 사람 많아?", ["덕수궁"], False),
        ("경복궁 얼마야? 지금 가도 돼?", ["경복궁"], False),
    ):
        assert core.is_live_question(question, places) == expected, question

    summary = {
        "장소명": "서울숲공원", "혼잡도 단계": "보통", "강수 형태": "없음", "기온": "1", "미세먼지 등급": "좋음",
        "추천 방문 시간": "21:00", "추천 이유": "한산", "오늘 비·눈 예보": "없음",
    }
    assert core.focus_summary(summary, "") == core.focus_summary(summary, "지금 서울숲 가도 돼?") == summary
    assert set(core.focus_summary(summary, "서울숲 사람 많아?")) == {"장소명", "혼잡도 단계"}
    assert {"혼잡도 단계", "추천 방문 시간"}.isdisjoint(core.focus_summary(summary, "서울숲 저녁에 비 와?"))
    assert set(core.focus_summary(summary, "서울숲 미세먼지 어때?")) == {"장소명", "미세먼지 등급"}
    assert set(core.focus_summary(summary, "서울숲 지금 추워?")) == {"장소명", "기온"}
    quiet = {**summary, "혼잡도 단계": "여유"}
    assert "추천 방문 시간" not in core.focus_summary(quiet, "서울숲 가도 돼?")
    assert "추천 방문 시간" in core.focus_summary(quiet, "서울숲 몇 시에 가는 게 좋아?")
    assert "오늘 비·눈 예보" not in core.focus_summary({**summary, "관람 상태": "입장 마감"}, "경복궁 가도 돼?")


def test_closed_answer():
    """들어갈 수 없는 고궁은 까닭만 답하고, 혼잡도나 날씨만 물으면 Solar에 맡기는지 확인합니다."""
    closed = {"관람 상태": "입장 마감", "관람 안내": "마감 안내", "혼잡도 단계": "여유"}
    for question in ("", "오늘 주말인데 경복궁 가도돼?", "비 오는데 경복궁 가도 될까?", "경복궁 몇 시에 가는 게 좋아?"):
        assert core.closed_answer(closed, question) == "마감 안내", question
        assert core.closed_answer({**closed, "관람 상태": "관람 가능"}, question) is None
    for question in ("경복궁 지금 사람 많아?", "경복궁 날씨 어때?"):
        assert core.closed_answer(closed, question) is None


def test_guide_rules():
    """나이와 쉬는 날을 코드가 바르게 계산하는지 확인합니다."""
    assert "20살 내국인은 고궁에 무료로" in rag.free_entry_answer("20살인데 경복궁 입장료 내야 해?")
    assert "20살 외국인" not in (rag.free_entry_answer("20살 외국인 친구 경복궁 입장료 얼마야?") or "")
    both = rag.free_entry_answer("70살 어머니랑 30살인 나, 덕수궁 입장료 얼마야?")
    assert "70살 내국인은 고궁에 무료로" in both and "30살 내국인은 입장료를 내야" in both
    for question in ("30살인데 창덕궁 얼마야?", "20살인데 창덕궁 후원 얼마야?", "20살인데 서울랜드 입장료 얼마야?", "경복궁 입장료 얼마야?"):
        assert rag.free_entry_answer(question) is None

    # 나중에 더한 문단만 따로 적은 날짜를 보여 주고, 적은 번호는 실제로 있는 문단이어야 합니다.
    assert [rag.checked_date("hangang", number) for number in (14, 15, 17)] == ["2026-12-19", "2026-12-20", "2026-12-20"]
    numbers_in_file = {(chunk.metadata["guide"], chunk.metadata["paragraph"]) for chunk in rag.guide_chunks()}
    for guide_id, guide in rag.GUIDES.items():
        assert all((guide_id, number) in numbers_in_file for number in guide.get("checked_paragraphs", {}))

    for question, total, numbers in (
        ("30살인데 창덕궁이랑 후원 다 보려면 얼마 들어?", "모두 8,000원", [8, 9]),
        ("창덕궁 후원 입장료 얼마야?", "모두 8,000원", [8, 9]),
        ("20살인데 창덕궁 후원 얼마야?", "모두 5,000원", [8, 9]),
        ("20살 외국인인데 창덕궁 후원 얼마야?", "모두 8,000원", [8, 9]),
        ("10살 아이 창덕궁 후원 입장료 얼마야?", "모두 2,500원", [8, 9]),
        ("경복궁이랑 덕수궁 둘 다 보면 얼마야?", "모두 4,000원", [8]),
        ("경복궁, 창덕궁, 창경궁, 덕수궁, 종묘 입장료 다 하면 얼마야?", "모두 9,000원", [8, 12]),
        # "4대궁"을 알아듣지 못해 Solar가 10,000원이라고 잘못 더한 질문입니다(2026-12-19).
        ("4대궁과 종묘 관람료 30살 내국인 입장료 (사용자가 쓴 말: 다섯 곳(4대궁과 종묘) 다 보려면?)", "모두 9,000원", [8, 12]),
        ("고궁 다섯 곳 입장료 합치면 얼마야?", "모두 9,000원", [8, 12]),
        ("4대궁 다 보려면 얼마야?", "모두 8,000원", [8, 12]),
        ("서울에 있는 궁 다 보려면 입장료 얼마야?", "모두 8,000원", [8, 12]),
        ("4대궁이랑 후원까지 보면 얼마야?", "모두 13,000원", [8, 9]),
        ("경복궁 덕수궁 다 보면 얼마야?", "모두 4,000원", [8]),
    ):
        answer, used = rag.total_fee_answer(question)
        assert total in answer and used == numbers, (question, answer, used)
    assert "20살 내국인은 고궁에 무료로" in rag.free_entry_answer("20살인데 4대궁 입장료 얼마야?")
    source = "1인용은 3,300원입니다. 과태료가 처음에는 100만원입니다."
    assert rag.remove_unknown_amounts("과태료는 1,000,000원이에요.", source) == "과태료는 1,000,000원이에요."
    assert rag.remove_unknown_amounts("한 시간에 3,300원이에요. 세 시간이면 9,000원이에요.", source) == f"한 시간에 3,300원이에요. {rag.NO_SUM_MESSAGE}"
    assert rag.remove_unknown_amounts("세 시간이면 9,000원이에요. 다만 할인돼요.", source) == rag.NO_SUM_MESSAGE
    two = rag.total_fee_answer("30살이랑 10살인데 후원 얼마야?")[0]
    assert "30살 내국인 한 사람은 모두 8,000원" in two and "10살 내국인 한 사람은 모두 2,500원" in two
    for question in (
        "경복궁 입장료 얼마야?", "창덕궁 후원 몇 시에 들어가?", "창덕궁 후원 보는 데 얼마나 걸려?", "5살 아이 후원 입장료 얼마야?",
        "한복 입으면 창덕궁이랑 경복궁 공짜야?", "20살인데 경복궁이랑 창덕궁 얼마야?", "덕수궁 돈덕전이랑 경복궁 몇 시까지 해?",
    ):
        assert rag.total_fee_answer(question) is None, question

    tuesday, sunday = datetime(2026, 12, 22), datetime(2026, 12, 20)
    assert "쉬는 날입니다" in rag.closed_day_facts("오늘 경복궁 열어?", tuesday)[0]
    assert "쉬는 요일이 아닙니다" in rag.closed_day_facts("오늘 덕수궁 열어?", tuesday)[0]
    assert "쉬는 날입니다" in rag.closed_day_facts("내일 창덕궁 열어?", sunday)[0]
    assert rag.closed_day_facts("경복궁 입장료 얼마야?", tuesday) == []

    chunks = {(chunk.metadata["guide"], chunk.metadata["paragraph"]): chunk.page_content for chunk in rag.guide_chunks()}
    assert chunks["palace", rag.FREE_ENTRY_PARAGRAPH].startswith("고궁에 무료로 들어갈 수 있는 사람")
    for name, fee in rag.ADMISSION_FEE.items():
        assert name in chunks["palace", rag.ADMISSION_PARAGRAPH] and f"{fee:,}원" in chunks["palace", rag.ADMISSION_PARAGRAPH]
    assert all(f"{fee:,}원" in chunks["palace", rag.GARDEN_PARAGRAPH] for _, fee in rag.GARDEN_FEES)
    fee_source = chunks["palace", rag.ADMISSION_PARAGRAPH] + chunks["palace", rag.PASS_PARAGRAPH]
    assert "10,000원" not in rag.remove_unknown_amounts("경복궁은 3,000원이라 다섯 곳은 총 10,000원입니다.", fee_source)
    assert f"통합관람권은 {rag.PASS_FEE:,}원" in chunks["palace", rag.PASS_PARAGRAPH]
    assert len({rag.chunk_id(chunk) for chunk in rag.guide_chunks()}) == len(chunks)


def test_events():
    """행사를 묻는 때를 날짜로 바꾸고, 장소와 종류로 거르는지 확인합니다."""
    friday = date(2026, 12, 25)
    for text, start, end in (
        ("이번 주말", date(2026, 12, 26), date(2026, 12, 27)),
        ("다음 주말", date(2027, 1, 2), date(2027, 1, 3)),
        ("다음 주", date(2026, 12, 28), date(2027, 1, 3)),
        ("내일", date(2026, 12, 26), date(2026, 12, 26)),
        ("12월 31일", date(2026, 12, 31), date(2026, 12, 31)),
        ("1월에", date(2027, 1, 1), date(2027, 1, 31)),
        ("다음 달", date(2027, 1, 1), date(2027, 1, 31)),
        ("새해 첫날", date(2027, 1, 1), date(2027, 1, 1)),
        ("크리스마스", friday, friday),
    ):
        assert events.asked_period(text, friday)[:2] == (start, end), text
    assert events.asked_period("주말", date(2026, 12, 27))[:2] == (date(2026, 12, 27), date(2026, 12, 27))
    assert events.asked_period("전시 알려줘", friday) is None

    def row(title, category, place, start, end, free="무료", lat="37.567", lng="127.010"):
        return {"TITLE": title, "CODENAME": category, "PLACE": place, "GUNAME": "중구", "IS_FREE": free,
                "STRTDATE": f"{start} 00:00:00.0", "END_DATE": f"{end} 00:00:00.0", "LAT": lat, "LOT": lng}

    loaded = events.parse_events([
        row("끝난 전시", "전시/미술", "DDP", "2026-01-01", "2026-12-24"),
        row("근처 전시", "전시/미술", "갤러리", "2026-12-20", "2026-12-26", free="유료"),
        row("긴 전시", "전시/미술", "DDP 1관", "2026-01-01", "2027-12-31"),
        row("먼 전시", "전시/미술", "미술관", "2026-12-01", "2027-12-31", lat="37.65", lng="127.07"),
        row("타종행사", "축제-시민화합", "보신각", "2026-12-31", "2027-01-01"),
        row("강좌", "교육/체험", "DDP", "2026-12-01", "2026-12-31"),
        row("뮤지컬", "뮤지컬/오페라", "대학로", "2027-01-05", "2027-01-06"),
    ], friday)
    places = [{"code": "POI083", "name": "DDP(동대문디자인플라자)", "lat": 37.567, "lng": 127.01}]

    def titles(*said, **task):
        task = {"place": "", "kind": "전체", "free": False, "keyword": "", "said": list(said), **task}
        return [event["title"] for event in events.find_events(loaded, task, places, friday)[0]]

    assert titles("DDP 전시", place="DDP") == ["긴 전시", "근처 전시"]
    assert titles("DDP 전시", "무료인 것만", place="DDP", free=True) == ["긴 전시"]
    assert titles("체험 행사") == ["강좌"] and "강좌" not in titles("행사")
    assert titles("축제 뭐 있어?") == ["타종행사"] and titles("타종 언제야?", keyword="타종") == ["타종행사"]
    assert titles("1월 뮤지컬") == ["뮤지컬"] and not titles("뮤지컬")

    for text, expected in (
        ("18:00 ~ 23:00", "18:00~23:00"),
        ("2026.12.31.(목) 23:15 ~ 2027.1.1.(금) 00:25", "23:15~00:25"),
        ("26. 12. 31.(목) 22:00 ~ 27.1.1.(금) 01:00", "22:00~01:00"),
        ("점등식 행사: 2026. 11. 27. 18:30~19:00 / 경관조성: 매일 17:00~22:00", "17:00~22:00"),
        ("(일-목) 17:30~22:00 / (금-토) 17:30~22:30", "17:30~22:00"),
        ("10:00~21:30 (금,토 ~24:30)", None), ("00:00~24:00", None), ("매일 06:00~24:00", None),
        ("17:00~18:35", None), ("평일 19:30, 주말 15:00", None), ("홈페이지 참고", None),
    ):
        assert events.night_hours(text) == expected, text


def test_chat_graph():
    """Solar와 API 대신 정해 둔 값을 넣어, 그래프가 길을 바르게 고르는지 확인합니다."""
    place = {"code": "POI008", "name": "경복궁"}
    chunks = rag.guide_chunks()
    calls = []

    def fake_feature_1(code, name, question, citydata, guide_answer, asked):
        assert asked in ("경복궁", "홍대")
        calls.append(("판단", guide_answer))
        return "한산해요.", {"장소명": name}, [], {}

    def fail(*_):
        raise core.SeoulAPIError("서울시 데이터를 불러오지 못했어요.")

    def run(chosen_route, **extra):
        calls.clear()
        with patch.object(core, "route_question", lambda *_: chosen_route):
            state = {"question": "질문", "history": [], "places": [place, {"code": "A", "name": "홍대 관광특구"}, {"code": "B", "name": "홍대입구역"}]}
            return chat_graph.invoke({**state, **extra})["replies"]

    check = {"action": "check", "places": ["경복궁"], "condition": ""}
    with (
        patch.object(core, "get_citydata", lambda code: {"code": code}),
        patch.object(core, "feature_1", fake_feature_1),
        patch.object(rag, "search_guides", lambda query: [(chunks[1 if query == "바꾼 문장" else 0], 1)]),
        patch.object(rag, "rewrite_query", lambda question, query: calls.append(("다시", query)) or "바꾼 문장"),
        patch.object(rag, "answer_from_chunks", lambda question, documents, now: ("문을 닫았어요.", documents[:1])),
    ):
        both = run({"action": "guide", "query": "운영 시간", "live": check})
        assert [item["kind"] for item in both] == ["guide", "check"] and calls == [("판단", "문을 닫았어요.")]
        assert [item["kind"] for item in run(check)] == ["check"] and calls == [("판단", "")]
        assert [item["kind"] for item in run({"action": "guide", "query": "운영 시간", "live": None})] == ["guide"] and not calls

        # 거리를 물으면 거리만 답하고, 혼잡도도 물었을 때만(condition) 비교를 함께 실행합니다.
        distance = {"action": "distance", "places": ["경복궁", "홍대입구역"], "condition": ""}
        with (
            patch.object(core, "feature_distance", lambda selected, question: ("가까워요.", [])),
            patch.object(core, "feature_2", lambda selected, condition: calls.append(condition) or (None, [], [])),
        ):
            assert [item["kind"] for item in run(distance)] == ["distance"] and not calls
            assert run({**distance, "condition": "덜 붐비는 곳"})[0]["kind"] == "distance" and calls == ["덜 붐비는 곳"]
            assert "안에 있어" in run({**distance, "places": ["경복궁", "경복궁"]})[0]["text"]
            waiting = run({**distance, "places": ["경복궁", "홍대"]})
            assert len(waiting[0]["options"]) == 2 and waiting[0]["task"]["route"]["action"] == "distance"

        # 이름이 여러 곳에 맞으면 이용 안내는 답하고, 고른 뒤에는 실시간 조회만 이어서 합니다.
        picking = run({"action": "guide", "query": "입장료", "live": {**check, "places": ["홍대"]}})
        assert picking[0]["kind"] == "guide" and len(picking[1]["options"]) == 2 and picking[1]["task"]["route"]["action"] == "check"
        picked = run(None, **{**picking[1]["task"], "chosen": {"홍대": place}})
        assert [item["kind"] for item in picked] == ["check"]

        # 행사는 다른 답과 함께 찾고, Solar가 설명을 쓰지 못해도 찾은 행사는 보여 줍니다.
        event = {"title": "전시", "end": 1}
        event_task = {"place": "", "kind": "전시", "free": False, "keyword": "", "said": ["전시"]}
        with (
            patch.object(events, "load_events", lambda: [event]),
            patch.object(events, "find_events", lambda *_: ([event], "오늘 서울에서 열리는 전시")),
            patch.object(events, "pick_events", fail),
        ):
            assert [item["kind"] for item in run({**check, "events": event_task})] == ["check", "events"]
            alone = run({"action": "events", "events": event_task})
            assert len(alone) == 1 and alone[0]["events"] == [event]
            waiting = run({**check, "places": ["홍대"], "events": event_task})
            assert "events" not in waiting[0]["task"]["route"] and waiting[1]["kind"] == "events"

        # 한쪽이 실패해도 다른 쪽은 답합니다.
        with patch.object(core, "get_citydata", fail):
            broken = run({"action": "guide", "query": "운영 시간", "live": check})
            assert broken[0]["kind"] == "guide" and isinstance(broken[1]["error"], core.SeoulAPIError)

        # 첫 문단에서 못 찾으면 검색 문장을 바꿔 한 번만 다시 찾습니다.
        with patch.object(rag, "answer_from_chunks", lambda question, documents, now: ("답", documents[1:]) if len(documents) > 1 else (None, [])):
            assert run({"action": "guide", "query": "처음 문장", "live": None})[0]["text"] == "답" and calls == [("다시", "처음 문장")]
        with patch.object(rag, "answer_from_chunks", lambda *_: (None, [])):
            assert run({"action": "guide", "query": "처음 문장", "live": None})[0]["text"] == rag.NOT_FOUND_MESSAGE and len(calls) == 1
            # 121곳에 없는 궁은 문서에서 찾아보고, 거기에도 없으면 장소가 없다고 안내합니다.
            assert "121곳" not in rag.NOT_FOUND_MESSAGE and "창경궁" in run({**check, "places": ["창경궁"]})[0]["text"]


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
        if test_case["kind"] == "feature_1":
            return judge_place_answer(result, summary)
        return judge_comparison(test_case["places"], result, ranking, summary)
    except Exception as exception:
        return "아니요", f"Solar 판정 호출 오류: {type(exception).__name__}: {exception}"


def test_bukchon_comparison():
    """모델이 북촌을 추천해도 제한 시간에는 총평을 바로잡고 순위는 보존합니다."""
    places = [p for p in core.load_places() if p["name"] in ("경복궁", core.BUKCHON)]
    assert len(places) == 2
    question = "북촌한옥마을이랑 경복궁 중 어디가 나아?"
    suggestion = "지금 가기 좋은 곳은 북촌한옥마을입니다."
    original_visit = core.palace_visit

    def citydata(code):
        return {"LIVE_PPLTN_STTS": [{"AREA_CONGEST_LVL": "여유" if code == "POI066" else "보통"}],
                "WEATHER_STTS": [{"PRECPT_TYPE": "없음"}]}

    for hour in (19, 14, 9, 10, 17):
        now = datetime(2026, 12, 23, hour)
        with (
            patch.object(core, "_current_hour", return_value=now),
            patch.object(core, "visit_for", side_effect=lambda name, asked="": original_visit(name, now, asked)),
            patch.object(core, "classify_condition", return_value="기본"),
            patch.object(core, "get_citydata", side_effect=citydata),
            patch.object(core, "ChatUpstage") as model,
        ):
            model.return_value.with_structured_output.return_value.invoke.side_effect = lambda _: core.CompareResult(
                out_of_scope=False, conclusion=suggestion,
                places=[core.PlaceComment(name=core.BUKCHON, comment=suggestion)],
            )
            comparison, ranks, summaries = core.feature_2(places, question)
            assert ranks == core.rank_places(summaries) and ranks[0]["장소명"] == core.BUKCHON
            route = {"action": "compare", "places": [core.BUKCHON, "경복궁"], "condition": question}
            reply = chat_graph.invoke({"question": question, "history": [], "places": places, "route": route})["replies"][0]
            assert reply["kind"] == "compare" and reply["text"] == comparison.conclusion
            assert core.ZONE_NOTICE in reply["text"]
            assert (suggestion in reply["text"]) == (10 <= hour < 17)
            if not 10 <= hour < 17:
                assert suggestion not in comparison.places[0].comment
                assert "레드존을 관광할 수 없어요" in reply["text"]


def test_mixed_access_questions():
    for live in ("주차돼?", "따릉이 있어?", "지하철역은?", "도로 상황 어때?", "2시간 주차하면 얼마야?"):
        for question in (f"국립중앙박물관 {live} 음식 먹어도 돼?", f"국립중앙박물관 음식 먹어도 돼? {live}"):
            guide, real = wiki_tool.split_live_question(question)
            assert "음식" in guide and live not in guide
            assert live in real and "음식" not in real and "국립중앙박물관" in real
            history = [{"role": "user", "text": question}]
            assert wiki_tool.wiki_question(history, [], guide) == guide
            assert wiki_tool.wiki_question(history, [], real) is None
    assert wiki_tool.split_live_question("국립중앙박물관 2시간 주차하면 얼마야?") is None


def test_wiki_tool():
    def call(titles):
        return wiki_tool.read_wiki.invoke({"titles": titles})

    titles = list(wiki_tool.catalog())
    assert len(call(titles[:6])["결과"]) == 6
    for invalid in ([], titles[:7], ["../core.py"], ["변경 기록"], ["음식", "목차에 없는 문서"]):
        assert "오류" in call(invalid)
    row = call([unicodedata.normalize("NFD", "음식")])["결과"][0]
    assert row["값"] == "음식.md" and "음식물을 가지고 들어갈 수 없습니다" in row["풀이"]
    assert all(link["url"].startswith("https://") for s in wiki_tool.reference(row)["sources"] for link in s["links"])
    assert len(wiki_tool.reference(row, "국립중앙박물관 음식")["sources"]) == 1
    assert len(wiki_tool.reference(row, "음식 먹을 수 있는 곳")["sources"]) > 1
    with TemporaryDirectory() as temp, patch.object(wiki_tool, "ROOT", Path(temp)):
        (Path(temp) / "index.md").write_text("- [음식](음식.md) — 음식 안내\n- [외부](../밖.md) — 오류")
        (Path(temp) / unicodedata.normalize("NFD", "음식.md")).write_text("검증")
        assert call(["음식"])["결과"][0]["풀이"] == "검증"
        assert "오류" in call(["외부"])
    with patch.object(wiki_tool, "ChatUpstage"), patch.object(core, "answer_with_tools", return_value=("허용됩니다.", [])):
        assert wiki_tool.answer_wiki("음식은?") == (wiki_tool.NOT_FOUND, None)
    check = wiki_tool.checked_answer
    for clock in ("오전 10시", "10시", "10:00"):
        assert check(clock, "", ["10:00"]) == clock
        assert check("10:00", "", [clock]) == "10:00"
    key = "저녁 7시에는 구경할 수 없습니다."
    assert check("8천 원입니다. " + key + " 21:00입니다.", "저녁 7시에 가도 돼?", ["10:00–17:00"]) == key
    assert check("19:00에는 안 됩니다.", "저녁 7시", []) == "19:00에는 안 됩니다."
    assert not check("오후 10시에 1,000원입니다.", "1,000원?", ["오전 10시"])
    assert not check("1,000원입니다.", "1,000원?", ["10,000원"])
    assert check("10만 원", "", ["100,000원"]) == "10만 원"
    assert not check("10시 30분", "", ["10시"])
    places = core.load_places()

    def route(*texts):
        return wiki_tool.wiki_question([{"role": "user", "text": text} for text in texts], places)

    for text in ("한강공원에 돗자리 돼?", "경복궁 입장료", "국립중앙박물관 주차 요금", "서울대공원 날씨",
                 "북촌 지금 사람 많아?", "북촌 오늘 몇 시에 가면 좋을까?", "북촌에서 경복궁까지 거리", "서울대공원 행사 시간", "월요일에 여는 곳"):
        assert route(text) is None, text
    for text in ("어린이박물관 예약", "서울대공원 동물원 요금", "테마가든 관람 시간", "촬영 가능한 곳",
                 "음식 먹어도 되는 곳", "강아지 데려갈 수 있는 곳", "흡연 가능한 곳", "자전거 탈 수 있는 곳"):
        assert route(text), text
    assert "입장료" in route("경복궁 입장료 얼마야?", "국립중앙박물관은?")
    assert route("경복궁 지금 사람 많아?", "국립중앙박물관은?") is None
    assert route("경복궁 날씨 어때?", "국립중앙박물관은?") is None
    assert "입장료" in route("경복궁 입장료 얼마야?", "국립중앙박물관은?", "서울대공원은?")
    assert "고궁과 한강공원의 이용 안내만" not in rag.NOT_FOUND_MESSAGE
    assert "국립중앙박물관" in rag.NOT_FOUND_MESSAGE
    for query, title in (("강아지 데려갈 수 있는 곳", "반려동물"), ("음식 먹어도 되는 곳", "음식"),
                         ("흡연 가능한 곳", "흡연"), ("촬영 가능한 곳", "촬영"), ("자전거 탈 수 있는 곳", "자전거"),
                         ("한강공원과 경복궁 돗자리 비교", "돗자리와 텐트")):
        assert wiki_tool.comparison_rules(query) == {title}
    reader = wiki_tool.wiki_reader({"반려동물": wiki_tool.catalog()["반려동물"]})
    assert reader.args["titles"]["items"]["enum"] == ["반려동물"]
    rejected = reader.invoke({"titles": ["반려동물 동반", "서울대공원"]})
    assert "오류" in rejected and rejected["선택 가능한 제목"] == ["반려동물"]
    assert reader.name == "read_wiki" and len(reader.invoke({"titles": ["반려동물"]})["결과"]) == 1
    assert route("그럼 강아지는?") is None
    assert route("국립중앙박물관 입장료", "월요일에 여는 곳") is None
    assert "국립중앙박물관" in route("국립중앙박물관에 음식 가져가도 돼?", "그럼 강아지는?")
    assert route("국립중앙박물관 입장료", "경복궁은?", "그럼 강아지는?") is None


def test_bukchon_hours():
    data = {"LIVE_PPLTN_STTS": [{"AREA_CONGEST_LVL": "보통", "FCST_PPLTN": [
        {"FCST_TIME": f"2026-12-24 {h:02}:00", "FCST_PPLTN_MIN": "10", "FCST_PPLTN_MAX": "20",
         "FCST_CONGEST_LVL": "보통" if h in (10, 16) else "여유"} for h in (9, 10, 16, 17, 19)
    ]}]}
    for hour, expected in ((9, "10:00"), (16, "16:00"), (17, None), (19, None)):
        with patch.object(core, "_current_hour", return_value=datetime(2026, 12, 24, hour)):
            summary, forecasts, _ = core.place_status(core.BUKCHON, data)
        with patch.object(core, "_current_hour", return_value=datetime(2026, 12, 24, hour)):
            timed = core.feature_1("POI066", core.BUKCHON, "오늘 몇 시에 가면 좋을까?", data)[0]
        assert ("추천할 시각이 없어요" in timed) == (expected is None)
        assert wiki_tool.times(timed) == {(10, 0), (17, 0)} | wiki_tool.times(expected or "")
        assert summary.get("추천 방문 시간") == expected
        assert [f["시각"].strftime("%H:%M") for f in forecasts if f["추천"]] == ([expected] if expected else [])
        answer = core.bukchon_answer("한산합니다. 저녁 7시를 추천합니다.", summary)
        assert "저녁 7시" not in answer and "북촌로11길" in answer and "10:00~17:00" in answer
        assert ("추천 방문 시간" in answer) == bool(expected)
        reply = core.bukchon_answer("혼잡도는 보통입니다. 날씨 정보는 없습니다.", summary, "북촌 사람 많아?")
        assert "날씨" not in reply and "보통" in reply
        assert "19시" in core.bukchon_answer("19시에는 눈이 와요.", summary, "북촌 날씨는?")


# 기존 안내 문단 평가와 별도로 앱의 실제 대화 그래프에서 호출과 결론을 함께 확인합니다.
WIKI_CASES = [
    ("국립중앙박물관에 음식 가져가도 돼?", "음식.md", ("음식", "없|금지|안 되|불가")),
    ("서울대공원에 강아지 데려가도 돼?", "반려동물.md", ("동물원", "테마가든", "안내견", "목줄|줄을|리드줄", "없|금지|불가|안 되")),
    ("돗자리 펴도 되는 곳은 어디야?", "돗자리와_텐트.md", ("한강공원", "언제|가능|펼 수|상관없이|관계없이")),
    ("북촌한옥마을 저녁 7시에 구경 가도 돼?", "북촌한옥마을.md", ("북촌로11길", "레드존", "없|금지|안 되|불가|안 돼")),
    ("경복궁 입장료 얼마야?", None, ("3,?000원|3천 원",)),
    ("강남역 지금 사람 많아?", None, ("혼잡|붐|여유|보통|한산|많|적|북적",)),
    ("국립중앙박물관 입장료 얼마야?", "국립중앙박물관_입장료.md", ("상설전시관.{0,40}무료",)),
    ("그럼 강아지는?", "반려동물.md", ("안내견", "없|금지|불가|안 되|안 돼")),
]


def wiki_chat_rows():
    places = core.load_places()
    previous = []
    for i, (question, filename, patterns) in enumerate(WIKI_CASES, 1):
        history = (previous if question == "그럼 강아지는?" else []) + [{"role": "user", "text": question}]
        replies = chat_graph.invoke({"question": question, "history": history, "places": places})["replies"]
        answer = " ".join(item["text"] for item in replies)
        if i == 1:
            previous = history + [{"role": "assistant", "text": answer}]
        files = [d["filename"] for r in replies if r.get("wiki") and r["wiki"]["tool"] == "read_wiki"
                 for d in r["wiki"]["documents"]]
        correct = (filename in files if filename else not files and not any(r.get("kind") == "wiki" for r in replies))
        if filename == "북촌한옥마을.md":
            correct &= {(10, 0), (17, 0), (19, 0)} <= wiki_tool.times(answer)
        if question == "그럼 강아지는?":
            correct &= "국립중앙박물관" in answer
        correct &= all(re.search(pattern, answer) for pattern in patterns)
        yield f"위키 {i}", question, "예" if correct else "아니요", f"{', '.join(files) or '위키 미사용'} / {answer}"


def wiki_revision_rows():
    """새 장소로 바꾼 대화, 실시간과 섞인 질문, 규칙 비교를 실제 챗봇으로 확인합니다."""
    places = core.load_places()

    def ask(question, history):
        history.append({"role": "user", "text": question})
        replies = chat_graph.invoke({"history": history, "question": question, "places": places})["replies"]
        history.extend({"role": "assistant", "text": r["text"]} for r in replies)
        return replies

    for i, previous in enumerate(("경복궁 입장료 얼마야?", "경복궁 지금 사람 많아?", "경복궁 날씨 어때?",
                                  None, None), 1):
        history = []
        if previous:
            ask(previous, history)
            question = "국립중앙박물관은?"
        elif i == 4:
            question = "국립중앙박물관 지금 사람 많아? 음식 먹어도 돼?"
        else:
            question = "강아지 데려갈 수 있는 곳 알려줘"
        replies = ask(question, history)
        kinds = [r.get("kind") for r in replies]
        files = [d["filename"] for r in replies if r.get("wiki") for d in r["wiki"]["documents"]]
        answer = " / ".join(r["text"] for r in replies)
        if i == 1:
            ok = kinds == ["wiki"] and "국립중앙박물관_입장료.md" in files and re.search(r"상설전시관.{0,50}무료", answer)
        elif i in (2, 3):
            topic = r"붐|혼잡|보통|여유|사람|한산" if i == 2 else r"날씨|기온|맑|흐|비|눈|℃"
            ok = kinds == ["check"] and "국립중앙박물관" in replies[0]["place_name"] and re.search(topic, answer)
        elif i == 4:
            ok = (kinds == ["wiki", "check"] and "음식.md" in files
                  and re.search(r"음식.*(?:없|금지|안 돼|불가|안 되)", replies[0]["text"])
                  and "국립중앙박물관" in replies[1]["place_name"]
                  and re.search(r"붐|혼잡|보통|여유|사람|한산", replies[1]["text"])
                  and not re.search(r"음식|반입|섭취", replies[1]["text"]))
        else:
            ok = (files == ["반려동물.md"] and all(term in answer for term in ("한강공원", "서울대공원", "동물원", "테마가든", "안내견", "장애인 보조견"))
                  and re.search(r"테마가든.{0,65}(없|금지|안 돼|불가|안 되|제한|안내견만)", answer)
                  and not re.search(r"확인되지|미확인|확인된 내용 없", answer))
        label = f"{previous} → {question}" if previous else question
        source = ", ".join(files) or ("실시간" if kinds == ["check"] else "문서 조회 실패")
        yield f"대화 점검 {i}", label, "예" if ok else "아니요", f"{source} / {answer}"


def museum_chat_rows():
    places = core.load_places()
    for name in (core.MUSEUM, core.FAMILY_PARK):
        question = f"{name} 지금 가도 돼?"
        history = [{"role": "user", "text": question}]
        replies = chat_graph.invoke({"question": question, "history": history, "places": places})["replies"]
        answer = " / ".join(r["text"] for r in replies)
        ok = [r.get("kind") for r in replies] == ["check"]
        if ok:
            summary = replies[0]["summaries"][0]
            ok = summary["장소명"] == core.MUSEUM_SITE
            if name == core.MUSEUM:
                ok = ok and "관람 안내" in summary and summary["관람 안내"] in answer
                if summary.get("지금 입장 불가") and summary["관람 상태"] != "관람 가능":
                    ok = ok and "추천 방문 시간" not in summary
            else:
                ok = ok and "관람 안내" not in summary and not re.search("입장 마감|휴관|휴실", answer)
        yield name, question, "예" if ok else "아니요", answer


def mixed_parking_row():
    question = "국립중앙박물관 주차돼? 음식 먹어도 돼?"
    history = [{"role": "user", "text": question}]
    replies = chat_graph.invoke({"question": question, "history": history, "places": core.load_places()})["replies"]
    ok = [r.get("kind") for r in replies] == ["wiki", "access"]
    if ok:
        wiki, access = replies
        ok = (wiki.get("wiki") and any(doc["filename"] == "음식.md" for doc in wiki["wiki"]["documents"])
              and re.search(r"음식.*(?:없|금지|안 돼|불가|안 되)", wiki["text"])
              and "주차" in access["text"] and not re.search("음식|섭취|반입", access["text"]))
    return "주차와 규칙", question, "예" if ok else "아니요", " / ".join(r["text"] for r in replies)


def main():
    load_dotenv(".env", override=True)
    test_find_mismatches()
    test_fix_misread_values()
    test_rank_places()
    test_rank_places_by_traffic()
    test_rank_blocked_palace()
    test_visit_time_with_weather()
    test_palace_visit_time()
    test_museum_hours()
    test_museum_dialogue()
    test_changed_place()
    test_palace_holidays()
    test_fee_follow_up()
    test_find_places()
    test_summarize_access()
    test_parking_fee_tool()
    test_time_left_tool()
    test_palace_fee_tool()
    test_distance_tool()
    test_temperature_match()
    test_asked_guide_query()
    test_focus_on_question()
    test_closed_answer()
    test_guide_rules()
    test_events()
    test_chat_graph()
    test_wiki_tool()
    test_mixed_access_questions()
    test_bukchon_hours()
    test_bukchon_comparison()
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
    for index, case in enumerate(GUIDE_CASES, start=1):
        verdict, reason = run_guide_case(case)
        rows.append((f"안내 {index}", case["text"], verdict, reason))
    for index, case in enumerate(TOOL_CASES, start=1):
        verdict, reason = run_tool_case(case)
        rows.append((f"도구 {index}", case["text"], verdict, reason))
    for index, case in enumerate(CONDITION_CASES, start=1):
        verdict, reason = run_condition_case(case)
        rows.append((f"조건 {index}", case["text"], verdict, reason))

    rows.extend(wiki_chat_rows())
    rows.extend(wiki_revision_rows())
    rows.extend(museum_chat_rows())
    rows.append(mixed_parking_row())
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

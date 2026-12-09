"""서울 나들이 앱의 데이터 처리와 Solar 호출 기능입니다."""
import csv
import os
from datetime import datetime, time
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests

from solar import chat

# 바꿀 자리: SYSTEM_PROMPT 와 생성 파라미터
SYSTEM_PROMPT = """너는 서울 나들이 판단 도우미다. 사용자에게 제공된 장소의 실시간 요약 데이터만 근거로 답한다.
제목 없이, 지금 가기 좋은지 판단하는 한 문장과 데이터에 근거한 이유 2~3개만 한국어로 답한다.
이유를 쓸 때 혼잡도와 날씨 수치나 상태를 다시 나열하지 않는다.
지금 혼잡도가 보통 이상이면 추천 방문 시간을 함께 안내하고, 운영 시간은 확인이 필요하다고 덧붙인다. 추천 방문 시간이 제공된 경우에만 이를 안내한다.
요약 데이터에 없는 수치나 사실을 만들지 않는다. 정보가 없으면 확인할 수 없다고 말한다."""
COMPARISON_SYSTEM_PROMPT = """너는 서울 나들이 장소 비교 도우미다. 사용자가 입력한 조건과 제공된 장소별 실시간 요약 데이터만 근거로 장소를 비교한다.
조건이 서울 나들이 장소 선택과 관계없으면 다른 내용을 답하지 말고 정확히 다음 문장만 출력한다: 나들이와 관계없는 조건입니다.
각 장소는 장소명 다음 줄에 혼잡도와 날씨가 사용자 조건에 맞는지 친근한 한두 문장으로 설명한다. ✅/❌ 아이콘이나 세부 조건별 줄은 쓰지 않는다.
예:
1위. 경복궁
사람이 적어 한산하지만 지금 약한 비가 와요.
순위는 비가 오지 않는 곳을 먼저 두고, 그다음 혼잡도가 낮은 순으로 정한다. 혼잡도 단계 순서는 여유 < 보통 < 약간 붐빔 < 붐빔이다. 비 여부와 혼잡도는 제공된 데이터만으로 판단한다.
비 여부와 혼잡도가 모두 같은 장소는 공동 순위로 표시하고, 다음 순위는 공동 순위 장소 수만큼 건너뛴다.
제공된 장소가 한 곳뿐이면 순위를 매기지 않고 장소명만 쓴 뒤, 같은 친근한 한두 문장 형식으로 설명한다.
설명은 제공된 데이터에 근거해야 하며, 데이터에 없는 수치나 사실을 만들지 않는다. 판단에 필요한 값이 없으면 알 수 없다고 밝힌다.
마지막 총평은 위 결과를 반복하지 말고 '그래서 지금 어디로 가면 좋은지' 한 문장으로 추천하며, 충족하지 못한 조건이 있으면 보완 방법(예: 비가 오면 우산 챙기기)도 그 문장에 함께 쓴다.
모든 답은 한국어로 작성한다."""
OUT_OF_SCOPE_MESSAGE = "나들이와 관계없는 조건입니다."
MODEL = "solar-mini-4-5"
TEMPERATURE = 0.3  # 낮을수록 같은 입력에 비슷한 답이 나옵니다
MAX_TOKENS = 1200  # 답 길이의 상한(토큰 수). 작으면 답이 중간에 잘립니다

BASE_DIR = Path(__file__).resolve().parent
PLACES_CSV = BASE_DIR / "data" / "seoul_places.csv"
SEOUL_API_URL = "http://openapi.seoul.go.kr:8088/{key}/json/citydata/1/5/{place_code}"
KEY_HELP = ".env 파일에 UPSTAGE_API_KEY와 SEOUL_API_KEY를 설정합니다. 키 값은 화면이나 코드에 적지 않습니다."


class SeoulAPIError(Exception):
    """서울시 실시간 도시데이터를 가져오거나 해석하지 못했을 때 발생합니다."""


def load_places():
    with PLACES_CSV.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required_columns = {"AREA_CD", "AREA_NM"}
        if not required_columns.issubset(reader.fieldnames or []):
            raise ValueError("장소 CSV에 AREA_CD와 AREA_NM 열이 필요합니다.")
        return [
            {"code": row["AREA_CD"].strip(), "name": row["AREA_NM"].strip()}
            for row in reader
            if row.get("AREA_CD", "").strip() and row.get("AREA_NM", "").strip()
        ]


def first_record(section):
    if isinstance(section, list):
        return section[0] if section and isinstance(section[0], dict) else {}
    return section if isinstance(section, dict) else {}


def get_citydata(place_code):
    api_key = os.getenv("SEOUL_API_KEY", "").strip()
    if not api_key:
        raise SeoulAPIError("서울시 API 키가 설정되지 않았습니다. .env의 SEOUL_API_KEY를 확인해 주세요.")

    url = SEOUL_API_URL.format(
        key=quote(api_key, safe=""),
        place_code=quote(place_code, safe=""),
    )
    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as error:
        raise SeoulAPIError("서울시 실시간 데이터를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.") from error

    citydata = payload.get("CITYDATA") if isinstance(payload, dict) else None
    if not isinstance(citydata, dict):
        raise SeoulAPIError("서울시에서 해당 장소의 실시간 데이터를 받지 못했습니다.")
    return citydata


def summarize_citydata(place_name, citydata):
    population = first_record(citydata.get("LIVE_PPLTN_STTS"))
    weather = first_record(citydata.get("WEATHER_STTS"))
    weather_forecast = first_record(weather.get("FCST24HOURS"))
    fields = [
        ("혼잡도 단계", population, "AREA_CONGEST_LVL"),
        ("혼잡도 설명", population, "AREA_CONGEST_MSG"),
        ("인구 정보 기준 시각", population, "PPLTN_TIME"),
        ("기온", weather, "TEMP"),
        ("체감 온도", weather, "SENSIBLE_TEMP"),
        ("강수량", weather, "PRECIPITATION"),
        ("강수 형태", weather, "PRECPT_TYPE"),
        ("강수 안내", weather, "PCP_MSG"),
        ("초미세먼지", weather, "PM25"),
        ("미세먼지", weather, "PM10"),
        ("날씨 정보 기준 시각", weather, "WEATHER_TIME"),
        ("날씨 예보 하늘 상태", weather_forecast, "SKY_STTS"),
    ]
    summary = {"장소명": place_name}
    for label, source, key in fields:
        value = source.get(key)
        if value not in (None, "", "-", "정보없음"):
            summary[label] = value
    if len(summary) == 1:
        raise SeoulAPIError("서울시 응답에 혼잡도와 날씨 정보가 없습니다.")
    return summary


def summarize_forecasts(citydata):
    """예측 목록을 차트 데이터로 만들고, 오늘 22시 전 최저 혼잡 시간대를 고릅니다."""
    population = first_record(citydata.get("LIVE_PPLTN_STTS"))
    raw_forecasts = population.get("FCST_PPLTN")
    if not isinstance(raw_forecasts, list) or not raw_forecasts:
        return [], None

    today = datetime.now(ZoneInfo("Asia/Seoul")).date()
    forecasts = []
    candidates = []
    congestion_order = {"여유": 0, "보통": 1, "약간 붐빔": 2, "붐빔": 3}

    for item in raw_forecasts:
        if not isinstance(item, dict):
            continue
        try:
            forecast_time = datetime.fromisoformat(str(item["FCST_TIME"]).replace("Z", "+00:00"))
            if forecast_time.tzinfo is not None:
                forecast_time = forecast_time.astimezone(ZoneInfo("Asia/Seoul"))
            population_min = int(item["FCST_PPLTN_MIN"])
            population_max = int(item["FCST_PPLTN_MAX"])
            congestion = str(item["FCST_CONGEST_LVL"]).strip()
        except (KeyError, TypeError, ValueError):
            continue

        forecasts.append({
            "시각": forecast_time,
            "예측 인구 최소": population_min,
            "예측 인구 최대": population_max,
            "예측 혼잡도": congestion,
            "추천": False,
        })
        if forecast_time.date() == today and forecast_time.time() < time(22, 0):
            if congestion in congestion_order:
                candidates.append((congestion_order[congestion], forecast_time, congestion))

    if not candidates:
        return forecasts, None
    _, forecast_time, congestion = min(candidates, key=lambda candidate: (candidate[0], candidate[1]))
    for forecast in forecasts:
        if forecast["시각"] == forecast_time:
            forecast["추천"] = True
    return forecasts, {"추천 방문 시간": forecast_time.strftime("%H:%M"), "추천 시간 예측 혼잡도": congestion}


def feature_1(place_code, place_name):
    citydata = get_citydata(place_code)
    summary = summarize_citydata(place_name, citydata)
    forecasts, recommendation = summarize_forecasts(citydata)
    if recommendation:
        summary.update(recommendation)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": "아래 실시간 요약 데이터로 지금 나들이하기 좋은지 판단해 주세요.\n"
            + str(summary),
        },
    ]
    result = chat(messages, model=MODEL, temperature=TEMPERATURE, max_tokens=MAX_TOKENS)
    answer = result["choices"][0]["message"]["content"]
    return answer, summary, forecasts


def feature_2(candidates, condition):
    summaries = []
    failures = []
    for place in candidates:
        try:
            citydata = get_citydata(place["code"])
            summaries.append(summarize_citydata(place["name"], citydata))
        except (SeoulAPIError, requests.RequestException, KeyError, ValueError):
            failures.append(place["name"])

    if not summaries:
        return None, summaries, failures

    messages = [
        {"role": "system", "content": COMPARISON_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"나들이 조건: {condition}\n장소별 실시간 요약 데이터:\n{summaries}",
        },
    ]
    result = chat(messages, model=MODEL, temperature=TEMPERATURE, max_tokens=MAX_TOKENS)
    answer = result["choices"][0]["message"]["content"]
    return answer, summaries, failures



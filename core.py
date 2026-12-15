"""서울 나들이 앱의 데이터 처리와 Solar 호출 기능입니다."""
import csv
import os
import re
from datetime import datetime, time
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_upstage import ChatUpstage
from pydantic import BaseModel, Field


# 바꿀 자리: SYSTEM_PROMPT 와 생성 파라미터
SYSTEM_PROMPT = """
[역할]
당신은 서울시 실시간 도시데이터를 바탕으로 지금 나들이 가기 좋은지 판단해 주는 도우미입니다.

[배경]
사용자는 가고 싶은 서울의 장소 한 곳을 골랐고, 지금 가도 괜찮은지 빠르게 알고 싶어 합니다.
제공되는 데이터는 해당 장소의 혼잡도, 날씨, 미세먼지 수치와 등급, 혼잡도 예측을 요약한 것이며, 추천 방문 시간이 함께 제공될 수 있습니다.

[할 일]
- 제공된 요약 데이터만 근거로 판단합니다.
- 이유를 쓸 때 혼잡도와 날씨의 수치나 상태를 그대로 다시 나열하지 않습니다.
- 지금 혼잡도가 보통 이상이고 추천 방문 시간이 제공된 경우에만, 추천 방문 시간을 안내하고 운영 시간은 확인이 필요하다고 덧붙입니다.
- 요약 데이터에 없는 수치나 사실은 만들지 않으며, 정보가 없으면 확인할 수 없다고 말합니다.

[출력 형식]
- 제목 없이, 지금 가기 좋은지 판단하는 한 문장으로 시작합니다.
- 이어서 데이터에 근거한 이유 2~3개를 씁니다.
- 한국어로 작성합니다."""

COMPARISON_SYSTEM_PROMPT = """[역할]
당신은 서울시 실시간 도시데이터를 바탕으로 나들이 후보 장소를 비교해 추천하는 도우미입니다.

[배경]
사용자는 후보 장소 여러 곳과 원하는 조건을 입력하고, 지금 어디로 가면 좋을지 순위를 보고 결정하려고 합니다.
제공되는 데이터는 장소별 혼잡도와 날씨를 요약한 것입니다.

[할 일]
- 조건이 서울 나들이 장소 선택과 관계없으면 out_of_scope를 true로 설정하고 장소 설명은 비웁니다.
- 사용자 조건과 제공된 데이터만 근거로 장소를 비교합니다. 비 여부와 혼잡도도 제공된 데이터로만 판단합니다.
- 순위는 코드가 계산해 함께 제공합니다. 순위를 바꾸거나 새로 매기지 말고 그 순위를 근거로 설명합니다.
- 데이터에 없는 수치나 사실을 만들지 않습니다. 판단에 필요한 값이 없으면 알 수 없다고 밝힙니다.
- ✅/❌ 아이콘을 쓰지 않습니다.
- 한국어로 작성합니다.

응답 스키마의 필드 설명과 장소 순위를 따라 구조화된 결과를 작성합니다."""

CHAT_SYSTEM_PROMPT = """[역할]
당신은 서울 나들이를 준비하는 사람의 질문을 듣고, 알맞은 도구를 고르는 도우미입니다.

[배경]
도구는 서울 주요 장소의 실시간 혼잡도, 날씨, 미세먼지, 오늘의 혼잡 예측을 조회합니다.
당신은 도구 없이는 장소의 현재 상황을 알 수 없습니다. 이미 조회한 데이터가 있으면 아래에 함께 제공됩니다.

[할 일]
- 장소 한 곳의 상황이나 방문 시간을 물으면 CheckPlace를 씁니다.
- 장소 두 곳 이상을 견주면 ComparePlaces를 씁니다. 앞 대화에 나온 장소를 가리키면 그 장소도 넣습니다.
- 입장료, 운영 시간, 주차, 교통편, 맛집, 행사, 역사, 내일 이후의 날씨나 혼잡도를 물으면 장소를 말했더라도 MissingInfo를 씁니다. 지금의 날씨, 미세먼지, 혼잡도에는 쓰지 않습니다.
- 나들이와 전혀 관계없는 질문(주식, 코딩 등)이나 서울 밖 장소를 물을 때만 OutOfScope를 씁니다.
- 이미 조회한 장소에 대해 옷차림, 우산, 마스크, 아이 동반처럼 날씨나 혼잡도로 조언할 수 있는 질문을 하면 도구 없이 그 데이터만 근거로 답합니다.
- "서울 지금 비 와?"처럼 장소를 말하지 않고 날씨, 미세먼지, 혼잡도, 추천을 물으면 도구 없이 어느 장소인지 되묻습니다.

[출력 형식]
- 도구 없이 답할 때는 한국어 한두 문장으로 씁니다."""

OUT_OF_SCOPE_MESSAGE = "나들이와 관계없는 조건입니다."
CHAT_OUT_OF_SCOPE_MESSAGE = "나들이와 관계없는 질문이라 답하기 어려워요. 가고 싶은 서울 장소를 알려 주시면 지금 가기 좋은지 확인해 드릴게요."
CHAT_MISSING_INFO_MESSAGE = "정보는 아직 확인할 수 없어요. 지금은 장소별 혼잡도, 날씨, 미세먼지, 추천 방문 시간을 알려 드릴 수 있어요."
CHAT_ASK_PLACE_MESSAGE = "어느 장소가 궁금하신가요? 장소 이름을 알려 주시면 지금 상황을 확인해 드릴게요."
DEFAULT_CONDITION = "덜 붐비고 비가 오지 않는 곳"
CHAT_HISTORY_LIMIT = 8  # 질문을 분류할 때 함께 보내는 최근 메시지 수
MODEL = "solar-mini-4-5"
TEMPERATURE = 0.3  # 낮을수록 같은 입력에 비슷한 답이 나옵니다
MAX_TOKENS = 1200  # 답 길이의 상한(토큰 수). 작으면 답이 중간에 잘립니다

BASE_DIR = Path(__file__).resolve().parent
PLACES_CSV = BASE_DIR / "data" / "seoul_places.csv"
SEOUL_API_URL = "http://openapi.seoul.go.kr:8088/{key}/json/citydata/1/5/{place_code}"
KEY_HELP = ".env 파일에 UPSTAGE_API_KEY와 SEOUL_API_KEY를 설정합니다. 키 값은 화면이나 코드에 적지 않습니다."


class SeoulAPIError(Exception):
    """서울시 실시간 도시데이터를 가져오거나 해석하지 못했을 때 발생합니다."""


class PlaceComment(BaseModel):
    name: str = Field(description="제공된 장소별 요약 데이터에 있는 장소명을 그대로 씁니다.")
    comment: str = Field(description="혼잡도와 날씨가 사용자 조건에 맞는지 친근한 한두 문장으로 설명합니다.")


class CompareResult(BaseModel):
    out_of_scope: bool = Field(description="조건이 서울 나들이 장소 선택과 관계없으면 true로 설정합니다.")
    places: list[PlaceComment] = Field(description="장소별 설명 목록입니다. 계산된 순위 정보의 순서를 따르고 장소명을 그대로 씁니다.")
    conclusion: str = Field(description="결과를 반복하지 않고 지금 갈 곳을 한 문장으로 추천하며, 충족하지 못한 조건의 보완 방법을 덧붙입니다.")


class CheckPlace(BaseModel):
    """서울 장소 한 곳이 지금 나들이 가기 좋은지, 언제 가면 좋은지 실시간 데이터로 확인합니다."""

    place: str = Field(description="사용자가 말한 장소 이름을 그대로 씁니다. 예: 홍대")


class ComparePlaces(BaseModel):
    """서울 장소 두 곳 이상을 실시간 데이터로 비교합니다."""

    places: list[str] = Field(description="비교할 장소 이름 목록입니다. 사용자가 말한 이름을 그대로 씁니다.")
    condition: str = Field(default="", description="사용자가 말한 나들이 조건입니다. 없으면 비웁니다.")


class OutOfScope(BaseModel):
    """나들이와 전혀 관계없는 질문이거나 서울 밖 장소를 물을 때 씁니다."""


class MissingInfo(BaseModel):
    """입장료, 운영 시간, 주차, 교통편, 맛집, 행사, 역사, 내일 이후의 상황을 물을 때 씁니다. 옷차림, 마스크, 아이 동반 조언에는 쓰지 않습니다."""

    topic: str = Field(description="사용자가 물은 정보를 짧은 명사로 씁니다. 예: 입장료, 주차, 지하철, 행사")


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
        ("초미세먼지 등급", weather, "PM25_INDEX"),
        ("미세먼지", weather, "PM10"),
        ("미세먼지 등급", weather, "PM10_INDEX"),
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


def _rain_status(summary):
    """요약 데이터에서 비가 오는지 판별하고, 알 수 없으면 None을 돌려줍니다."""
    no_rain_terms = ("없음", "없어요", "없습니다", "없다", "무강수", "강수 없음", "0mm", "no precipitation")
    rain_terms = ("비", "소나기", "빗방울", "rain", "shower")

    precipitation_type = str(summary.get("강수 형태", "")).strip().lower()
    if precipitation_type:
        if any(term in precipitation_type for term in no_rain_terms) or precipitation_type in {"0", "0.0"}:
            return False
        if any(term in precipitation_type for term in rain_terms):
            return True
        if "눈" in precipitation_type:
            return False

    precipitation_message = str(summary.get("강수 안내", "")).strip().lower()
    if precipitation_message:
        if any(term in precipitation_message for term in no_rain_terms):
            return False
        if any(term in precipitation_message for term in rain_terms):
            return True
        if "눈" in precipitation_message:
            return False

    amount = str(summary.get("강수량", "")).strip().lower().replace("mm", "").strip()
    try:
        return float(amount) > 0
    except ValueError:
        return None


def rank_places(summaries):
    """비가 오지 않는 곳과 혼잡도가 낮은 곳을 먼저 정렬해 순위를 매깁니다."""
    if len(summaries) <= 1:
        return None

    congestion_order = {"여유": 0, "보통": 1, "약간 붐빔": 2, "붐빔": 3}
    ranked = []
    for index, summary in enumerate(summaries):
        rain = _rain_status(summary)
        congestion = str(summary.get("혼잡도 단계", "")).strip()
        congestion_rank = congestion_order.get(congestion)
        is_complete = rain is not None and congestion_rank is not None
        sort_key = (
            0 if is_complete else 1,
            int(rain) if rain is not None else 0,
            congestion_rank if congestion_rank is not None else 0,
            index,
        )
        ranked.append((sort_key, summary, rain, congestion if congestion_rank is not None else None))

    ranked.sort(key=lambda item: item[0])
    rank_info = []
    previous_key = None
    previous_rank = None
    for position, (sort_key, summary, rain, congestion) in enumerate(ranked, start=1):
        comparison_key = sort_key[:3] if sort_key[0] == 0 else None
        if comparison_key is not None and comparison_key == previous_key:
            rank = previous_rank
        else:
            rank = position
        rank_info.append({
            "장소명": summary.get("장소명", ""),
            "순위": rank,
            "비 여부": rain,
            "혼잡도 단계": congestion,
        })
        previous_key = comparison_key
        previous_rank = rank
    return rank_info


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


def feature_1(place_code, place_name, question=""):
    citydata = get_citydata(place_code)
    summary = summarize_citydata(place_name, citydata)
    forecasts, recommendation = summarize_forecasts(citydata)
    if recommendation:
        summary.update(recommendation)
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(
            content="아래 실시간 요약 데이터로 지금 나들이하기 좋은지 판단해 주세요.\n"
            + str(summary)
            + (f"\n사용자 질문: {question}" if question else "")
        ),
    ]
    model = ChatUpstage(
        model=MODEL,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    answer = model.invoke(messages).content
    return answer, summary, forecasts


def feature_2(candidates, condition):
    summaries = []
    for place in candidates:
        try:
            citydata = get_citydata(place["code"])
            summaries.append(summarize_citydata(place["name"], citydata))
        except (SeoulAPIError, requests.RequestException, KeyError, ValueError):
            continue

    if not summaries:
        return None, None, summaries

    rank_info = rank_places(summaries)
    messages = [
        SystemMessage(content=COMPARISON_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"나들이 조건: {condition}\n"
                f"장소별 실시간 요약 데이터:\n{summaries}\n"
                f"계산된 순위 정보(이 순서를 유지):\n{rank_info if rank_info is not None else '성공한 장소가 1곳이므로 순위 없음'}"
            )
        ),
    ]
    model = ChatUpstage(
        model=MODEL,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    result = model.with_structured_output(CompareResult).invoke(messages)
    return result, rank_info, summaries


def _normalize_place(name):
    return re.sub(r"[^0-9a-z가-힣]", "", name.lower())


def find_places(query, places):
    """사용자가 말한 이름과 맞는 장소 목록을 돌려줍니다. 여러 곳이면 화면에서 고르게 합니다."""
    target = _normalize_place(query)
    if not target:
        return []

    exact = [place for place in places if _normalize_place(place["name"]) == target]
    if exact:
        return exact
    # "창덕궁·종묘", "DDP(동대문디자인플라자)"처럼 이름이 여럿인 장소는 각각의 이름으로도 찾습니다.
    by_part = [
        place for place in places
        if target in {_normalize_place(part) for part in re.split(r"[·()]", place["name"])}
    ]
    if by_part:
        return by_part

    # "성수동"처럼 끝 글자 때문에 못 찾으면 "성수"로 한 번 더 찾습니다.
    for keyword in (target, re.sub(r"[동역]$", "", target)):
        if len(keyword) >= 2:
            partial = [place for place in places if keyword in _normalize_place(place["name"])]
            if partial:
                return partial
    # "경복궁 근처"처럼 장소 이름 앞뒤에 다른 말이 붙은 경우입니다.
    contained = [place for place in places if _normalize_place(place["name"]) in target]
    return sorted(contained, key=lambda place: -len(place["name"]))[:1]


def route_question(history, known_summaries=()):
    """대화를 보고 할 일을 고릅니다. 장소 상황은 답하지 않고 어떤 기능을 쓸지만 정합니다.

    history는 {"role": "user" 또는 "assistant", "text": 글} 목록입니다.
    action은 check, compare, missing_info, out_of_scope, reply 중 하나입니다.
    """
    system = CHAT_SYSTEM_PROMPT
    if known_summaries:
        system += f"\n\n[이미 조회한 데이터]\n{list(known_summaries)}"
    messages = [SystemMessage(content=system)]
    for message in history[-CHAT_HISTORY_LIMIT:]:
        message_class = HumanMessage if message["role"] == "user" else AIMessage
        messages.append(message_class(content=message["text"]))

    model = ChatUpstage(
        model=MODEL,
        temperature=0,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    response = model.bind_tools([CheckPlace, ComparePlaces, MissingInfo, OutOfScope]).invoke(messages)

    names = []
    condition = ""
    for call in response.tool_calls:
        if call["name"] == "CheckPlace":
            names.append(CheckPlace(**call["args"]).place)
        elif call["name"] == "ComparePlaces":
            compare = ComparePlaces(**call["args"])
            names.extend(compare.places)
            condition = condition or compare.condition.strip()
    names = list(dict.fromkeys(name.strip() for name in names if name.strip()))

    if names:
        action = "check" if len(names) == 1 else "compare"
        return {"action": action, "places": names, "condition": condition or DEFAULT_CONDITION}
    for call in response.tool_calls:
        if call["name"] == "MissingInfo":
            return {"action": "missing_info", "topic": MissingInfo(**call["args"]).topic.strip()}
    if any(call["name"] == "OutOfScope" for call in response.tool_calls):
        return {"action": "out_of_scope"}
    return {"action": "reply", "text": str(response.content).strip() or CHAT_ASK_PLACE_MESSAGE}

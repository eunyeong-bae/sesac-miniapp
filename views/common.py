"""페이지에서 함께 쓰는 화면 표시와 오류 안내 함수입니다."""
import os
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import streamlit as st

from chat_graph import FEATURE_ERRORS
from core import ACCESS_TOPICS, KEY_HELP, SeoulAPIError, entry_note, has_access_info
from rag import GuideSearchError

def weather_theme(summary):
    """강수 형태와 예보 하늘 상태로 배너 테마를 정합니다."""
    precipitation = str(summary.get("강수 형태", "")).strip().lower()
    sky_status = str(summary.get("날씨 예보 하늘 상태", "")).strip().lower()

    if "눈" in precipitation:
        return "눈", "❄️", "#EFF5FB", "#243B53"
    if any(word in precipitation for word in ("비", "소나기", "빗방울", "rain")):
        return "비", "🌧", "#EAF4FF", "#173B63"
    if any(word in sky_status for word in ("흐림", "구름", "cloud")):
        return "흐림", "☁️", "#F1F3F5", "#343A40"
    return "맑음", "☀️", "#FFF6D9", "#594300"



def error_text(error):
    # 요청 라이브러리와 LangChain 제공자 예외에서 상태 코드를 찾아 안내합니다.
    response = getattr(error, "response", None)
    code = getattr(error, "status_code", None) or getattr(response, "status_code", None)
    if code is not None:
        if code == 401:
            return "Solar 키가 맞지 않습니다(401). .env 의 UPSTAGE_API_KEY 를 확인합니다."
        if code == 403:
            return "Solar 를 호출할 수 없습니다(403). Upstage Console 에서 크레딧을 확인합니다."
        if code == 429:
            return "요청이 많아 잠시 막혔습니다(429). 잠시 뒤 다시 누릅니다."
        return f"Solar 가 답하지 못했습니다(상태 코드 {code}). 잠시 뒤 다시 누릅니다."
    return "Solar 에 연결하지 못했습니다. 인터넷 연결을 확인하고 다시 누릅니다."


def explain_error(error):
    """기능에서 난 오류를 사용자 안내 문구로 바꿉니다."""
    if isinstance(error, (SeoulAPIError, GuideSearchError)):
        return str(error)
    if isinstance(error, (KeyError, IndexError, ValueError)):  # 답이 예상과 다른 모양일 때
        return "Solar 가 예상과 다른 응답을 돌려줬습니다. 잠시 뒤 다시 누릅니다."
    return error_text(error)


def call_feature(feature, *inputs, spinner="실시간 데이터와 나들이 판단을 확인하고 있습니다"):
    """키를 확인하고 기능 함수를 호출해 (결과, 오류 안내)를 돌려줍니다. 성공하면 오류 안내가 None입니다."""
    if not os.getenv("SEOUL_API_KEY"):
        return None, "서울시 API 키가 없어 실시간 데이터를 조회하지 않았습니다. " + KEY_HELP
    if not os.getenv("UPSTAGE_API_KEY"):
        return None, "Solar API 키가 없어 판단을 요청하지 않았습니다. " + KEY_HELP
    try:
        with st.spinner(spinner):
            return feature(*inputs), None
    except FEATURE_ERRORS as error:
        return None, explain_error(error)


def run_feature(feature, *inputs):
    """기능 함수를 호출하고, 실패하면 한글 안내를 보이고 None을 돌려줍니다."""
    result, error = call_feature(feature, *inputs)
    if error:
        st.error(error)
        return None
    return result


def display_value(value, suffix=""):
    if value in (None, "", "-", "정보없음"):
        return "정보 없음"
    return f"{value}{suffix}"


def plain_tilde(text):
    """물결표를 글자 그대로 보여 줍니다. "1~2월과 11~12월"처럼 두 번 나오면 Markdown이 취소선으로 바꿉니다."""
    return re.sub(r"(?<!\\)~", r"\~", text)


def render_event_list(events, total):
    """찾은 행사를 제목, 장소, 기간, 요금으로 보여 줍니다."""
    for event in events:
        title = event["title"].replace("[", "\\[").replace("]", "\\]")
        title = f"[{title}]({event['url']})" if event["url"] else title
        period = f"{event['start']:%-m월 %-d일}~{event['end']:%-m월 %-d일}" if event["start"] != event["end"] else f"{event['start']:%-m월 %-d일}"
        fee = "무료" if event["is_free"] else event["fee"] or "유료"
        st.markdown(plain_tilde(f"**{title}**  \n{event['place']}  \n{period}, {fee}"))
    if total > len(events):
        st.caption(f"이 밖에 {total - len(events)}개가 더 있어요. 출처: 서울시 문화행사 정보")
    elif events:
        st.caption("출처: 서울시 문화행사 정보")


def visit_weather_text(summary):
    """추천 방문 시간의 비·눈 예보를 짧은 문구로 바꿉니다. 예보가 없으면 빈 글을 돌려줍니다."""
    precipitation = summary.get("추천 시간 비·눈 예보")
    if not precipitation:
        return ""
    return "비·눈 예보 없음" if precipitation == "없음" else f"{precipitation} 예보 있음"


def render_metric_cards(summary, forecasts, key=""):
    """혼잡도·기온·추천 방문 시간·미세먼지 카드를 그립니다. 한 화면에 여러 번 그리면 key를 다르게 줍니다."""
    one_hour_forecast = "정보 없음"
    if forecasts:
        now = datetime.now(ZoneInfo("Asia/Seoul")).replace(tzinfo=None)
        target_time = now + timedelta(hours=1)
        future_forecasts = [item for item in forecasts if item["시각"] >= now]
        if future_forecasts:
            closest_forecast = min(
                future_forecasts,
                key=lambda item: abs(item["시각"] - target_time),
            )
            if abs(closest_forecast["시각"] - target_time) <= timedelta(minutes=60):
                one_hour_forecast = display_value(closest_forecast.get("예측 혼잡도"))

    metric_cols = st.container(key=f"row-metrics{key}").columns(4)
    with metric_cols[0].container(border=True, key=f"glass-metric-congestion{key}", height="stretch"):
        st.metric(
            "👥 혼잡도",
            display_value(summary.get("혼잡도 단계")),
            delta=f"1시간 뒤: {one_hour_forecast}",
            delta_color="off",
            delta_arrow="off",
            border=False,
        )
    with metric_cols[1].container(border=True, key=f"glass-metric-temperature{key}", height="stretch"):
        st.metric(
            "🌡️ 기온",
            display_value(summary.get("기온"), " ℃"),
            delta=f"체감 온도 {summary['체감 온도']} ℃" if "체감 온도" in summary else None,
            delta_color="off",
            delta_arrow="off",
            border=False,
        )
    visit_state = summary.get("관람 상태", "관람 가능")
    visit_time = display_value(summary.get("추천 방문 시간")) if visit_state == "관람 가능" else visit_state
    if visit_state == "관람 가능" and "관람 안내" in summary and "추천 방문 시간" not in summary:
        visit_time = "추천 시간 없음"
    if notice := summary.get("구역 안내"):
        if "추천 방문 시간" not in summary:
            visit_time = "추천 시간 없음"
        st.caption(notice)
    # 카드가 좁아 한 가지만 적습니다. 비나 눈 예보가 없으면 고궁은 입장 마감을 보여 줍니다.
    is_dry = summary.get("추천 시간 비·눈 예보", "없음") == "없음"
    visit_note = is_dry and summary.get("관람 짧은 안내") or visit_weather_text(summary)
    with metric_cols[2].container(border=True, key=f"glass-metric-visit-time{key}", height="stretch"):
        st.metric(
            "🕒 추천 방문 시간",
            visit_time,
            delta=visit_note if visit_note and visit_note != visit_time else None,
            delta_color="off",
            delta_arrow="off",
            border=False,
        )
    with metric_cols[3].container(border=True, key=f"glass-metric-air-quality{key}", height="stretch"):
        st.metric(
            "🌫️ 미세먼지",
            display_value(summary.get("미세먼지 등급")),
            delta=f"{summary['미세먼지']} ㎍/㎥" if "미세먼지" in summary else None,
            delta_color="off",
            delta_arrow="off",
            border=False,
        )


def _render_road(road):
    st.markdown(f"**{road['상태']}** · {road['평균 속도']}")
    st.caption(road["안내"])


def _render_subway(stations):
    for station in stations[:3]:
        st.markdown(f"**{station['역']}** · {station['호선']}")
        details = station["도착 예정"] + (
            [f"엘리베이터 {station['엘리베이터']}"] if "엘리베이터" in station else []
        )
        if details:
            st.caption("  \n".join(details))
    if len(stations) > 3:
        others = dict.fromkeys(f"{station['역']}({station['호선']})" for station in stations[3:])
        st.caption("그 밖에 " + ", ".join(others))


def _render_parking(parking):
    for lot in parking["목록"]:
        st.markdown(f"**{lot['이름']}**")
        size = f" · 전체 {lot['전체 면수']}면" if lot["전체 면수"] else ""
        st.caption(f"{lot['요금']}  \n{lot['주소']}{size}")
    rest = parking["주차장 수"] - len(parking["목록"])
    st.caption((f"그 밖에 {rest}곳 · " if rest else "") + "빈자리는 확인할 수 없어요.")


def _render_bikes(bikes):
    for spot in bikes["목록"]:
        st.markdown(f"**{spot['자전거']}대** · {spot['이름']}")
    st.caption(f"대여소 {bikes['대여소 수']}곳에 모두 {bikes['자전거 합계']}대")


def render_access_cards(access, key=""):
    """access에 들어 있는 항목(도로, 지하철, 주차, 따릉이)만 카드로 그립니다."""
    cards = {
        "도로": ("🚗 도로 상황", "road", _render_road),
        "지하철": ("🚇 지하철", "subway", _render_subway),
        "주차": ("🅿️ 주차장", "parking", _render_parking),
        "따릉이": ("🚲 따릉이", "bike", _render_bikes),
    }
    topics = [topic for topic in ACCESS_TOPICS if topic in access]
    # 카드 안 글이 길어 넓은 화면에서도 한 줄에 두 개까지만 놓습니다.
    for start in range(0, len(topics), 2):
        row = topics[start:start + 2]
        columns = st.container(key=f"row-access{key}-{start}").columns(len(row))
        for column, topic in zip(columns, row):
            title, card_id, render = cards[topic]
            with column.container(border=True, key=f"glass-access-{card_id}{key}", height="stretch"):
                st.markdown(f"#### {title}")
                if has_access_info(access, topic):
                    render(access[topic])
                else:
                    st.caption("이 장소에는 제공되는 정보가 없어요.")


def render_tool_results(tools, key=""):
    """모델이 답을 쓰면서 부른 도구의 이름과 결과를 보여 줍니다."""
    for index, item in enumerate(tools):
        with st.container(border=True, key=f"glass-tool{key}-{index}"):
            st.markdown(f"**🧮 {item['제목']} · {item['조건']}**")
            for row in item["결과"]:
                st.markdown(f"{row['이름']}: **{row['값']}**  \n{row['풀이']}")
            st.caption(f"사용한 도구: `{item['도구']}` · {item['참고']}")


def render_guide_evidence(evidence, key=""):
    """답에 쓴 안내 문서의 문단 번호와 글, 출처를 카드로 보여 줍니다."""
    for item in evidence:
        with st.container(border=True, key=f"glass-guide{key}-{item['문서']}-{item['문단']}"):
            st.markdown(f"**📄 근거 · {item['문서']} 문단 {item['문단']}**")
            st.write(plain_tilde(item["글"]))
            st.caption(f"출처: [{item['출처']}]({item['주소']}) · {item['확인한 날']} 확인")


def render_rank_cards(comparison, rank_info, summaries, key=""):
    """코드가 계산한 순위대로 장소별 카드를 그립니다. 한 화면에 여러 번 그리면 key를 다르게 줍니다."""
    comments = {place.name: place.comment for place in comparison.places}
    # 묶인 장소에서 일부만 닫았을 때의 안내입니다(예: 광화문·덕수궁에서 덕수궁만 쉬는 날).
    notices = {summary["장소명"]: summary.get("일부 안내") for summary in summaries}
    display_order = rank_info or [
        {"장소명": summary["장소명"], "순위": None, "지금 입장 불가": summary.get("지금 입장 불가")}
        for summary in summaries
    ]
    # 모두 들어갈 수 없으면 순위가 뜻이 없어 장소 이름만 보여 줍니다.
    has_rank = bool(rank_info) and not all(place.get("지금 입장 불가") for place in rank_info)
    if has_rank:
        st.caption(f"순위 기준: {rank_info[0]['순위 기준']}")
    for index, ranked_place in enumerate(display_order, start=1):
        place_name = ranked_place["장소명"]
        title = (
            place_name
            if not has_rank
            else f"{ranked_place['순위']}위 · {place_name}"
        )
        with st.container(key=f"glass-compare-place-{key}{index}"):
            st.markdown(f"### {title}")
            # 들어갈 수 없는 고궁을 먼저 알리고, 교통 조건이면 순위에 쓴 값을 보여 줍니다. 지하철역은 대부분 있으므로 없는 곳만 표시합니다.
            facts = []
            if blocked := entry_note(ranked_place):
                facts.append(f"🚫 {blocked}")
            if "도로 상황" in ranked_place:
                facts.append(f"도로 상황 {ranked_place['도로 상황'] or '정보 없음'}")
            if "지하철역" in ranked_place and not ranked_place["지하철역"]:
                facts.append("지하철역 정보 없음")
            if facts:
                st.markdown(f"**{' · '.join(facts)}**")
            if notice := notices.get(place_name):
                st.caption(f"ℹ️ {notice}")
            st.write(plain_tilde(comments.get(place_name) or "설명을 불러오지 못했어요"))

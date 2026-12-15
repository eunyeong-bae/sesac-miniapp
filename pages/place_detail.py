"""한 장소의 실시간 혼잡도와 날씨를 보여 줍니다."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import streamlit as st

from core import feature_1, load_places
from pages.common import run_feature, weather_theme
from styles import (
    apply_weather_background,
    render_source_badge,
    render_weather_layer,
    weather_banner_html,
)

st.title("한 곳 자세히 보기", anchor=False)
st.write("장소의 실시간 혼잡도와 날씨를 확인하고 지금 가기 좋은지 살펴봅니다.")

try:
    places = load_places()
except (OSError, ValueError):
    st.error("장소 목록을 읽지 못했습니다. data/seoul_places.csv를 확인해 주세요.")
    render_source_badge()
    st.stop()

selected_place = st.selectbox(
    "장소 검색",
    places,
    index=None,
    placeholder="장소를 검색하세요",
    format_func=lambda place: place["name"],
    key="selected_place",
)

with st.form("feature_1_form", border=False):
    feature_1_submitted = st.form_submit_button("실시간 나들이 정보 확인", type="primary")

if feature_1_submitted:
    if selected_place is None:
        st.session_state["feature_1_notice"] = "장소를 선택한 뒤 조회해 주세요."
    else:
        st.session_state.pop("feature_1_notice", None)
        result = run_feature(feature_1, selected_place["code"], selected_place["name"])
        if result is not None:
            st.session_state["feature_1_result"] = {
                "place_name": selected_place["name"],
                "answer": result[0],
                "summary": result[1],
                "forecasts": result[2],
            }

if notice := st.session_state.get("feature_1_notice"):
    st.info(notice)

if saved_result := st.session_state.get("feature_1_result"):
    summary = saved_result["summary"]

    def display_value(value, suffix=""):
        if value in (None, "", "-", "정보없음"):
            return "정보 없음"
        return f"{value}{suffix}"

    # row- 컨테이너는 styles.py에서 본문 너비에 맞춰 열 배치를 바꿉니다.
    title_col, timestamp_col = st.container(key="row-title").columns([2.4, 1])
    with title_col:
        st.subheader(saved_result["place_name"])
    with timestamp_col.container(border=True):
        st.caption("📡 데이터 기준 시각")
        st.write(
            f"혼잡도 {display_value(summary.get('인구 정보 기준 시각'))}  \n"
            f"날씨 {display_value(summary.get('날씨 정보 기준 시각'))}"
        )

    weather_label, weather_icon, *_ = weather_theme(summary)

    apply_weather_background(weather_label)
    render_weather_layer(weather_label)
    st.markdown(
        weather_banner_html(weather_label, weather_icon, weather_label),
        unsafe_allow_html=True,
    )
    forecasts = saved_result.get("forecasts", [])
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

    metric_cols = st.container(key="row-metrics").columns(4)
    with metric_cols[0].container(border=True, key="glass-metric-congestion", height="stretch"):
        st.metric(
            "👥 혼잡도",
            display_value(summary.get("혼잡도 단계")),
            delta=f"1시간 뒤: {one_hour_forecast}",
            delta_color="off",
            delta_arrow="off",
            border=False,
        )
    with metric_cols[1].container(border=True, key="glass-metric-temperature", height="stretch"):
        st.metric(
            "🌡️ 기온",
            display_value(summary.get("기온"), " ℃"),
            delta=f"체감 온도 {summary['체감 온도']} ℃" if "체감 온도" in summary else None,
            delta_color="off",
            delta_arrow="off",
            border=False,
        )
    with metric_cols[2].container(border=True, key="glass-metric-visit-time", height="stretch"):
        st.metric("🕒 추천 방문 시간", display_value(summary.get("추천 방문 시간")), border=False)
    with metric_cols[3].container(border=True, key="glass-metric-air-quality", height="stretch"):
        st.metric(
            "🌫️ 미세먼지",
            display_value(summary.get("미세먼지 등급")),
            delta=f"{summary['미세먼지']} ㎍/㎥" if "미세먼지" in summary else None,
            delta_color="off",
            delta_arrow="off",
            border=False,
        )

    chart_col, ai_col = st.container(key="row-detail").columns([2, 1])
    with chart_col.container(border=True, key="glass-chart-forecast"):
        st.markdown("### 📊 시간대별 혼잡 예측")
        if forecasts:
            recommendation = summary.get("추천 방문 시간")
            if recommendation:
                recommended_level = summary.get("추천 시간 예측 혼잡도", "정보 없음")
                st.success(f"추천 방문 시간: {recommendation} · 예측 혼잡도: {recommended_level}")
            chart_rows = []
            previous_date = forecasts[0]["시각"].date()
            for forecast in forecasts:
                forecast_time = forecast["시각"]
                label = f"{forecast_time.hour}시"
                date_changed = forecast_time.date() > previous_date
                previous_date = forecast_time.date()
                chart_rows.append({
                    "시각": label,
                    "예측 인구(최대)": forecast["예측 인구 최대"],
                    "추천": forecast["추천"],
                    "날짜 변경": date_changed,
                })
            st.vega_lite_chart(
                {
                    "data": {"values": chart_rows},
                    "layer": [
                        {
                            "mark": {"type": "bar"},
                            "encoding": {
                                "x": {
                                    "field": "시각",
                                    "type": "ordinal",
                                    "sort": None,
                                    "scale": {"paddingInner": 0.1, "paddingOuter": 0.05},
                                    "axis": {
                                        "title": "시각",
                                        "labelAngle": 0,
                                        "labelOverlap": False,
                                        # 좁은 화면에서는 "시"를 빼서 모든 시각을 표시합니다.
                                        "labelExpr": "width < 400 ? replace(datum.label, '시', '') : datum.label",
                                    },
                                },
                                "y": {
                                    "field": "예측 인구(최대)",
                                    "type": "quantitative",
                                    "scale": {"zero": True},
                                    "axis": {"title": "예측 인구(최대)"},
                                },
                                "color": {
                                    "condition": {"test": "datum.추천", "value": "#E45756"},
                                    "value": "#4C78A8",
                                },
                            },
                        },
                        {
                            "transform": [{"filter": "datum['날짜 변경']"}],
                            "mark": {"type": "text", "text": "다음 날", "dy": -10, "fontSize": 12},
                            "encoding": {
                                "x": {"field": "시각", "type": "ordinal", "sort": None},
                                "y": {"field": "예측 인구(최대)", "type": "quantitative"},
                                "color": {"value": "#333333"},
                            },
                        },
                    ],
                },
                width="stretch",
            )
        else:
            st.info("시간대별 혼잡 예측 정보가 없습니다.")
        st.caption("운영 시간은 장소마다 다르니 방문 전에 확인하세요.")

    with ai_col.container(border=True, key="glass-ai-judgment"):
        st.markdown("### 🤖 AI 판단")
        st.write(saved_result["answer"])
        with st.expander("근거 데이터 보기"):
            st.json(summary)

    future_cols = st.container(key="row-upcoming").columns(3)
    for column, title, icon, card_id in zip(
        future_cols,
        ("가는 방법", "현장 알림", "오늘의 행사"),
        ("🧭", "📣", "🎟️"),
        ("route", "alerts", "events"),
    ):
        with column.container(border=True, key=f"glass-upcoming-{card_id}"):
            st.markdown(f"### {icon} {title}")
            st.caption("다음 업데이트에서 제공 예정")
render_source_badge()

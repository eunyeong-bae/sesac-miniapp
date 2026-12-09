# 미니 앱: Streamlit 화면 하나에 Solar 호출을 이은 앱입니다.
# 실행: uv run streamlit run app.py
# "바꿀 자리" 주석 세 곳을 내 주제에 맞게 바꿉니다.
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import os
import requests
import streamlit as st
from dotenv import load_dotenv

from core import KEY_HELP, OUT_OF_SCOPE_MESSAGE, SeoulAPIError, feature_1, feature_2, load_places

# 바꿀 자리: SYSTEM_PROMPT 와 생성 파라미터
# 바꿀 자리: 기능 함수 두 자리. 기능 1 은 예시입니다. 기능 2 는 같은 모양으로 이 아래에 만듭니다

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


def weather_animation(theme):
    """비·눈 결과에만 고정 배경 애니메이션 HTML을 반환합니다."""
    if theme not in {"비", "눈"}:
        return ""

    particles = []
    for index in range(42):
        left = (index * 37) % 100
        delay = (index * 7) % 19
        if theme == "비":
            duration = 9 + (index * 3) % 7
            particle_style = (
                f"left:{left}%;animation-delay:-{delay}s;animation-duration:{duration}s"
            )
            particle_class = "weather-particle weather-rain"
        else:
            duration = 18 + (index * 5) % 13
            size = 7 + index % 2
            particle_style = (
                f"left:{left}%;width:{size}px;height:{size}px;"
                f"animation-delay:-{delay}s;animation-duration:{duration}s"
            )
            particle_class = "weather-particle weather-snow"
        particles.append(f'<span class="{particle_class}" style="{particle_style}"></span>')

    return (
        '<style>'
        '@keyframes weather-rain-fall{0%{transform:translateY(-12vh);opacity:0}'
        '12%{opacity:.55}100%{transform:translateY(112vh) translateX(-2vw);opacity:0}}'
        '@keyframes weather-snow-fall{0%{transform:translateY(-8vh) translateX(0);opacity:0}'
        '12%{opacity:.48}50%{transform:translateY(52vh) translateX(2vw)}'
        '100%{transform:translateY(112vh) translateX(-1vw) rotate(180deg);opacity:0}}'
        '.weather-particle-layer{position:fixed;inset:0;overflow:hidden;pointer-events:none;z-index:-1;}'
        '.weather-particle{position:absolute;top:-12vh;display:block;pointer-events:none;}'
        '.weather-rain{width:2px;height:20px;background:rgba(70,135,180,.55);'
        'animation-name:weather-rain-fall;animation-timing-function:linear;animation-iteration-count:infinite;}'
        '.weather-snow{border-radius:50%;background:rgba(132,164,190,.4);'
        'box-shadow:0 0 2px rgba(102,139,169,.18);'
        'animation-name:weather-snow-fall;animation-timing-function:linear;animation-iteration-count:infinite;}'
        '@media(prefers-reduced-motion:reduce){.weather-particle{animation:none!important;display:none!important}}'
        '</style>'
        f'<div class="weather-particle-layer" aria-hidden="true">{"".join(particles)}</div>'
    )


def error_text(error):
    # 호출 실패를 상태 코드별 한글 안내로 바꿉니다
    if isinstance(error, requests.HTTPError):
        code = error.response.status_code
        if code == 401:
            return "Solar 키가 맞지 않습니다(401). .env 의 UPSTAGE_API_KEY 를 확인합니다."
        if code == 403:
            return "Solar 를 호출할 수 없습니다(403). Upstage Console 에서 크레딧을 확인합니다."
        if code == 429:
            return "요청이 많아 잠시 막혔습니다(429). 잠시 뒤 다시 누릅니다."
        return f"Solar 가 답하지 못했습니다(상태 코드 {code}). 잠시 뒤 다시 누릅니다."
    return "Solar 에 연결하지 못했습니다. 인터넷 연결을 확인하고 다시 누릅니다."


def run_feature(feature, *inputs):
    # 키를 확인하고 기능 함수를 호출합니다. 실패하면 한글 안내를 보이고 None 을 돌려줍니다
    if not os.getenv("SEOUL_API_KEY"):
        st.warning("서울시 API 키가 없어 실시간 데이터를 조회하지 않았습니다. " + KEY_HELP)
        return None
    if not os.getenv("UPSTAGE_API_KEY"):
        st.warning("Solar API 키가 없어 판단을 요청하지 않았습니다. " + KEY_HELP)
        return None
    try:
        with st.spinner("실시간 데이터와 나들이 판단을 확인하고 있습니다"):
            return feature(*inputs)
    except SeoulAPIError as error:
        st.error(str(error))
    except (KeyError, IndexError, ValueError):  # 답이 예상과 다른 모양일 때
        st.error("Solar 가 예상과 다른 응답을 돌려줬습니다. 잠시 뒤 다시 누릅니다.")
    except requests.RequestException as error:
        st.error(error_text(error))
    return None


load_dotenv(".env", override=True)  # 화면을 다시 그릴 때마다 .env 를 다시 읽습니다

# 바꿀 자리: 화면 글(탭 제목, 제목, 설명, 입력 칸 이름, 버튼 글자, 안내 문장)
st.set_page_config(page_title="서울 나들이 타이밍", layout="wide")
st.markdown(
    """
    <style>
    /* Streamlit 버전 업데이트 시 확인 */
    [data-testid="stApp"] {
        background-color: #EFF8FF;
        background-image:
            radial-gradient(ellipse at 76% 61%, rgba(52, 139, 224, 0.54) 0%, rgba(52, 139, 224, 0.36) 11%, rgba(52, 139, 224, 0.20) 19%, transparent 27%),
            radial-gradient(ellipse at 17% 24%, rgba(34, 177, 157, 0.42) 0%, rgba(34, 177, 157, 0.22) 15%, transparent 31%),
            radial-gradient(ellipse at 50% 100%, rgba(132, 94, 204, 0.40) 0%, rgba(132, 94, 204, 0.20) 17%, transparent 34%),
            linear-gradient(135deg, #F6FBFF 0%, #EAF6FF 52%, #F5F3FF 100%);
    }
    .st-key-glass-ai-judgment-card {
        background-color: rgba(255, 255, 255, 0.38);
        background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.22) 0%, rgba(255, 255, 255, 0) 72%);
        -webkit-backdrop-filter: blur(16px) saturate(145%);
        backdrop-filter: blur(16px) saturate(145%);
        border: 1px solid rgba(255, 255, 255, 0.7);
        border-radius: 18px;
        box-shadow: 0 18px 48px rgba(21, 94, 154, 0.08);
        color: #17324D;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

try:
    places = load_places()
except (OSError, ValueError):
    st.error("장소 목록을 읽지 못했습니다. data/seoul_places.csv를 확인해 주세요.")
    st.stop()

with st.sidebar:
    st.title("서울 나들이 타이밍")
    st.caption("혼잡도와 날씨로 지금 갈 곳을 찾아보세요.")
    selected_place = st.selectbox(
        "확인할 장소",
        places,
        index=None,
        placeholder="장소를 선택하세요",
        format_func=lambda place: place["name"],
        key="selected_place",
    )
    selected_view = st.radio("화면", ["한 곳 보기", "후보 비교"], key="selected_view")
    st.divider()
    st.caption("데이터 출처: 서울 열린데이터광장 실시간 도시데이터")

if selected_view == "한 곳 보기":
    st.title("서울 나들이 현황")
    st.write("장소의 실시간 혼잡도와 날씨를 확인하고 지금 가기 좋은지 살펴봅니다.")

    with st.form("feature_1_form"):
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

        title_col, timestamp_col = st.columns([2.4, 1])
        with title_col:
            st.title(saved_result["place_name"])
        with timestamp_col.container(border=True):
            st.caption("📡 데이터 기준 시각")
            st.write(
                f"혼잡도 {display_value(summary.get('인구 정보 기준 시각'))} · "
                f"날씨 {display_value(summary.get('날씨 정보 기준 시각'))}"
            )

        weather_label, weather_icon, weather_background, weather_foreground = weather_theme(summary)
        st.markdown(
            f'<div style="background:{weather_background}; color:{weather_foreground}; '
            f'padding:0.75rem 1rem; border-radius:0.6rem; font-weight:600; line-height:1.4; '
            f'margin-bottom:0.75rem">{weather_icon} {weather_label}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(weather_animation(weather_label), unsafe_allow_html=True)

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

        metric_cols = st.columns(4)
        with metric_cols[0].container(border=True):
            st.metric(
                "👥 혼잡도",
                display_value(summary.get("혼잡도 단계")),
                delta=f"1시간 뒤 예측 혼잡도: {one_hour_forecast}",
                delta_color="off",
                border=False,
            )
        with metric_cols[1].container(border=True):
            st.metric(
                "🌡️ 기온",
                display_value(summary.get("기온"), " ℃"),
                delta=f"체감 온도 {display_value(summary.get('체감 온도'), ' ℃')}",
                delta_color="off",
                border=False,
            )
        with metric_cols[2].container(border=True):
            st.metric("🕒 추천 방문 시간", display_value(summary.get("추천 방문 시간")), border=False)
        with metric_cols[3].container(border=True):
            st.metric("🌫️ 미세먼지", display_value(summary.get("미세먼지")), border=False)

        chart_col, ai_col = st.columns([2, 1])
        with chart_col.container(border=True):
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
                                "mark": {"type": "bar", "size": 40},
                                "encoding": {
                                    "x": {
                                        "field": "시각",
                                        "type": "ordinal",
                                        "sort": None,
                                        "scale": {"paddingInner": 0.1, "paddingOuter": 0.05},
                                        "axis": {"title": "시각", "labelAngle": 0},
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
                    use_container_width=True,
                )
            else:
                st.info("시간대별 혼잡 예측 정보가 없습니다.")
            st.caption("운영 시간은 장소마다 다르니 방문 전에 확인하세요.")

        with ai_col.container(border=True, key="glass-ai-judgment-card"):
            st.markdown("### 🤖 AI 판단")
            st.write(saved_result["answer"])
            with st.expander("근거 데이터 보기"):
                st.json(summary)

        future_cols = st.columns(3)
        for column, title, icon in zip(
            future_cols,
            ("가는 방법", "현장 알림", "오늘의 행사"),
            ("🧭", "📣", "🎟️"),
        ):
            with column.container(border=True):
                st.markdown(f"### {icon} {title}")
                st.caption("다음 업데이트에서 제공 예정")
else:
    st.title("후보 장소 비교")
    st.write("후보 2~3곳과 원하는 조건을 입력하면 실시간 데이터를 바탕으로 비교합니다.")
    with st.form("feature_2_form"):
        comparison_candidates = st.multiselect(
            "비교할 후보 장소 (2~3곳)",
            places,
            format_func=lambda place: place["name"],
            key="comparison_candidates",
        )
        comparison_condition = st.text_input(
            "원하는 나들이 조건",
            placeholder="예: 혼잡도가 낮고 비가 오지 않는 곳",
        )
        feature_2_submitted = st.form_submit_button("후보 장소 비교", type="primary")

    if feature_2_submitted:
        if not comparison_candidates or not comparison_condition.strip():
            st.session_state["feature_2_notice"] = "후보 장소와 나들이 조건을 모두 입력해 주세요."
        elif not 2 <= len(comparison_candidates) <= 3:
            st.session_state["feature_2_notice"] = "비교할 후보 장소를 2~3곳 골라 주세요."
        else:
            st.session_state.pop("feature_2_notice", None)
            result = run_feature(feature_2, comparison_candidates, comparison_condition.strip())
            if result is not None:
                st.session_state["feature_2_result"] = {
                    "candidate_count": len(comparison_candidates),
                    "answer": result[0],
                    "summaries": result[1],
                    "failures": result[2],
                }

    if notice := st.session_state.get("feature_2_notice"):
        st.info(notice)

    if saved_result := st.session_state.get("feature_2_result"):
        answer = saved_result["answer"]
        summaries = saved_result["summaries"]
        failures = saved_result["failures"]
        if failures:
            st.warning(
                f"데이터를 불러오지 못한 장소: {', '.join(failures)}. "
                f"{saved_result['candidate_count']}곳 중 {len(summaries)}곳의 데이터를 불러왔습니다."
            )
        if answer is None:
            st.info("데이터를 불러온 장소가 없어 추천을 만들 수 없습니다. 잠시 뒤 다시 시도해 주세요.")
        elif answer.strip() == OUT_OF_SCOPE_MESSAGE:
            st.info("나들이와 관계없는 조건입니다. 나들이 조건을 입력해 주세요.")
        else:
            if len(summaries) == 1:
                st.info("1곳만 확인할 수 있어 순위 없이 보여 줍니다.")
                st.markdown("**장소별 조건 확인**")
            else:
                st.markdown("**추천 순위와 장소별 이유**")
            st.write(answer)
            with st.expander("Solar에 전달한 장소별 요약 데이터"):
                st.json(summaries)

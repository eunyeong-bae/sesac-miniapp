# 미니 앱: Streamlit 화면 하나에 Solar 호출을 이은 앱입니다.
# 실행: uv run streamlit run app.py
# "바꿀 자리" 주석 세 곳을 내 주제에 맞게 바꿉니다.
import csv
import os
from pathlib import Path
from urllib.parse import quote

import requests
import streamlit as st
from dotenv import load_dotenv

from solar import chat

# 바꿀 자리: SYSTEM_PROMPT 와 생성 파라미터
SYSTEM_PROMPT = """너는 서울 나들이 판단 도우미다. 사용자에게 제공된 장소의 실시간 요약 데이터만 근거로 답한다.
혼잡도 단계와 날씨를 각각 설명하고, 지금 나들이하기 좋은지 판단한 뒤 데이터에 근거한 이유를 한국어로 알려 준다.
요약 데이터에 없는 수치나 사실을 만들지 않는다. 정보가 없으면 확인할 수 없다고 말한다."""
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
    ]
    summary = {"장소명": place_name}
    for label, source, key in fields:
        value = source.get(key)
        if value not in (None, "", "-", "정보없음"):
            summary[label] = value
    if len(summary) == 1:
        raise SeoulAPIError("서울시 응답에 혼잡도와 날씨 정보가 없습니다.")
    return summary


# 바꿀 자리: 기능 함수 두 자리. 기능 1 은 예시입니다. 기능 2 는 같은 모양으로 이 아래에 만듭니다
def feature_1(place_code, place_name):
    citydata = get_citydata(place_code)
    summary = summarize_citydata(place_name, citydata)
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
    return answer, summary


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
st.set_page_config(page_title="서울 실시간 나들이")
st.title("서울 실시간 나들이")
st.write("서울 주요 장소의 실시간 혼잡도와 날씨를 확인하고, 지금 가기 좋은지 살펴봅니다.")

try:
    places = load_places()
except (OSError, ValueError):
    st.error("장소 목록을 읽지 못했습니다. data/seoul_places.csv를 확인해 주세요.")
    st.stop()

selected_place = st.selectbox(
    "확인할 장소",
    places,
    index=None,
    placeholder="장소를 선택하세요",
    format_func=lambda place: place["name"],
)

if st.button("실시간 나들이 정보 확인", type="primary"):
    if selected_place is None:
        st.info("장소를 선택한 뒤 조회해 주세요.")
    else:
        result = run_feature(feature_1, selected_place["code"], selected_place["name"])
        if result:
            answer, summary = result
            st.subheader(f"{selected_place['name']} 나들이 판단")
            st.markdown("**실시간 현황**")
            congestion_col, temperature_col = st.columns(2)
            congestion_col.metric("혼잡도", summary.get("혼잡도 단계", "정보 없음"))
            temperature_col.metric("기온", summary.get("기온", "정보 없음"))
            weather_details = [
                f"{label}: {summary[label]}"
                for label in ("혼잡도 설명", "체감 온도", "강수량", "강수 형태", "강수 안내", "초미세먼지", "미세먼지")
                if label in summary
            ]
            if weather_details:
                st.write(" · ".join(weather_details))
            st.markdown("**지금 가기 좋은지와 이유**")
            st.write(answer)
            with st.expander("Solar에 전달한 실시간 요약 데이터"):
                st.json(summary)

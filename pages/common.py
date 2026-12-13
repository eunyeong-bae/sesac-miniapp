"""페이지에서 함께 쓰는 화면 표시와 오류 안내 함수입니다."""
import os

import requests
import streamlit as st
from langchain_core.exceptions import LangChainException
from openai import APIError

from core import KEY_HELP, SeoulAPIError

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
    except (requests.RequestException, APIError, LangChainException) as error:
        st.error(error_text(error))
    return None




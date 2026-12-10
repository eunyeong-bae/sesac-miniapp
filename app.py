# 미니 앱: Streamlit 멀티페이지 진입점입니다.
# 실행: uv run streamlit run app.py
# "바꿀 자리" 주석 세 곳을 내 주제에 맞게 바꿉니다.
import streamlit as st
from dotenv import load_dotenv

from pages.common import weather_theme
from styles import inject_styles

# 바꿀 자리: SYSTEM_PROMPT 와 생성 파라미터
# 바꿀 자리: 기능 함수 두 자리. 기능 1 은 예시입니다. 기능 2 는 같은 모양으로 이 아래에 만듭니다
# 바꿀 자리: 화면 글(탭 제목, 제목, 설명, 입력 칸 이름, 버튼 글자, 안내 문장)

load_dotenv(".env", override=True)
st.set_page_config(
    page_title="서울 나들이 타이밍",
    layout="wide",
    initial_sidebar_state="collapsed",
)

home_page = st.Page("pages/home.py", title="처음", icon="🏙️", default=True)
detail_page = st.Page("pages/place_detail.py", title="한 곳 자세히 보기", icon="📍")
compare_page = st.Page("pages/compare.py", title="후보 비교 추천", icon="🧭")
current_page = st.navigation(
    [home_page, detail_page, compare_page],
    position="hidden",
)
weather_effect = None
if current_page.title == detail_page.title:
    result = st.session_state.get("feature_1_result")
    if result:
        weather_effect, *_ = weather_theme(result.get("summary", {}))
        if weather_effect not in {"비", "눈"}:
            weather_effect = None

inject_styles(weather_effect)

current_page.run()

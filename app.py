# 미니 앱: Streamlit 멀티페이지 진입점입니다.
# 실행: uv run streamlit run app.py
# "바꿀 자리" 주석 세 곳을 내 주제에 맞게 바꿉니다.
import streamlit as st
from dotenv import load_dotenv

from styles import close_sidebar_on_mobile, inject_styles

# 바꿀 자리: SYSTEM_PROMPT 와 생성 파라미터
# 바꿀 자리: 기능 함수 두 자리. 기능 1 은 예시입니다. 기능 2 는 같은 모양으로 이 아래에 만듭니다
# 바꿀 자리: 화면 글(탭 제목, 제목, 설명, 입력 칸 이름, 버튼 글자, 안내 문장)

load_dotenv(".env", override=True)
st.set_page_config(
    page_title="서울 나들이 타이밍",
    layout="wide",
    initial_sidebar_state="auto",  # 모바일에서는 본문을 덮지 않게 접힌 채 시작합니다
)

detail_page = st.Page(
    "pages/place_detail.py",
    title="한 곳 자세히 보기",
    icon="📍",
    default=True,
)
compare_page = st.Page("pages/compare.py", title="후보 비교 추천", icon="🧭")
current_page = st.navigation(
    [detail_page, compare_page],
    position="hidden",
)

PAGE_STATE_KEYS = (
    "feature_1_notice",
    "feature_1_result",
    "selected_place",
    "feature_2_notice",
    "feature_2_result",
    "comparison_candidates",
    "comparison_condition",
)


def clear_page_state():
    """메뉴를 바꿀 때 두 페이지의 입력과 결과를 초기화합니다."""
    for key in PAGE_STATE_KEYS:
        st.session_state.pop(key, None)


with st.sidebar:
    st.markdown("### 서울 나들이 타이밍")
    st.caption("혼잡도와 날씨를 보고 지금 갈 곳을 찾아보세요.")
    if st.button(
        "📍 한 곳 자세히 보기",
        key="menu_detail",
        type="primary" if current_page.title == detail_page.title else "secondary",
        width="stretch",
    ):
        st.session_state["close_sidebar"] = True
        if current_page.title != detail_page.title:
            clear_page_state()
            st.switch_page("pages/place_detail.py")
    if st.button(
        "🏆 후보 비교 추천",
        key="menu_compare",
        type="primary" if current_page.title == compare_page.title else "secondary",
        width="stretch",
    ):
        st.session_state["close_sidebar"] = True
        if current_page.title != compare_page.title:
            clear_page_state()
            st.switch_page("pages/compare.py")
    st.button(
        "💬 대화로 물어보기",
        key="menu_chat",
        disabled=True,
        width="stretch",
    )
    st.caption("곧 제공")

inject_styles()

# 메뉴를 고른 직후 한 번만 실행합니다. 페이지를 옮긴 뒤에도 남도록 session_state로 전달합니다.
if st.session_state.pop("close_sidebar", False):
    close_sidebar_on_mobile()

current_page.run()

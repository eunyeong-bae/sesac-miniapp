"""서울 나들이 타이밍의 시작 화면입니다."""
import streamlit as st

st.markdown('<h1 class="page-title">서울 나들이 타이밍</h1>', unsafe_allow_html=True)
st.write("실시간 혼잡도와 날씨를 보고, 지금 가기 좋은 서울을 찾아보세요.")

cards = st.columns(3, gap="large")
with cards[0]:
    with st.container(border=True, key="glass-home-detail-card"):
        st.markdown("### 한 곳 자세히 보기")
        st.write("관심 있는 장소의 혼잡도와 날씨, 방문 판단을 확인합니다.")
        st.page_link("pages/place_detail.py", label="장소 확인하기", width="stretch")
with cards[1]:
    with st.container(border=True, key="glass-home-compare-card"):
        st.markdown("### 후보 비교 추천")
        st.write("후보 장소 2~3곳을 원하는 조건에 맞춰 비교합니다.")
        st.page_link("pages/compare.py", label="후보 비교하기", width="stretch")
with cards[2]:
    with st.container(border=True, key="glass-home-chat-card"):
        st.markdown("### 대화로 물어보기")
        st.write("대화로 나들이 장소를 찾는 기능을 준비하고 있습니다.")
        st.button("곧 제공", disabled=True, key="home-chat-disabled", width="stretch")

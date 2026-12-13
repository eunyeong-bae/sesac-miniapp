"""후보 장소를 조건에 맞춰 비교합니다."""
import streamlit as st

from core import OUT_OF_SCOPE_MESSAGE, feature_2, load_places
from pages.common import run_feature
from styles import render_source_badge

st.title("후보 비교 추천", anchor=False)
st.write("후보 2~3곳과 원하는 조건을 입력하면 실시간 데이터를 바탕으로 비교합니다.")

try:
    places = load_places()
except (OSError, ValueError):
    st.error("장소 목록을 읽지 못했습니다. data/seoul_places.csv를 확인해 주세요.")
    render_source_badge()
    st.stop()

with st.container(border=True, key="glass-compare-form"):
    with st.form("feature_2_form", border=False):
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

render_source_badge()

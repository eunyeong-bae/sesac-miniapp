"""질문을 받아 장소 판단이나 후보 비교 결과를 대화로 보여 주는 첫 화면입니다."""
import streamlit as st

from core import (
    CHAT_MISSING_INFO_MESSAGE,
    CHAT_OUT_OF_SCOPE_MESSAGE,
    feature_1,
    feature_2,
    feature_access,
    find_places,
    load_places,
    route_question,
)
from rag import feature_guide
from views.common import (
    call_feature,
    plain_tilde,
    render_access_cards,
    render_guide_evidence,
    render_metric_cards,
    render_rank_cards,
    weather_theme,
)
from styles import apply_weather_background, render_source_badge, render_weather_layer

EXAMPLE_QUESTIONS = (
    "지금 경복궁 가도 괜찮아?",
    "서울숲이랑 북촌 중 어디가 덜 붐벼?",
    "여의도한강공원은 몇 시에 가면 좋아?",
    "경복궁에 차 가져가도 돼?",
    "한강공원에 텐트 쳐도 돼?",
)
MAX_COMPARE = 3


def ask(question, task=None):
    """사용자 말을 대화에 더하고, 다음 실행에서 처리할 일을 남깁니다."""
    st.session_state["chat_messages"].append({"role": "user", "text": question})
    st.session_state["chat_task"] = task or {"question": question, "route": None, "chosen": {}}


def known_summaries():
    """이어지는 질문에 쓰도록 최근에 조회한 장소 데이터를 장소마다 하나씩 모읍니다."""
    latest = {}
    for message in reversed(st.session_state["chat_messages"]):
        for summary in message.get("summaries", []):
            latest.setdefault(summary["장소명"], summary)
    return list(latest.values())[:MAX_COMPARE]


def reply(text, **extra):
    return {"role": "assistant", "text": text, **extra}


def answer_check(place, question):
    result, error = call_feature(feature_1, place["code"], place["name"], question)
    if error:
        return reply(error, is_error=True)
    answer, summary, forecasts, *_ = result
    return reply(answer, kind="check", place_name=place["name"], summaries=[summary], forecasts=forecasts)


def answer_access(place, topics, question):
    result, error = call_feature(feature_access, place["code"], place["name"], topics, question)
    if error:
        return reply(error, is_error=True)
    answer, access = result
    return reply(answer, kind="access", place_name=place["name"], access=access)


def answer_guide(route, question):
    result, error = call_feature(
        feature_guide, route["query"], question, spinner="이용 안내 문서를 찾고 있습니다"
    )
    if error:
        return reply(error, is_error=True)
    answer, evidence = result
    if route["has_live_question"]:
        answer += "\n\n지금 혼잡도와 날씨는 \"지금 경복궁 가도 괜찮아?\"처럼 따로 물어봐 주세요."
    return reply(answer, kind="guide", evidence=evidence)


def answer_compare(selected, condition):
    result, error = call_feature(feature_2, selected, condition)
    if error:
        return reply(error, is_error=True)
    comparison, rank_info, summaries = result
    if comparison is None:
        return reply("장소 데이터를 불러오지 못했어요. 잠시 뒤 다시 물어봐 주세요.", is_error=True)
    if comparison.out_of_scope:
        return reply(CHAT_OUT_OF_SCOPE_MESSAGE)
    loaded = {summary["장소명"] for summary in summaries}
    return reply(
        comparison.conclusion,
        kind="compare",
        comparison=comparison,
        rank_info=rank_info,
        summaries=summaries,
        failures=[place["name"] for place in selected if place["name"] not in loaded],
    )


def answer_task(task, places):
    """질문을 분류하고 장소를 확정한 뒤 기능 1이나 기능 2의 결과를 돌려줍니다."""
    if task["route"] is None:
        route, error = call_feature(
            route_question, st.session_state["chat_messages"], known_summaries()
        )
        if error:
            return reply(error, is_error=True)
        task["route"] = route

    route = task["route"]
    if route["action"] == "out_of_scope":
        return reply(CHAT_OUT_OF_SCOPE_MESSAGE)
    if route["action"] == "missing_info":
        return reply(f"{route['topic']} {CHAT_MISSING_INFO_MESSAGE}".strip())
    if route["action"] == "guide":
        return answer_guide(route, task["question"])
    if route["action"] == "reply":
        return reply(route["text"])

    selected = []
    for query in route["places"]:
        matches = [task["chosen"][query]] if query in task["chosen"] else find_places(query, places)
        if not matches:
            return reply(
                f"'{query}'은(는) 조회할 수 있는 서울 주요 장소 {len(places)}곳에 없어요. "
                "가까운 다른 장소 이름으로 물어봐 주세요."
            )
        if len(matches) > 1:
            return reply(
                f"'{query}'에 해당하는 장소가 {len(matches)}곳이에요. 어디를 볼까요?",
                options=matches,
                query=query,
                task=task,
            )
        if matches[0] not in selected:
            selected.append(matches[0])

    if route["action"] == "access":
        # 주차와 따릉이는 순위 기준이 없어 한 곳씩 안내하고, 도로와 지하철은 비교로 넘깁니다.
        compares_traffic = not route["topics"] or {"도로", "지하철"} & set(route["topics"])
        if 1 < len(selected) <= MAX_COMPARE and compares_traffic:
            return answer_compare(selected, task["question"])
        if len(selected) > 1:
            return reply("가는 방법은 한 번에 한 곳씩 확인할 수 있어요. 어느 장소부터 볼까요?")
        return answer_access(selected[0], route["topics"], task["question"])
    if len(selected) == 1:
        return answer_check(selected[0], task["question"])
    if len(selected) > MAX_COMPARE:
        return reply(f"한 번에 {MAX_COMPARE}곳까지 비교할 수 있어요. {MAX_COMPARE}곳만 골라서 다시 물어봐 주세요.")
    return answer_compare(selected, route["condition"])


def render_chat_weather():
    """가장 최근 조회가 장소 한 곳이고 그곳에 비나 눈이 오면 배경과 애니메이션을 보여 줍니다."""
    for message in reversed(st.session_state["chat_messages"]):
        if not message.get("summaries"):
            continue
        # 여러 곳을 비교한 답은 장소마다 날씨가 다를 수 있어 보여 주지 않습니다.
        if message.get("kind") == "check":
            theme = weather_theme(message["summaries"][0])[0]
            if theme in ("비", "눈"):
                apply_weather_background(theme)
                render_weather_layer(theme)
        return


def render_message(index, message, is_last):
    with st.chat_message(message["role"]):
        if message.get("is_error"):
            st.warning(message["text"])
            return
        if message.get("place_name"):
            st.markdown(f"**📍 {message['place_name']}**")
        st.markdown(plain_tilde(message["text"]))

        if message.get("kind") == "check":
            render_metric_cards(message["summaries"][0], message["forecasts"], key=f"-chat-{index}")
            with st.expander("근거 데이터 보기"):
                st.json(message["summaries"][0])
        elif message.get("kind") == "access":
            render_access_cards(message["access"], key=f"-chat-{index}")
            with st.expander("근거 데이터 보기"):
                st.json(message["access"])
        elif message.get("kind") == "guide":
            render_guide_evidence(message["evidence"], key=f"-chat-{index}")
        elif message.get("kind") == "compare":
            if message["failures"]:
                st.warning(f"데이터를 불러오지 못한 장소: {', '.join(message['failures'])}")
            render_rank_cards(
                message["comparison"], message["rank_info"], message["summaries"], key=f"chat-{index}-"
            )
            with st.expander("근거 데이터 보기"):
                st.json(message["summaries"])
        elif message.get("options") and is_last:
            names = [place["name"] for place in message["options"]]
            picked = st.pills("장소 고르기", names, key=f"chat_pick_{index}", label_visibility="collapsed")
            if picked:
                task = message["task"]
                task["chosen"][message["query"]] = message["options"][names.index(picked)]
                ask(picked, task)
                st.rerun()


st.title("서울, 지금 어디로 갈까요?", anchor=False)
st.write("가고 싶은 장소를 편하게 물어보세요. 실시간 혼잡도, 날씨, 가는 방법과 고궁·한강공원 이용 안내를 확인해 답해 드려요.")

try:
    all_places = load_places()
except (OSError, ValueError):
    st.error("장소 목록을 읽지 못했습니다. data/seoul_places.csv를 확인해 주세요.")
    render_source_badge()
    st.stop()

st.session_state.setdefault("chat_messages", [])

# 입력창은 항상 화면 아래에 고정되므로, 대화보다 먼저 값을 받아 같은 실행에서 바로 보여 줍니다.
if question := st.chat_input("예: 지금 경복궁 가도 괜찮아?", key="chat_input", max_chars=200):
    if question.strip():
        ask(question.strip())

messages = st.session_state["chat_messages"]
if not messages:
    with st.container(key="chat-examples"):
        st.caption("이렇게 물어보세요")
        for number, example in enumerate(EXAMPLE_QUESTIONS):
            if st.button(example, key=f"chat_example_{number}"):
                ask(example)
                st.rerun()

has_task = "chat_task" in st.session_state
for message_index, chat_message in enumerate(messages):
    is_last_message = message_index == len(messages) - 1 and not has_task
    render_message(message_index, chat_message, is_last_message)
render_chat_weather()

if has_task:
    with st.chat_message("assistant"):
        answer_message = answer_task(st.session_state["chat_task"], all_places)
    messages.append(answer_message)
    del st.session_state["chat_task"]
    st.rerun()

if messages and st.button("새 대화 시작", key="chat_reset"):
    st.session_state["chat_messages"] = []
    st.rerun()

render_source_badge()

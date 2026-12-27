"""질문을 받아 장소 판단이나 후보 비교 결과를 대화로 보여 주는 첫 화면입니다."""
import streamlit as st

from chat_graph import MAX_COMPARE, chat_graph, reply
from core import load_places
from views.common import (
    call_feature,
    explain_error,
    plain_tilde,
    render_access_cards,
    render_event_list,
    render_guide_evidence,
    render_metric_cards,
    render_rank_cards,
    render_tool_results,
    weather_theme,
)
from styles import apply_weather_background, render_source_badge, render_weather_layer

EXAMPLE_QUESTIONS = (
    "지금 경복궁 가도 괜찮아?",
    "서울숲이랑 북촌 중 어디가 덜 붐벼?",
    "여의도한강공원은 몇 시에 가면 좋아?",
    "경복궁에 차 가져가도 돼?",
    "한강공원에 텐트 쳐도 돼?",
    "DDP에서 하는 전시 알려줘",
)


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


def answer_task(task, places):
    """그래프를 실행해 화면에 보여 줄 답 목록을 돌려줍니다. 이용 안내와 실시간 상황을 함께 물으면 둘입니다."""
    messages = st.session_state["chat_messages"]
    result, error = call_feature(
        chat_graph.invoke,
        {**task, "history": messages, "known": known_summaries(), "places": places},
        spinner="실시간 데이터와 이용 안내를 확인하고 있습니다",
    )
    if error:
        return [reply(error, is_error=True)]
    replies = []
    for item in result["replies"]:
        failure = item.pop("error", None)
        replies.append({**item, "text": explain_error(failure), "is_error": True} if failure else item)
    return replies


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

        if wiki := message.get("wiki"):
            st.caption(f"사용한 도구: {wiki['tool']}")
            for document in wiki["documents"]:
                st.caption(f"참고 문서 · {document['filename']}")
                for source in document["sources"]:
                    links = " · ".join(f"[{link['label']}]({link['url']})" for link in source["links"])
                    st.caption(f"{links} · 확인한 날 {source['checked']}")
        render_tool_results(message.get("tools", []), key=f"-chat-{index}")
        if message.get("kind") == "check":
            summary = message["summaries"][0]
            render_metric_cards(summary, message["forecasts"], key=f"-chat-{index}")
            # 고궁은 관람 시간 안에서 고르고 한강공원은 늘 열려 있어, 그 밖의 장소에만 알립니다.
            if "추천 방문 시간" in summary and "구역 안내" not in summary and "관람 상태" not in summary and "한강공원" not in summary["장소명"]:
                st.caption("추천 방문 시간에는 운영 시간이 반영되지 않았어요.")
            with st.expander("근거 데이터 보기"):
                st.json(message["summaries"][0])
        elif message.get("kind") == "access":
            render_access_cards(message["access"], key=f"-chat-{index}")
            with st.expander("근거 데이터 보기"):
                st.json(message["access"])
        elif message.get("kind") == "guide":
            render_guide_evidence(message["evidence"], key=f"-chat-{index}")
        elif message.get("kind") == "events":
            render_event_list(message["events"], message["total"])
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
st.write("가고 싶은 장소를 편하게 물어보세요. 혼잡도와 날씨, 가는 방법, 장소별 이용 안내와 규칙을 확인해 답해 드려요.")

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
        answers = answer_task(st.session_state["chat_task"], all_places)
    messages.extend(answers)
    del st.session_state["chat_task"]
    st.rerun()

if messages and st.button("새 대화 시작", key="chat_reset"):
    st.session_state["chat_messages"] = []
    st.rerun()

render_source_badge()

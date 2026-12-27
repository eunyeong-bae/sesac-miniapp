"""챗봇이 질문 하나에 답하는 순서를 LangGraph로 연결합니다. 화면은 views/chat.py가 그립니다.

이용 안내와 실시간 상황을 함께 물으면 문서 검색과 서울시 데이터 조회를 동시에 실행합니다.

    route → resolve ─┬→ guide ──┬→ finish
                     ├→ live ───┤
                     └→ events ─┘

guide 안에서는 문서에서 답을 찾지 못하면 검색 문장을 바꿔 한 번만 다시 찾습니다.

    calculate → search → answer → rewrite → search → answer
"""
import re
from typing import TypedDict

import requests
from langchain_core.exceptions import LangChainException
from langgraph.graph import END, START, StateGraph
from openai import APIError

import core
import events
import rag
import wiki_tool

MAX_COMPARE = 3
MAX_REWRITE = 1  # 다시 찾는 횟수. 늘리면 문서에 없는 질문의 답이 그만큼 늦어집니다
# 둘을 함께 물으면 "그 정보는 없습니다"라고 다른 쪽 몫까지 말해서 덧붙입니다.
GUIDE_ONLY_NOTE = " (혼잡도, 날씨, 교통, 주차는 다른 곳에서 따로 답하니 답에서 말하지 않습니다.)"
GUIDE_EVENT_NOTE = " (전시와 행사는 다른 곳에서 따로 답하니 답에서 말하지 않습니다.)"
# 한쪽이 실패해도 다른 쪽 답은 보여 주도록, 여기 있는 오류는 답 대신 담아 둡니다.
FEATURE_ERRORS = (
    core.SeoulAPIError, rag.GuideSearchError, KeyError, IndexError, ValueError,
    requests.RequestException, APIError, LangChainException,
)


# ---- 이용 안내: 검색 → 답변 → (못 찾으면) 검색 문장 바꾸기 ----

class GuideState(TypedDict, total=False):
    query: str  # 앞 대화의 장소까지 채운 검색 문장
    user_text: str  # 사용자가 쓴 말
    note: str  # 실시간 질문과 섞였을 때 Solar에 덧붙일 말
    now: object  # 평가에서 시각을 고정할 때만 넣습니다
    question: str  # 답할 때 보는 질문. 검색 문장에서 "지금"이나 나이가 빠질 수 있어 둘을 합칩니다
    documents: list
    has_new: bool
    rewrites: int
    answer: str | None
    evidence: list
    tools: list  # 모델이 부른 도구의 이름과 결과


def calculate_fee(state):
    """도구나 코드로 계산할 수 있는 질문이면 문서를 찾지 않고 답합니다."""
    query, user_text = state["query"], state.get("user_text", "")
    question = query if user_text in ("", query) else f"{query} (사용자가 쓴 말: {user_text})"
    answer, evidence, tools = rag.tool_answer(
        query if core.TIME_LEFT_PATTERN.search(query) else question, state.get("now"), state.get("note", "")
    )
    if not answer:
        answer, evidence = rag.calculated_answer(question)
    return {"question": question, "answer": answer, "evidence": evidence, "tools": tools, "documents": [], "rewrites": 0}


def search_documents(state):
    """다시 찾을 때는 앞에서 찾은 문단에 새 문단만 더합니다."""
    known = {rag.chunk_id(document) for document in state["documents"]}
    new = [document for document, _ in rag.search_guides(state["query"]) if rag.chunk_id(document) not in known]
    return {"documents": state["documents"] + new, "has_new": bool(new)}


def answer_question(state):
    answer, evidence = rag.answer_from_chunks(state["question"] + state.get("note", ""), state["documents"], state.get("now"))
    return {"answer": answer, "evidence": evidence}


def rewrite_search(state):
    return {"query": rag.rewrite_query(state["question"], state["query"]), "rewrites": state["rewrites"] + 1}


def build_guide_graph():
    graph = StateGraph(GuideState)
    graph.add_node("calculate", calculate_fee)
    graph.add_node("search", search_documents)
    graph.add_node("answer", answer_question)
    graph.add_node("rewrite", rewrite_search)
    graph.add_edge(START, "calculate")
    graph.add_conditional_edges("calculate", lambda state: END if state["answer"] else "search", ["search", END])
    # 다시 찾아도 같은 문단뿐이면 답도 같으므로 Solar를 부르지 않고 끝냅니다.
    graph.add_conditional_edges("search", lambda state: "answer" if state["has_new"] else END, ["answer", END])
    graph.add_conditional_edges(
        "answer",
        lambda state: END if state["answer"] or state["rewrites"] >= MAX_REWRITE else "rewrite",
        ["rewrite", END],
    )
    graph.add_conditional_edges("rewrite", lambda state: "search" if state["query"] else END, ["search", END])
    return graph.compile()


guide_graph = build_guide_graph()


# ---- 챗봇: 질문 분류 → 장소 확정 → 이용 안내와 실시간 조회를 동시에 ----

class ChatState(TypedDict, total=False):
    question: str
    history: list
    known: list  # 이미 조회한 장소 요약
    places: list  # 조회할 수 있는 121곳
    chosen: dict  # 사용자가 버튼으로 고른 장소
    route: dict  # 장소를 고른 뒤 이어서 실행할 때는 이미 들어 있습니다
    guide_query: str
    wiki_query: str  # 실시간 조회와 함께 실행해도 위키 질문은 따로 보관합니다
    guide_fallback: str  # 문서에서도 찾지 못했을 때 대신 보여 줄 안내
    selected: list
    event_task: dict  # 찾을 행사의 조건
    guide_reply: dict
    event_reply: dict
    distance_reply: dict
    live_reply: dict
    citydata: dict
    replies: list  # 화면에 차례로 보여 줄 답


def reply(text, **extra):
    return {"role": "assistant", "text": text, **extra}


def error_reply(error):
    return reply("", error=error)


def route(state):
    if state.get("route"):
        return {}
    update = {}
    try:
        history, places = state["history"], state["places"]
        if not history:
            return {"route": core.route_question(history, state.get("known", []))}
        question = wiki_tool.inherit_topic(history, places)
        new_place = wiki_tool.place_only(state["question"], places) if question != state["question"] else None
        intent = wiki_tool.museum_request(question, history, places)
        if intent in ("open", "tomorrow"):
            visit = core.museum_visit(core.seoul_now(), tomorrow=intent == "tomorrow")
            return {"route": {"action": "reply", "text": visit["안내"]}}
        if intent == "recommend":
            return {"question": question, "route": {"action": "check", "places": [core.MUSEUM]}}
        if parts := wiki_tool.split_live_question(question):
            guide, live = parts
            if query := wiki_tool.wiki_question(history, places, guide):
                update["wiki_query"] = query
                question = live
        if "wiki_query" not in update and (query := wiki_tool.wiki_question(history, places, question)):
            return {"route": {"action": "wiki"}, "wiki_query": query}
        if question != state["question"]:
            update["question"] = question
            history = [*history[:-1], {"role": "user", "text": question}]
        if new_place:
            # 장소만 바뀌면 기존 장소와 모델 답을 비교 후보로 보낼 이유가 없습니다.
            if core.CROWD_PATTERN.search(question) or core.WEATHER_PATTERN.search(question):
                if core.FUTURE_DAY_PATTERN.search(question) and not core.TODAY_PATTERN.search(question):
                    return {**update, "route": {"action": "missing_info", "topic": "내일 이후의 날씨와 혼잡도"}}
                return {**update, "route": {"action": "check", "places": [new_place]}}
            task = core.route_question(history[-1:], [])
            live = task.get("live") if task["action"] == "guide" else task
            if live and live["action"] in ("check", "compare", "access"):
                live["places"] = [new_place]
                if live["action"] == "compare":
                    live["action"] = "check"
            return {**update, "route": task}
        return {**update, "route": core.route_question(history, state.get("known", []))}
    except FEATURE_ERRORS as error:
        return {**update, "live_reply": error_reply(error)}


def resolve(state):
    """장소 이름을 121곳 목록과 맞추고, 조회하지 않아도 되는 답은 여기서 정합니다."""
    if state.get("live_reply"):
        return {}
    task = state["route"]
    update = {"event_task": task["events"]} if task.get("events") else {}
    task = {key: value for key, value in task.items() if key != "events"}
    if task["action"] == "wiki":
        return {}
    if task["action"] == "events":
        return update
    if task["action"] == "guide":
        update["guide_query"] = task["query"]
        task = task["live"]
        if task is None:
            return update
    if task["action"] == "out_of_scope":
        return {**update, "live_reply": reply(core.CHAT_OUT_OF_SCOPE_MESSAGE)}
    if task["action"] == "missing_info":
        return {**update, "live_reply": reply(f"{task['topic']} {core.CHAT_MISSING_INFO_MESSAGE}".strip())}
    if task["action"] == "reply":
        return {**update, "live_reply": reply(task["text"])}

    places = state["places"]
    chosen = state.get("chosen", {})
    selected = []
    for name in task["places"]:
        matches = [chosen[name]] if name in chosen else core.find_places(name, places)
        if not matches:
            text = (
                f"'{name}'은(는) 조회할 수 있는 서울 주요 장소 {len(places)}곳에 없어요. "
                "가까운 다른 장소 이름으로 물어봐 주세요."
            )
            # 창경궁처럼 실시간 데이터는 없어도 이용 안내 문서에는 있는 곳은 문서에서 한 번 찾아봅니다.
            if not update and any(palace in name for palace in rag.PALACE_NAMES):
                return {"guide_query": state["question"], "guide_fallback": text}
            return {**update, "live_reply": reply(text)}
        if len(matches) > 1:
            # 고른 뒤에는 실시간 조회만 이어서 합니다. 이용 안내는 이번에 답합니다.
            next_task = {"question": state["question"], "route": task, "chosen": chosen}
            text = f"'{name}'에 해당하는 장소가 {len(matches)}곳이에요. 어디를 볼까요?"
            return {**update, "live_reply": reply(text, options=matches, query=name, task=next_task)}
        # "덕수궁"처럼 말한 이름을 함께 넘겨, 묶인 장소에서도 그 궁의 관람 시간으로 판단하게 합니다.
        found = {**matches[0], "asked": name}
        if found["name"] == core.MUSEUM_SITE:
            # 모델이 묶인 전체 이름을 돌려줘도 사용자가 공원만 물었다면 그대로 유지합니다.
            question = state["question"].replace(" ", "")
            if core.FAMILY_PARK in question and core.MUSEUM not in question:
                found["asked"] = core.FAMILY_PARK
        same = next((place for place in selected if place["code"] == found["code"]), None)
        if same and task["action"] == "distance" and core.distance_spot(same) != core.distance_spot(found):
            selected.append(found)  # "창덕궁에서 종묘 멀어?"처럼 묶인 장소 안에서도 따로 잴 수 있습니다
        elif same:
            same["asked"] += f" {name}"
        else:
            selected.append(found)

    if task["action"] == "distance" and len(selected) < 2:
        text = f"말씀하신 곳은 모두 '{selected[0]['name']}' 안에 있어 사이 거리를 잴 수 없어요."
        return {**update, "live_reply": reply(text)}
    if task["action"] == "access" and len(selected) > 1:
        # 주차와 따릉이는 순위 기준이 없어 한 곳씩 안내하고, 도로와 지하철은 비교로 넘깁니다.
        compares_traffic = not task["topics"] or {"도로", "지하철"} & set(task["topics"])
        if len(selected) > MAX_COMPARE or not compares_traffic:
            return {**update, "live_reply": reply("가는 방법은 한 번에 한 곳씩 확인할 수 있어요. 어느 장소부터 볼까요?")}
        task = {"action": "compare", "condition": state["question"]}
    if len(selected) > MAX_COMPARE:
        text = f"한 번에 {MAX_COMPARE}곳까지 비교할 수 있어요. {MAX_COMPARE}곳만 골라서 다시 물어봐 주세요."
        return {**update, "live_reply": reply(text)}
    return {**update, "selected": selected, "route": task}


def next_steps(state):
    """할 일이 둘이면 둘 다 돌려줍니다. LangGraph가 같은 단계에서 동시에 실행합니다."""
    steps = []
    if state.get("guide_query") or state.get("wiki_query"):
        steps.append("guide")
    if state.get("selected"):
        is_distance = state["route"]["action"] == "distance"
        if is_distance:
            steps.append("distance")
        if not is_distance or state["route"].get("condition"):
            steps.append("live")
    if state.get("event_task"):
        steps.append("events")
    return steps or ["finish"]


def own_question(state, about_event):
    """행사와 다른 것을 함께 물으면 맡은 문장만 남깁니다. 그대로 넘기면 "전시 정보는 없습니다"라고 다른 답의 몫까지 말합니다."""
    question = state["question"]
    parts = re.split(r"(?<=[?!.])\s+", question)
    if state.get("guide_query") and not about_event:  # 고궁의 남은 시간은 이용 안내 쪽에서 답합니다
        parts = [part for part in parts if not core.TIME_LEFT_PATTERN.search(part)] or parts
    if not state.get("event_task"):
        return " ".join(parts)
    return " ".join(part for part in parts if bool(core.EVENT_PATTERN.search(part)) == about_event) or question


def drop_parking_apology(answer):
    """주차는 다른 답이 알려 주므로 "주차 요금은 안내에 없습니다" 같은 문장을 뺍니다. 프롬프트로 막아도 자주 씁니다."""
    first, *rest = re.split(r"(?<=[.!?])\s+", answer)
    return " ".join([first, *(part for part in rest if not re.search(r"주차.*(?:없|아니|어려|따로 확인)", part))])


def answer_guide(state):
    try:
        if state.get("wiki_query"):
            text, wiki = wiki_tool.answer_wiki(state["wiki_query"])
            return {"guide_reply": reply(text, kind="wiki", wiki=wiki)}
        note = GUIDE_ONLY_NOTE if state.get("selected") or state.get("live_reply") else ""
        if state.get("event_task"):
            note += GUIDE_EVENT_NOTE
        question = state["question"]
        if state.get("selected") and state["route"]["action"] == "distance":
            # 거리를 묻는 문장의 궁까지 입장료에 더하지 않게 뺍니다.
            question = " ".join(part for part in re.split(r"(?<=[?!.])\s+", question) if not core.DISTANCE_PATTERN.search(part)) or question
        result = guide_graph.invoke({"query": state["guide_query"], "user_text": question, "note": note})
    except FEATURE_ERRORS as error:
        return {"guide_reply": error_reply(error)}
    if result["answer"]:
        if state.get("selected") and state["route"]["action"] == "access":
            result["answer"] = drop_parking_apology(result["answer"])
        return {"guide_reply": reply(result["answer"], kind="guide", evidence=rag.evidence_cards(result["evidence"]), tools=result.get("tools", []))}
    return {"guide_reply": reply(state.get("guide_fallback") or rag.NOT_FOUND_MESSAGE, kind="guide", evidence=[])}


def fetch_live(state):
    """한 곳 판단은 조회만 하고 설명은 finish에서 씁니다. 문을 닫았는지 이용 안내 답을 보고 써야 하기 때문입니다."""
    task, selected = state["route"], state["selected"]
    place = selected[0]
    try:
        if task["action"] == "access":
            question = own_question(state, about_event=False)
            if state.get("guide_query"):  # 입장료처럼 이용 안내에서 답할 말은 빼고 물은 항목만 넘깁니다
                question = f"{', '.join(task['topics']) or '가는 방법'} 정보를 알려 줘"
                if "주차" in task["topics"] and (hours := core.PARKING_TIME_PATTERN.search(state["question"])):
                    question = f"{hours.group()} 주차하면 요금이 얼마야?"
            answer, access, tools = core.feature_access(place["code"], place["name"], task["topics"], question)
            return {"live_reply": reply(answer, kind="access", place_name=place["name"], access=access, tools=tools)}
        if len(selected) == 1:
            return {"citydata": core.get_citydata(place["code"])}
        # 거리는 묶인 장소를 따로 재지만, 혼잡도는 한 번만 조회합니다.
        selected = list({item["code"]: item for item in selected}.values())
        comparison, rank_info, summaries = core.feature_2(selected, task["condition"])
    except FEATURE_ERRORS as error:
        return {"live_reply": error_reply(error)}
    if comparison is None:
        return {"live_reply": reply("장소 데이터를 불러오지 못했어요. 잠시 뒤 다시 물어봐 주세요.", is_error=True)}
    if comparison.out_of_scope:
        return {"live_reply": reply(core.CHAT_OUT_OF_SCOPE_MESSAGE)}
    loaded = {summary["장소명"] for summary in summaries}
    return {"live_reply": reply(
        comparison.conclusion,
        kind="compare",
        comparison=comparison,
        rank_info=rank_info,
        summaries=summaries,
        failures=[item["name"] for item in selected if item["name"] not in loaded],
    )}


def answer_distance(state):
    try:
        answer, tools = core.feature_distance(state["selected"], state["question"])
    except FEATURE_ERRORS as error:
        return {"distance_reply": error_reply(error)}
    return {"distance_reply": reply(answer, kind="distance", tools=tools)}


def answer_events(state):
    """행사를 찾는 일은 코드가 하고, Solar는 찾은 행사 가운데 어울리는 것을 골라 설명합니다."""
    task = state["event_task"]
    try:
        found, scope = events.find_events(events.load_events(), task, state["places"], events.seoul_today())
    except FEATURE_ERRORS as error:
        return {"event_reply": error_reply(error)}
    if not found:
        text = f"{scope} 소식은 찾지 못했어요. 장소나 날짜를 넓혀서 다시 물어봐 주세요."
        return {"event_reply": reply(text, kind="events", events=[], total=0, scope=scope)}
    try:
        shown, comment = events.pick_events(own_question(state, about_event=True), found)
    except FEATURE_ERRORS:
        shown, comment = found, ""  # 설명을 쓰지 못해도 찾은 행사는 보여 줍니다
    text = f"{scope} {len(found)}개를 찾았어요. {comment}".strip()
    return {"event_reply": reply(text, kind="events", events=shown[:events.SHOW_LIMIT], total=len(found), scope=scope)}


def finish(state):
    """이용 안내 답을 먼저, 거리와 실시간 답을 그다음에, 행사를 마지막에 놓습니다."""
    guide_reply, live_reply = state.get("guide_reply"), state.get("live_reply")
    if state.get("citydata"):
        place = state["selected"][0]
        guide_answer = guide_reply["text"] if guide_reply and guide_reply.get("evidence") else ""
        try:
            answer, summary, forecasts, *_ = core.feature_1(
                place["code"], place["name"], own_question(state, about_event=False), state["citydata"], guide_answer, place["asked"]
            )
            live_reply = reply(answer, kind="check", place_name=place["name"], summaries=[summary], forecasts=forecasts)
        except FEATURE_ERRORS as error:
            live_reply = error_reply(error)
    return {"replies": [item for item in (guide_reply, state.get("distance_reply"), live_reply, state.get("event_reply")) if item]}


def build_chat_graph():
    graph = StateGraph(ChatState)
    graph.add_node("route", route)
    graph.add_node("resolve", resolve)
    graph.add_node("guide", answer_guide)
    graph.add_node("live", fetch_live)
    graph.add_node("distance", answer_distance)
    graph.add_node("events", answer_events)
    graph.add_node("finish", finish)
    graph.add_edge(START, "route")
    graph.add_edge("route", "resolve")
    graph.add_conditional_edges("resolve", next_steps, ["guide", "distance", "live", "events", "finish"])
    # guide, distance, live, events는 같은 단계에서 끝나므로 finish는 모두 끝난 뒤 한 번만 실행됩니다.
    graph.add_edge("guide", "finish")
    graph.add_edge("distance", "finish")
    graph.add_edge("live", "finish")
    graph.add_edge("events", "finish")
    graph.add_edge("finish", END)
    return graph.compile()


chat_graph = build_chat_graph()

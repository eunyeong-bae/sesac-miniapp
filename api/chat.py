"""챗봇 그래프(chat_graph.py)의 답을 화면에 쓸 모양으로 바꿉니다. 출처와 이어서 물어볼 질문도 여기서 붙입니다."""
import logging
import re

import core
import events
import rag
import wiki_tool
from chat_graph import FEATURE_ERRORS, chat_graph
from places import LEVELS, build_access
from schemas import (
    AccessCard,
    ChatOptions,
    ChatReply,
    ChatResponse,
    CityEvent,
    PickTask,
    Place,
    PlaceCard,
    RankedPlace,
    Source,
    ToolRow,
    ToolUse,
)

logger = logging.getLogger(__name__)

LIVE_URL = "https://data.seoul.go.kr/dataList/OA-21285/A/1/datasetView.do"
EVENT_URL = "https://data.seoul.go.kr/dataList/OA-15486/A/1/datasetView.do"
PUBLISHER = "서울 열린데이터광장"
FOLLOW_UP_LIMIT = 3


def error_text(error):
    """오류를 사용자 안내로 바꿉니다. 자세한 내용은 서버 기록에 종류만 남깁니다."""
    logger.warning("챗봇 오류: %s", type(error).__name__)
    if isinstance(error, (core.SeoulAPIError, rag.GuideSearchError)):
        return str(error)
    if getattr(error, "status_code", None) == 429:
        return "지금 질문이 몰려 답하지 못했어요. 잠시 뒤 다시 물어봐 주세요."
    return "답을 만들지 못했어요. 잠시 뒤 다시 물어봐 주세요."


def short_name(name):
    """"DDP(동대문디자인플라자)" → "DDP" """
    return re.sub(r"\(.*?\)", "", name).strip()


def _place(place):
    return {key: place[key] for key in ("code", "name", "category")}


def _status(summary):
    level = summary.get("혼잡도 단계")
    best = summary.get("추천 방문 시간")
    return {
        "level": level if level in LEVELS else None,
        "temperature": summary.get("기온"),
        "rain_forecast": summary.get("오늘 비·눈 예보"),
        "fine_dust": summary.get("미세먼지 등급"),
        "best_hour": int(best[:2]) if best else None,
        "zone_notice": summary.get("관람 안내") if summary["장소명"] == core.MUSEUM_SITE else summary.get("구역 안내"),
        "visit_state": summary.get("지금 입장 불가") or summary.get("관람 상태"),
    }


# ---- 출처 ----

def live_source(summary):
    name = summary["장소명"]
    facts = [
        f"혼잡도 {summary['혼잡도 단계']}" if summary.get("혼잡도 단계") else "",
        f"기온 {summary['기온']}℃" if summary.get("기온") else "",
        f"강수 {summary['강수 형태']}" if summary.get("강수 형태") else "",
        f"미세먼지 {summary['미세먼지 등급']}" if summary.get("미세먼지 등급") else "",
    ]
    text = ", ".join(fact for fact in facts if fact) or "제공되는 정보가 없어요"
    if updated := summary.get("인구 정보 기준 시각"):
        text += f" ({updated} 기준)"
    return Source(
        kind="live", label="실시간 도시데이터", publisher=PUBLISHER, title=f"{short_name(name)} 혼잡도와 날씨", text=text, url=LIVE_URL
    )


def access_source(name, topics):
    return Source(
        kind="live", label="실시간 도시데이터", publisher=PUBLISHER, title=f"{short_name(name)} 가는 방법",
        text=f"{', '.join(topics)} 정보를 확인했어요.", url=LIVE_URL,
    )


def guide_sources(evidence):
    return [
        Source(
            kind="guide", label=item["문서"], publisher=item["출처"], title=item["문서"],
            text=f"{item['글']} ({item['확인한 날']} 확인)", url=item["주소"],
        )
        for item in evidence
    ]


def distance_source(tools):
    names = [tools[0]["조건"].removesuffix("에서 직선거리"), *(row["이름"] for row in tools[0]["결과"])]
    return Source(
        kind="live", label="장소 위치", publisher=PUBLISHER, title="장소 좌표",
        text=f"{', '.join(short_name(name) for name in names)}의 좌표로 직선거리를 계산했어요.", url=LIVE_URL,
    )


def event_source(reply):
    return Source(
        kind="event", label="서울시 문화행사", publisher=PUBLISHER, title="서울시 문화행사 정보",
        text=f"{reply['scope']} {reply['total']}개를 확인했어요.", url=EVENT_URL,
    )


# ---- 답 ----

def build_ranking(reply, by_name):
    """순위는 core.rank_places가 계산한 그대로 씁니다. 모두 들어갈 수 없으면 순위가 뜻이 없어 숫자를 비웁니다."""
    comments = {place.name: place.comment for place in reply["comparison"].places}
    rank_info = reply["rank_info"] or []
    has_rank = bool(rank_info) and not all(item.get("지금 입장 불가") for item in rank_info)
    ranks = {item["장소명"]: item for item in rank_info}
    order = [item["장소명"] for item in rank_info] or [summary["장소명"] for summary in reply["summaries"]]
    summaries = {summary["장소명"]: summary for summary in reply["summaries"]}
    ranking = []
    for name in order:
        rank, summary = ranks.get(name, {}), summaries[name]
        notes = [
            core.entry_note(summary),
            f"도로 상황 {rank['도로 상황'] or '정보 없음'}" if "도로 상황" in rank else "",
            "지하철역 정보 없음" if "지하철역" in rank and not rank["지하철역"] else "",
            summary.get("일부 안내") or "",
        ]
        ranking.append(RankedPlace(
            **_place(by_name[name]), **_status(summary),
            rank=rank["순위"] if has_rank else None,
            note=", ".join(note for note in notes if note) or None,
            comment=comments.get(name) or "",
        ))
    return ranking, rank_info[0]["순위 기준"] if has_rank else None


def build_tool(record):
    return ToolUse(
        title=record["제목"], condition=record["조건"], note=record["참고"],
        rows=[ToolRow(name=row["이름"], value=row["값"]) for row in record["결과"]],
    )


def build_reply(reply, by_name):
    if reply.get("error"):
        return ChatReply(text=error_text(reply["error"]), is_error=True)
    kind = reply.get("kind")
    answer = ChatReply(
        text=reply["text"], is_error=bool(reply.get("is_error")),
        wiki=reply.get("wiki"),
        tools=[build_tool(record) for record in reply.get("tools", [])],
    )
    if kind == "check":
        summary = reply["summaries"][0]
        answer.place = PlaceCard(**_place(by_name[reply["place_name"]]), **_status(summary))
        answer.sources = [live_source(summary)]
    elif kind == "access":
        topics = [topic for topic in core.ACCESS_TOPICS if topic in reply["access"]]
        answer.access = AccessCard(
            **_place(by_name[reply["place_name"]]), **build_access(reply["access"]), topics=topics
        )
        answer.sources = [access_source(reply["place_name"], topics)]
    elif kind == "guide":
        answer.sources = guide_sources(reply["evidence"])
    elif kind == "distance":
        answer.sources = [distance_source(reply["tools"])]
    elif kind == "compare":
        answer.ranking, answer.ranked_by = build_ranking(reply, by_name)
        answer.sources = [live_source(summary) for summary in reply["summaries"]]
        if reply["failures"]:
            answer.text += f" ({', '.join(reply['failures'])}의 데이터는 불러오지 못했어요.)"
    elif kind == "events":
        answer.events = [CityEvent(**_event(event)) for event in reply["events"]]
        answer.event_total = reply["total"]
        answer.sources = [event_source(reply)] if reply["events"] else []
    elif reply.get("options"):
        task = reply["task"]
        answer.options = ChatOptions(
            name=reply["query"],
            places=[Place(**_place(place)) for place in reply["options"]],
            task=PickTask(
                **{key: task["route"][key] for key in ("action", "places", "condition", "topics") if key in task["route"]},
                question=task["question"],
                chosen={name: place["code"] for name, place in task["chosen"].items()},
            ),
        )
    return answer


def _event(event):
    return {**event, "venue": event["place"], "night_hours": events.night_hours(event["time"])}


def build_follow_ups(replies, asked):
    """방금 답에 이어서 물어볼 만한 질문입니다. 이미 물은 질문은 빼고 보여 줍니다."""
    ideas = []
    for reply in replies:
        kind = reply.get("kind")
        if kind in ("check", "access"):
            name = short_name(reply["place_name"])
            is_palace = reply["place_name"] in core.PLACE_PALACES
            ideas += [
                f"{name} 근처에서 하는 전시 알려줘",
                f"{name} 지금 가도 괜찮아?" if kind == "access" else f"{name}에 차 가져가도 돼?",
                f"{name} 입장료 얼마야?" if is_palace else f"{name} 근처에서 하는 공연 알려줘",
            ]
        elif kind == "compare" and reply["summaries"]:
            names = [item["장소명"] for item in reply["rank_info"] or reply["summaries"]]
            ideas += [f"{short_name(names[0])}에 어떻게 가?", f"{short_name(names[0])} 근처에서 하는 전시 알려줘"]
        elif kind == "distance":
            name = short_name(reply["tools"][0]["결과"][0]["이름"])
            ideas += [f"{name} 지금 가도 괜찮아?", f"{name}에 어떻게 가?"]
        elif kind == "events":
            ideas += ["무료인 것만 보여 줘", "이번 주말에 하는 건?", "2주 안에 열리는 축제 알려줘"]
        elif kind == "guide":
            text = " ".join(asked[-1:])
            ideas += (
                ["한강공원에서 음식 배달시켜도 돼?", "여의도한강공원 지금 사람 많아?"] if "한강" in text
                else ["지금 경복궁 가도 괜찮아?", "경복궁이랑 덕수궁 중 어디가 덜 붐벼?"]
            )
    return [idea for idea in dict.fromkeys(ideas) if idea not in asked][:FOLLOW_UP_LIMIT]


def answer_chat(request, places, load_summary):
    """질문 하나에 답합니다. load_summary는 장소를 받아 앞에서 조회한 장소의 요약을 돌려줍니다."""
    by_name = {place["name"]: place for place in places.values()}
    history = [{"role": message.role, "text": message.text} for message in request.messages]
    known = [code for code in dict.fromkeys(request.known) if code in places]
    # 앞 장소의 요약을 새로 불러오는 것만으로도 서울시 API를 호출할 수 있습니다.
    question = history[-1]["text"]
    candidates = list(places.values())
    skip_known = not request.task and (
        wiki_tool.place_only(question, candidates) or wiki_tool.museum_request(question, history, candidates)
    )
    state = {
        "question": question,
        "history": history,
        "known": [] if skip_known else [summary for code in known if (summary := load_summary(places[code]))],
        "places": candidates,
        "route": None,
        "chosen": {},
    }
    if task := request.task:
        state["question"] = task.question
        state["route"] = task.model_dump(include={"action", "places", "condition", "topics"})
        state["chosen"] = {name: places[code] for name, code in task.chosen.items() if code in places}
    try:
        replies = chat_graph.invoke(state)["replies"]
    except FEATURE_ERRORS as error:
        replies = [{"text": "", "error": error}]

    seen = [by_name[summary["장소명"]]["code"] for reply in replies for summary in reply.get("summaries", [])]
    asked = [message["text"] for message in history if message["role"] == "user"]
    return ChatResponse(
        replies=[build_reply(reply, by_name) for reply in replies],
        known=list(dict.fromkeys([*seen, *known]))[:3],
        follow_ups=build_follow_ups(replies, asked),
    )


def list_events():
    return [CityEvent(**_event(event)) for event in events.load_events()]

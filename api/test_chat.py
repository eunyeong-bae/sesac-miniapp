"""대화와 행사 API의 응답 모양을 Solar와 서울시 API 없이 확인합니다."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

import chat
import main
from schemas import ChatResponse

client = TestClient(main.app)
CORE = main.core
SUMMARY = {"장소명": "경복궁", "혼잡도 단계": "보통", "기온": "3.1", "추천 방문 시간": "15:00", "인구 정보 기준 시각": "2026-12-25 14:00"}
EVENT = {
    "title": "전시", "kind": "전시", "category": "전시/미술", "place": "DDP", "gu": "중구", "start": date(2026, 12, 1),
    "end": date(2026, 12, 31), "time": "", "is_free": True, "fee": "", "target": "", "image": None, "url": None, "lat": None, "lng": None,
}


@pytest.fixture
def answer(monkeypatch):
    """그래프가 돌려줄 답을 정하고, 그래프가 받은 값을 돌려주는 함수를 만듭니다."""
    received = {}

    def run(*replies, **body):
        def invoke(state):
            received.update(state)
            return {"replies": list(replies)}

        monkeypatch.setattr(chat.chat_graph, "invoke", invoke)
        monkeypatch.setattr(main, "known_summary", lambda code, period: {"장소명": code})
        body = {"messages": [{"role": "user", "text": "지금 경복궁 가도 돼?"}], **body}
        response = client.post("/chat", json=body)
        assert response.status_code == 200, response.text
        return ChatResponse(**response.json()), received

    return run


def test_check_has_card_source_and_follow_ups(answer):
    body, _ = answer({"role": "assistant", "text": "좋아요.", "kind": "check", "place_name": "경복궁", "summaries": [SUMMARY], "forecasts": []})
    reply = body.replies[0]
    assert (reply.place.code, reply.place.level, reply.place.best_hour) == ("POI008", "보통", 15)
    assert reply.sources[0].kind == "live" and "14:00" in reply.sources[0].text
    assert body.known == ["POI008"]
    assert "경복궁 입장료 얼마야?" in body.follow_ups and "지금 경복궁 가도 돼?" not in body.follow_ups


def test_tool_result_is_shown_with_answer(answer):
    record = {
        "도구": "calculate_parking_fee", "제목": "주차 요금 계산", "조건": "2시간 주차", "참고": "참고",
        "결과": [{"이름": "공영주차장", "값": "8,640원", "풀이": "기본 5분 360원 + 5분마다 360원 × 23번"}],
    }
    body, _ = answer({"text": "8,640원이에요.", "kind": "access", "place_name": "경복궁", "access": {"장소명": "경복궁", "주차": {}}, "tools": [record]})
    tool = body.replies[0].tools[0]
    assert (tool.title, tool.condition, tool.rows[0].value) == ("주차 요금 계산", "2시간 주차", "8,640원")
    # 도구 이름과 계산 과정은 새 화면에 넘기지 않습니다.
    assert "calculate_parking_fee" not in body.model_dump_json() and "23번" not in body.model_dump_json()


def test_distance_reply(answer):
    record = {
        "도구": "measure_distance", "제목": "장소 사이 거리", "조건": "경복궁에서 직선거리", "참고": "참고",
        "결과": [{"이름": "덕수궁", "값": "약 1.2km", "풀이": "걸어갈 만한 거리"}],
    }
    body, _ = answer({"text": "걸어갈 만해요.", "kind": "distance", "tools": [record]})
    shown = body.replies[0]
    assert (shown.tools[0].rows[0].name, shown.tools[0].rows[0].value) == ("덕수궁", "약 1.2km")
    assert "경복궁, 덕수궁" in shown.sources[0].text and "덕수궁 지금 가도 괜찮아?" in body.follow_ups
    assert "measure_distance" not in body.model_dump_json()


def test_failed_reply_does_not_leak_details(answer):
    body, _ = answer({"text": "", "error": KeyError("비밀 주소")}, {"text": "", "error": CORE.SeoulAPIError("서울시 안내")})
    assert [reply.is_error for reply in body.replies] == [True, True]
    assert "비밀" not in body.replies[0].text and body.replies[1].text == "서울시 안내"


def test_options_round_trip(answer):
    place = next(place for place in main.PLACES.values() if place["name"] == "홍대 관광특구")
    task = {"question": "홍대 어때?", "route": {"action": "check", "places": ["홍대"], "condition": ""}, "chosen": {}}
    body, _ = answer({"text": "어디를 볼까요?", "options": [place], "query": "홍대", "task": task})
    options = body.replies[0].options
    assert options.places[0].code == place["code"]

    picked = {**options.task.model_dump(by_alias=True), "chosen": {"홍대": place["code"], "없는 곳": "NOPE"}}
    _, received = answer({"text": "답"}, task=picked, known=["POI008", "NOPE"])
    assert received["question"] == "홍대 어때?" and received["route"]["places"] == ["홍대"]
    assert received["chosen"] == {"홍대": place} and received["known"] == [{"장소명": "POI008"}]


def test_blocked_ranking_has_no_number(answer):
    summary = {**SUMMARY, "지금 입장 불가": "쉬는 날"}
    result = CORE.CompareResult(out_of_scope=False, places=[], conclusion="")
    rank = [{"장소명": "경복궁", "순위": 1, "지금 입장 불가": "쉬는 날", "순위 기준": "비 여부 → 혼잡도"}]
    body, _ = answer({"text": "없어요.", "kind": "compare", "comparison": result, "rank_info": rank, "summaries": [summary], "failures": []})
    ranked = body.replies[0].ranking[0]
    assert ranked.rank is None and "쉬는 날" in ranked.note and body.replies[0].ranked_by is None


def test_events_reply(answer):
    body, _ = answer({"text": "찾았어요.", "kind": "events", "events": [EVENT], "total": 9, "scope": "오늘 전시"})
    reply = body.replies[0]
    assert (reply.events[0].venue, reply.event_total, reply.sources[0].kind) == ("DDP", 9, "event")


@pytest.mark.parametrize("messages", [[], [{"role": "user", "text": " "}], [{"role": "assistant", "text": "답"}], [{"role": "user", "text": "가" * 201}]])
def test_bad_question_is_422(messages):
    assert client.post("/chat", json={"messages": messages}).status_code == 422


def test_places_now_survives_partial_failure(monkeypatch):
    def fetch(code):
        if code != "POI083":
            raise CORE.SeoulAPIError("실패")
        return {
            "LIVE_PPLTN_STTS": [{"AREA_CONGEST_LVL": "여유"}],
            "WEATHER_STTS": [{"PRECPT_TYPE": "없음"}],
            "EVENT_STTS": [{"EVENT_NM": "전시", "EVENT_PERIOD": "2020-01-01~2999-01-01"}],
        }

    def load():
        main.places_now.cache_clear()
        return {place["code"]: place for place in client.get("/places/now").json()}

    monkeypatch.setattr(CORE, "get_citydata", fetch)
    monkeypatch.setattr(CORE, "is_outing_time", lambda now=None: False)
    assert not load()["POI083"]["goodNow"]  # 한밤에는 여유로워도 지금 가라고 하지 않습니다
    monkeypatch.setattr(CORE, "is_outing_time", lambda now=None: True)
    places = load()
    assert places["POI083"]["goodNow"] and places["POI083"]["eventCount"] == 1
    assert places["POI008"]["level"] is None and not any(place["category"] == "역 주변" for place in places.values())

    main.places_now.cache_clear()
    monkeypatch.setattr(CORE, "get_citydata", lambda code: (_ for _ in ()).throw(CORE.SeoulAPIError("실패")))
    assert client.get("/places/now").status_code == 503
    main.places_now.cache_clear()


def test_wiki_reply_only_sends_references(answer):
    from wiki_tool import read_wiki, reference

    row = read_wiki.invoke({"titles": ["북촌한옥마을"]})["결과"][0]
    result, _ = answer({"kind": "wiki", "text": "레드존 방문 안내", "wiki": {
        "tool": "read_wiki", "documents": [reference(row)],
    }})
    reply = result.replies[0]
    assert reply.wiki.tool == "read_wiki" and not reply.tools and not reply.sources
    doc = reply.wiki.documents[0]
    assert doc.filename == "북촌한옥마을.md"
    assert doc.sources[0].links[0].url.startswith("https://culture.jongno.go.kr/")
    assert doc.sources[0].checked == "2026-12-24"
    assert "sources:" not in result.model_dump_json() and "/raw/" not in result.model_dump_json()
    old, _ = answer({"text": "이전 답변"})
    assert old.replies[0].wiki is None


def test_bukchon_cards_share_hours(monkeypatch):
    from datetime import datetime
    from places import build_detail, build_now

    place = main.PLACES["POI066"]
    data = {"LIVE_PPLTN_STTS": [{"AREA_CONGEST_LVL": "여유", "FCST_PPLTN": [
        {"FCST_TIME": f"2026-12-24 {h}:00", "FCST_CONGEST_LVL": "보통" if h == 16 else "여유",
         "FCST_PPLTN_MIN": "12", "FCST_PPLTN_MAX": "44"} for h in (16, 17, 19)
    ]}]}
    for hour, expected in [(15, 16), (17, None)]:
        now = datetime(2026, 12, 24, hour)
        monkeypatch.setattr(CORE, "_current_hour", lambda *args: now)
        home = build_now(place, data, now.date())
        detail = build_detail(place, data, now.date())
        summary = CORE.place_status(place["name"], data)[0]
        card = chat.build_reply({"kind": "check", "text": "혼잡도", "place_name": place["name"],
                                 "summaries": [summary]}, {place["name"]: place}).place
        assert home.best_hour == card.best_hour == expected
        assert (detail.recommendation.hour if detail.recommendation else None) == expected
        assert home.zone_notice == detail.zone_notice == card.zone_notice == CORE.ZONE_NOTICE
        assert not any(f.is_recommended and f.hour >= 17 for f in detail.forecast)
        if hour >= 17:
            assert not home.good_now


@pytest.mark.parametrize("day,hour,best", [(27, 16, 16), (27, 18, None), (23, 18, 20), (7, 10, None)])
def test_museum_cards_share_hours(monkeypatch, day, hour, best):
    from datetime import datetime
    from places import build_detail, build_now

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, day, hour, tzinfo=tz)

    monkeypatch.setattr(CORE, "datetime", Clock)
    now = Clock.now()
    place = main.PLACES["POI089"]
    data = {"LIVE_PPLTN_STTS": [{"AREA_CONGEST_LVL": "여유", "FCST_PPLTN": [
        {"FCST_TIME": f"{now:%Y-%m-%d} {h}:00", "FCST_CONGEST_LVL": "여유",
         "FCST_PPLTN_MIN": "12", "FCST_PPLTN_MAX": "44"} for h in (16, 17, 20)
    ]}], "WEATHER_STTS": [{"PRECPT_TYPE": "없음"}]}
    home = build_now(place, data, now.date())
    detail = build_detail(place, data, now.date())
    text, summary, *_ = CORE.feature_1(place["code"], place["name"], citydata=data)
    card = chat.build_reply({"kind": "check", "text": text, "place_name": place["name"],
                             "summaries": [summary]}, {place["name"]: place}).place
    assert home.best_hour == card.best_hour == best
    assert (detail.recommendation.hour if detail.recommendation else None) == best
    assert home.zone_notice == detail.visit.notice == card.zone_notice == summary["관람 안내"]
    assert home.zone_notice in text
    assert home.good_now == (best is not None)
    if best is None:
        assert "용산가족공원에는 적용되지 않습니다" in text
        assert not any(f.is_recommended for f in detail.forecast)


def test_park_only_comparison(monkeypatch):
    from unittest.mock import MagicMock

    monkeypatch.setattr(CORE, "get_citydata", lambda code: {"LIVE_PPLTN_STTS": [{"AREA_CONGEST_LVL": "여유"}]})
    monkeypatch.setattr(CORE, "classify_condition", lambda condition: "기본")
    model = MagicMock()
    suggestion = f"{CORE.MUSEUM_SITE}을 추천합니다."
    model.return_value.with_structured_output.return_value.invoke.return_value = CORE.CompareResult(
        out_of_scope=False, conclusion=suggestion,
        places=[CORE.PlaceComment(name=CORE.MUSEUM_SITE, comment=suggestion)],
    )
    monkeypatch.setattr(CORE, "ChatUpstage", model)
    result, _, summaries = CORE.feature_2([
        {"code": "POI089", "name": CORE.MUSEUM_SITE, "asked": CORE.FAMILY_PARK},
        {"code": "other", "name": "서울숲"},
    ], "지금 가기 좋은 곳")
    assert "지금 입장 불가" not in summaries[0]
    assert result.conclusion == result.places[0].comment == "용산가족공원을 추천합니다."
    assert result.places[0].name == CORE.MUSEUM_SITE


def test_place_change_skips_previous_lookup(monkeypatch):
    from unittest.mock import MagicMock
    from schemas import ChatRequest

    request = ChatRequest(messages=[
        {"role": "user", "text": "경복궁 날씨 어때?"},
        {"role": "assistant", "text": "경복궁은 맑아요."},
        {"role": "user", "text": "국립중앙박물관은?"},
    ], known=["POI008"])
    load = MagicMock()
    fetch = MagicMock(return_value={"WEATHER_STTS": [{"TEMP": "3"}]})
    model = MagicMock()
    model.return_value.invoke.return_value.content = "기온은 3도입니다."
    monkeypatch.setattr(CORE, "get_citydata", fetch)
    monkeypatch.setattr(CORE, "ChatUpstage", model)
    response = chat.answer_chat(request, main.PLACES, load)
    load.assert_not_called()
    fetch.assert_called_once_with("POI089")
    reply, = response.replies
    assert reply.place.code == "POI089" and not reply.ranking

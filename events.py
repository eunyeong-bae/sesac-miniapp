"""서울시 문화행사 정보를 불러와 조건에 맞는 행사를 찾습니다. 홈 화면(api/)과 챗봇(chat_graph.py)이 함께 씁니다.

거르고 정렬하는 일은 코드가 하고, Solar는 찾은 행사 가운데 질문에 어울리는 것을 골라 설명만 합니다.
"""
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from threading import Lock
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_upstage import ChatUpstage
from pydantic import BaseModel, Field

import core

EVENT_API_URL = "http://openapi.seoul.go.kr:8088/{key}/json/culturalEventInfo/{start}/{end}/"
PAGE_SIZE = 1000  # 서울시 API가 한 번에 주는 최대 개수
CACHE_SECONDS = 6 * 60 * 60  # 행사 정보는 하루에 한 번쯤 바뀝니다
NEAR_KM = 1.5  # "근처"로 보는 거리. 장소 좌표가 정류장으로 구한 어림값이라 넉넉히 잡습니다
FESTIVAL_DAYS = 14  # 축제는 열리는 날이 짧아, 때를 말하지 않으면 2주 안에 열리는 것까지 찾습니다
CANDIDATE_LIMIT = 12  # Solar에 넘길 행사 수
SHOW_LIMIT = 6  # 챗봇이 카드로 보여 줄 행사 수
MAX_PICKS = 3

# 사용자가 말한 종류입니다. 앞에 있는 말부터 봅니다. (말, 종류, 서울시 분류)
KIND_WORDS = (
    ("뮤지컬", "공연", "뮤지컬/오페라"), ("오페라", "공연", "뮤지컬/오페라"), ("콘서트", "공연", "콘서트"), ("연극", "공연", "연극"),
    ("클래식", "공연", "클래식"), ("국악", "공연", "국악"), ("발레", "공연", "무용"), ("무용", "공연", "무용"),
    ("축제", "축제", ""), ("페스티벌", "축제", ""), ("전시", "전시", ""), ("미술전", "전시", ""), ("특별전", "전시", ""),
    ("공연", "공연", ""), ("체험", "교육·체험", ""),
)
SHOW_CATEGORIES = ("무용", "콘서트", "클래식", "뮤지컬/오페라", "연극", "국악", "영화")
GU_NAMES = (
    "종로구", "중구", "용산구", "성동구", "광진구", "동대문구", "중랑구", "성북구", "강북구", "도봉구", "노원구", "은평구",
    "서대문구", "마포구", "양천구", "강서구", "구로구", "금천구", "영등포구", "동작구", "관악구", "서초구", "강남구", "송파구", "강동구",
)

PICK_SYSTEM_PROMPT = """[역할]
당신은 서울 나들이 행사를 골라 주는 도우미입니다.

[배경]
아래 행사 목록은 코드가 장소, 날짜, 종류, 요금 조건으로 이미 거른 결과입니다. 목록에 없는 내용은 알 수 없습니다.
행사 카드는 화면에 따로 나오므로 제목, 기간, 요금을 모두 옮겨 적을 필요가 없습니다.

[할 일]
- 사용자 질문에 어울리는 행사를 1개에서 3개까지 번호로 고릅니다.
- 고른 까닭을 목록에 있는 종류, 장소, 대상, 요금, 기간으로만 설명합니다. 행사의 내용이나 분위기를 지어내지 않습니다.
- 여는 시간과 쉬는 날은 목록에 없으니 말하지 않습니다.
- 아이와 함께 간다고 하면 대상 나이를 확인합니다.

[출력 형식]
- 행사는 번호가 아니라 이름으로 부릅니다.
- 설명은 한국어 한두 문장으로, 친근한 "~요" 말투로 씁니다."""


class EventPicks(BaseModel):
    """질문에 어울리는 행사를 고르고 까닭을 설명합니다."""

    numbers: list[int] = Field(description="고른 행사의 번호입니다. 어울리는 순서로 1개에서 3개까지 적습니다.")
    comment: str = Field(description="고른 까닭을 한국어 한두 문장으로 씁니다. 번호는 적지 않고 행사 이름을 씁니다.")


def seoul_today():
    return datetime.now(ZoneInfo("Asia/Seoul")).date()


# ---- 불러오기 ----

_cache = {"events": None, "loaded_at": 0.0}
_cache_lock = Lock()


def _fetch_page(start):
    url = EVENT_API_URL.format(
        key=quote(os.getenv("SEOUL_API_KEY", "").strip(), safe=""), start=start, end=start + PAGE_SIZE - 1
    )
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    return response.json()["culturalEventInfo"]


def fetch_events():
    """약 2만 건을 나눠서 동시에 받고, 끝나지 않은 행사만 남깁니다."""
    if not os.getenv("SEOUL_API_KEY", "").strip():
        raise core.SeoulAPIError("서울시 API 키가 설정되지 않았습니다. .env의 SEOUL_API_KEY를 확인해 주세요.")
    try:
        first = _fetch_page(1)
        starts = range(1 + PAGE_SIZE, int(first["list_total_count"]) + 1, PAGE_SIZE)
        with ThreadPoolExecutor(max_workers=8) as pool:
            pages = [first, *pool.map(_fetch_page, starts)]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        # 오류 글에 인증키가 든 주소가 있어 원래 오류는 잇지 않습니다.
        raise core.SeoulAPIError("서울시 문화행사 정보를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.") from None
    return parse_events((row for page in pages for row in page["row"]), seoul_today())


def load_events():
    """끝나지 않은 행사 목록입니다. 6시간 동안 기억하고, 새로 받지 못하면 앞서 받은 목록을 씁니다."""
    with _cache_lock:
        if _cache["events"] is None or time.monotonic() - _cache["loaded_at"] > CACHE_SECONDS:
            try:
                _cache.update(events=fetch_events(), loaded_at=time.monotonic())
            except core.SeoulAPIError:
                if _cache["events"] is None:
                    raise
        today = seoul_today()
        return [event for event in _cache["events"] if event["end"] >= today]


def _text(value):
    return " ".join(str(value or "").split())


def _https(value):
    text = _text(value)
    return text if text.startswith("https://") else None


# "18:00~23:00"이나 "31.(목) 22:00 ~ 27.1.1.(금) 01:00"처럼 시작과 끝이 함께 적힌 시간입니다.
TIME_RANGE_PATTERN = re.compile(r"(\d{1,2}):(\d{2})\s*[~-]\s*(?:[\d.\s]*\([월화수목금토일]\)\s*)?(\d{1,2}):(\d{2})")
NIGHT_START, NIGHT_END = 17, 21


def night_hours(text):
    """오후 5시 이후에 시작해 밤 9시 이후에 끝나는 행사의 시간("18:00~23:00")입니다. 분명하지 않으면 None입니다."""
    for start, start_minute, end, end_minute in TIME_RANGE_PATTERN.findall(text):
        until = int(end) + (24 if int(end) < 6 else 0)  # 새벽에 끝나면 다음 날로 봅니다
        if NIGHT_START <= int(start) and NIGHT_END <= until:
            return f"{start}:{start_minute}~{end}:{end_minute}"
    return None


def event_kind(category):
    if category.startswith("축제"):
        return "축제"
    if category == "전시/미술":
        return "전시"
    if category in SHOW_CATEGORIES:
        return "공연"
    return "교육·체험" if category == "교육/체험" else "기타"


def parse_events(rows, today):
    events = {}
    for row in rows:
        title, place = _text(row.get("TITLE")), _text(row.get("PLACE"))
        try:
            start, end = (date.fromisoformat(str(row[key])[:10]) for key in ("STRTDATE", "END_DATE"))
        except (KeyError, ValueError):
            continue
        if not title or end < today:
            continue
        try:
            lat, lng = float(row["LAT"]), float(row["LOT"])
        except (KeyError, TypeError, ValueError):
            lat = lng = None
        if lat is not None and not (37 < lat < 38 and 126 < lng < 128):  # 비었거나 위도와 경도가 바뀐 값
            lat = lng = None
        events[(title, place)] = {
            "title": title,
            "kind": event_kind(_text(row.get("CODENAME"))),
            "category": _text(row.get("CODENAME")),
            "place": place,
            "gu": _text(row.get("GUNAME")),
            "start": start,
            "end": end,
            "time": _text(row.get("PRO_TIME")),
            "is_free": _text(row.get("IS_FREE")) == "무료",
            "fee": _text(row.get("USE_FEE")),
            "target": _text(row.get("USE_TRGT")),
            "image": _https(row.get("MAIN_IMG")),
            "url": _https(row.get("HMPG_ADDR")) or _https(row.get("ORG_LINK")),
            "lat": lat,
            "lng": lng,
        }
    return sorted(events.values(), key=lambda event: (event["end"], event["start"], event["title"]))


# ---- 조건 정하기 ----

def _add_months(day, count):
    index = day.year * 12 + day.month - 1 + count
    return date(index // 12, index % 12 + 1, 1)


def asked_period(text, today):
    """질문에 적힌 때를 (시작일, 끝일, 화면에 쓸 말)로 바꿉니다. 때를 말하지 않았으면 None입니다."""
    saturday = today + timedelta(days=(5 - today.weekday()) % 7)
    if today.weekday() == 6:  # 일요일에 묻는 "주말"은 오늘입니다
        saturday = today - timedelta(days=1)
    monday = today - timedelta(days=today.weekday())

    if match := re.search(r"(?<!\d)(\d{1,2})\s*월\s*(\d{1,2})\s*일", text):
        try:
            day = date(today.year, int(match[1]), int(match[2]))
            if day < today:
                day = day.replace(year=today.year + 1)
        except ValueError:
            return None
        return day, day, f"{day.month}월 {day.day}일"
    if re.search(r"다음\s*주\s*말", text):
        return saturday + timedelta(days=7), saturday + timedelta(days=8), "다음 주말"
    if re.search(r"주말", text):
        return max(saturday, today), saturday + timedelta(days=1), "이번 주말"
    if re.search(r"다음\s*주", text):
        return monday + timedelta(days=7), monday + timedelta(days=13), "다음 주"
    if re.search(r"이번\s*주", text):
        return today, monday + timedelta(days=6), "이번 주"
    if re.search(r"크리스마스|성탄절", text):
        day = date(today.year if today <= date(today.year, 12, 25) else today.year + 1, 12, 25)
        return day, day, "크리스마스"
    if re.search(r"새해|신정", text):
        day = date(today.year + 1, 1, 1) if today.month > 1 else max(today, date(today.year, 1, 1))
        return day, day, "새해 첫날" if day.day == 1 else "오늘"
    if re.search(r"연말", text):
        return today, date(today.year, 12, 31), "연말까지"
    if re.search(r"다음\s*달", text):
        start = _add_months(today, 1)
        return start, _add_months(today, 2) - timedelta(days=1), "다음 달"
    if re.search(r"이번\s*달", text):
        return today, _add_months(today, 1) - timedelta(days=1), "이번 달"
    if match := re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월", text):
        month = int(match[1])
        start = date(today.year + (month < today.month), month, 1)
        return max(start, today), _add_months(start, 1) - timedelta(days=1), f"{month}월"
    for pattern, days, label in ((r"모레", 2, "모레"), (r"내일", 1, "내일"), (r"오늘|지금|현재", 0, "오늘")):
        if re.search(pattern, text):
            day = today + timedelta(days=days)
            return day, day, label
    return None


def distance_km(a, b):
    """두 (위도, 경도) 사이의 거리입니다."""
    lat = math.radians((a[0] + b[0]) / 2)
    return 111.2 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(lat))


def _plain(text):
    return re.sub(r"[^0-9a-z가-힣]", "", text.lower())


def asked_kind(task):
    """(종류, 서울시 분류, 화면에 쓸 말)입니다. "무료인 것만"처럼 종류를 빼고 이어 물으면 앞 질문에서 찾습니다."""
    for text in reversed(task["said"]):
        words = [item for item in KIND_WORDS if item[0] in text.replace("오전시", "")]
        if words:
            if len({kind for _, kind, _ in words}) > 1:  # "전시나 공연"
                return "전체", "", "행사"
            word, kind, category = words[0]
            return kind, category, word if category else kind
    return task["kind"], "", "행사" if task["kind"] == "전체" else task["kind"]


def place_filter(name, places):
    """장소 이름을 (화면에 쓸 말, 행사를 고르는 함수)로 바꿉니다. 자치구, 121곳 근처, 행사장 이름 순서로 봅니다."""
    name = re.sub(r"\s*(?:근처|주변|부근|일대)$", "", name.strip())
    plain = _plain(name)
    if plain in ("", "서울", "서울시", "서울특별시"):
        return "서울", lambda event: True
    gu = next((gu for gu in GU_NAMES if plain in (gu, gu[:-1]) and len(plain) > 1), None)
    if gu:
        return gu, lambda event: event["gu"] == gu
    points = [(place["lat"], place["lng"]) for place in core.find_places(name, places) if place.get("lat")]

    def matches(event):
        if is_venue(name, event):
            return True
        return bool(event["lat"]) and any(distance_km(point, (event["lat"], event["lng"])) <= NEAR_KM for point in points)

    return f"{name} 근처" if points else name, matches


def is_venue(name, event):
    """행사장이 그곳인지 봅니다. "[세종문화회관] 호두까기인형"처럼 제목에만 적힌 경우도 있습니다."""
    return bool(_plain(name)) and _plain(name) in _plain(event["place"] + event["title"])


def find_events(events, task, places, today):
    """조건에 맞는 행사를 찾아 (행사 목록, 조건을 적은 말)을 돌려줍니다.

    task는 core.route_question이 고른 {"place", "kind", "free", "keyword", "said"}입니다.
    said는 사용자가 한 말이고, 이어 묻는 말이면 앞 질문이 함께 들어 있습니다.
    """
    kind, category, label = asked_kind(task)
    place, keyword = task["place"], task["keyword"]
    period = next(filter(None, (asked_period(text, today) for text in reversed(task["said"]))), None)
    if period:
        start, end, when = period
    elif keyword:  # 이름으로 물은 행사는 언제 열리든 찾습니다
        start, end, when = today, date.max, ""
    elif kind == "축제":
        start, end, when = today, today + timedelta(days=FESTIVAL_DAYS), "2주 안에"
    else:
        start, end, when = today, today, "오늘"
    where, is_there = place_filter(place, places)
    plain_keyword = _plain(keyword)
    found = [
        event for event in events
        if event["start"] <= end and event["end"] >= start
        and is_there(event)
        # 신청을 받는 강좌가 많아, 교육·체험은 따로 물었을 때만 보여 줍니다.
        and (event["kind"] == kind if kind != "전체" else event["kind"] != "교육·체험")
        and category in ("", event["category"])
        and (event["is_free"] or not task["free"])
        and plain_keyword in _plain(event["title"] + event["place"])
    ]
    # 그 장소에서 열리는 행사를 근처 행사보다 앞에 두고, 나중에도 볼 수 있는 긴 행사는 뒤로 보냅니다.
    found.sort(key=lambda event: (not is_venue(place, event), event["end"] - event["start"], event["end"]))
    words = [when, f"{where}에서 열리는", "무료" if task["free"] else "", keyword, label]
    return found, " ".join(word for word in words if word)


# ---- 설명하기 ----

def event_period(event):
    if event["start"] == event["end"]:
        return f"{event['start']:%Y-%m-%d}"
    return f"{event['start']:%Y-%m-%d}~{event['end']:%Y-%m-%d}"


def pick_events(question, found):
    """질문에 어울리는 행사를 Solar가 고릅니다. (앞으로 옮긴 목록, 설명)을 돌려줍니다."""
    candidates = found[:CANDIDATE_LIMIT]
    listing = [
        {
            "번호": number, "제목": event["title"], "종류": event["kind"], "장소": event["place"], "기간": event_period(event),
            "대상": event["target"][:60],
            "요금": "무료" if event["is_free"] else event["fee"][:80] or "유료",
        }
        for number, event in enumerate(candidates, start=1)
    ]
    model = ChatUpstage(
        model=core.MODEL, temperature=0, max_tokens=core.MAX_TOKENS, api_key=os.getenv("UPSTAGE_API_KEY", "").strip()
    )
    result = model.with_structured_output(EventPicks).invoke([
        SystemMessage(content=PICK_SYSTEM_PROMPT),
        HumanMessage(content=f"사용자 질문: {question}\n행사 목록:\n{listing}"),
    ])
    numbers = [number for number in dict.fromkeys(result.numbers if result else []) if 1 <= number <= len(candidates)]
    if not numbers:
        return found, ""
    picks = [candidates[number - 1] for number in numbers[:MAX_PICKS]]
    return picks + [event for event in found if event not in picks], " ".join(re.split(r"(?<=[.!?])\s+", " ".join(result.comment.split()))[:2])

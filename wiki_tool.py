"""서울 나들이 위키의 목차를 바탕으로 문서를 읽고, 답과 화면용 출처를 분리합니다."""
import json
import os
import re
import unicodedata
from datetime import timedelta
from pathlib import Path
from typing import Annotated

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_upstage import ChatUpstage
from pydantic import Field

import core

ROOT = Path(__file__).resolve().parent / "wiki"
NOT_FOUND = "위키에서 질문에 대한 답을 찾지 못했어요."
INDEX_ROW = re.compile(r"^- \[([^]]+)\]\(([^)]+\.md)\) — (.+)$", re.M)
FOOTNOTE = re.compile(r"^\[\^[^]]+\]: (.+)$", re.M)


def nfc(text):
    return unicodedata.normalize("NFC", text)


def catalog():
    index = (ROOT / "index.md").read_text(encoding="utf-8")
    return {nfc(title): (nfc(path), description) for title, path, description in INDEX_ROW.findall(index)}


def document_path(relative):
    """NFC로 비교하고 실제 디스크에 있는 이름으로 엽니다. 모호한 경로도 거절합니다."""
    current = ROOT
    for part in relative.split("/"):
        if part in ("", ".", ".."):
            raise ValueError("잘못된 문서 경로")
        current, = [item for item in current.iterdir() if nfc(item.name) == part]
        if current.is_symlink():
            raise ValueError("링크 경로")
    return current


def wiki_reader(allowed=None):
    """질문마다 허용한 목차를 고정해 다른 대화의 도구에 영향을 주지 않습니다."""
    # 제목 설명에 등장하는 시설명을 별도 문서로 만들어 내지 않게 API 인자에도 후보를 넣습니다.
    schema = {"enum": list(allowed)} if allowed is not None else None

    @tool
    def read_wiki(titles: list[Annotated[str, Field(json_schema_extra=schema)]]) -> dict:
        """서울 나들이 위키 목차에서 질문과 관련된 문서 제목을 정확히 골라 최대 6개까지 읽습니다."""
        return read_documents(titles, allowed)

    if allowed is not None:
        read_wiki.description += f" titles에는 이 목록의 제목만 그대로 넣으세요. {json.dumps(list(allowed), ensure_ascii=False)}"
    return read_wiki


read_wiki = wiki_reader()


def read_documents(titles, allowed):
    if not 1 <= len(titles) <= 6:
        return {"오류": "문서 제목을 1~6개 선택해 주세요."}
    titles = list(dict.fromkeys(nfc(title) for title in titles))
    try:
        items = catalog() if allowed is None else allowed
        if not all(title in items for title in titles):
            return {"오류": "목차의 제목만 사용할 수 있습니다.", "선택 가능한 제목": list(items)}
        rows = []
        for title in titles:
            relative, _ = items[title]
            body = document_path(relative).read_text(encoding="utf-8")
            rows.append({"이름": title, "값": relative.split("/")[-1], "풀이": body})
    except (OSError, ValueError):
        return {"오류": "위키 문서를 읽지 못했습니다."}
    return {"조건": ", ".join(titles), "결과": rows, "참고": "확인된 내용 없음은 허용이나 금지를 뜻하지 않습니다."}


def reference(row, question=""):
    """배포하지 않는 raw 경로 대신 각주의 공식 링크와 확인 날짜를 씁니다."""
    body = row["풀이"]
    checked = re.search(r'^checked: "([\d-]+)"', body, re.M)
    sources = []
    notes = FOOTNOTE.findall(body)
    # 비교 문서도 한 곳만 물었다면 그 장소의 각주만 보여 줍니다.
    aliases = {"동물원": "서울대공원", "테마가든": "서울대공원", "어린이박물관": "국립중앙박물관"}
    text = re.sub(r"\s+", "", question)
    names = {aliases.get(name, name) for name in FACILITY.findall(text)}
    if len(names) == 1 and not OTHER.search(text):
        place = next(iter(names))
        notes = [note for note in notes if place in note] or notes
    for note in notes:
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", note)
        links = [{"label": label, "url": url} for label, url in re.findall(r"\[([^]]+)\]\((https?://[^)\s]+)\)", note)]
        if links:
            sources.append({"links": links, "checked": ", ".join(dates) or (checked[1] if checked else "")})
    return {"filename": row["값"], "sources": sources}


# 질문 시각은 허용하지만 질문에 쓴 요금은 근거에 포함하지 않습니다.
CLOCK = re.compile(
    r"(?<!\d)(오전|오후|저녁|밤|새벽|아침|낮)?\s*(\d{1,2})(?:\s*:\s*(\d{2})|\s*시(?!간)(?:\s*(\d{1,2})분|\s*(반))?)"
)
PRICE = re.compile(r"(?<![\d,])(\d[\d,]*(?:\.\d+)?)\s*(만|천)?\s*원")


def times(text):
    result = set()
    for period, hour, mm, minutes, half in CLOCK.findall(text):
        h = int(hour)
        if period in ("오후", "저녁", "밤", "낮") and h < 12:
            h += 12
        elif period in ("오전", "새벽", "밤") and h == 12:
            h = 0
        result.add((h, int(mm or minutes or (30 if half else 0))))
    return result


def prices(text):
    return {float(value.replace(",", "")) * {"만": 10000, "천": 1000, "": 1}[unit]
            for value, unit in PRICE.findall(text)}


def checked_answer(answer, question, bodies):
    evidence = "\n".join(FOOTNOTE.sub("", body.split("---\n", 2)[-1]) for body in bodies)
    allowed_times = times(evidence) | times(question)
    allowed_prices = prices(evidence)
    parts = re.split(r"(?<=[.!?])\s+|\n+", answer.replace("**", ""))
    return " ".join(part for part in parts if times(part) <= allowed_times and prices(part) <= allowed_prices).strip()


FACILITY = re.compile(r"국립중앙박물관|어린이박물관|북촌(?:한옥마을)?|서울대공원|동물원|테마가든")
OTHER = re.compile(r"경복궁|덕수궁|창덕궁|창경궁|종묘|고궁|한강(?:공원)?|칠궁|왕릉|숭례문|사직단")
RULES = {
    "음식": r"음식|음료|먹어|먹을|도시락|취사|간식|배달음식",
    "반려동물": r"반려|강아지|애완|개를|고양이|안내견",
    "돗자리와 텐트": r"돗자리|텐트|그늘막",
    "촬영": r"사진|촬영|카메라|플래시",
    "흡연": r"흡연|담배|금연",
    "자전거": r"자전거",
}
RULE = re.compile("|".join(RULES.values()))
GUIDE = re.compile(r"안내|방문|입장|관람|구경|이용|시간|몇시|몇살|연령|언제까지|요금|가격|얼마|무료|예약|예매|쉬|휴관|휴무|열|닫|마감|반입|규칙|금지|과태료|레드존|옐로우존")
COMPARE = re.compile(r"어디|되는곳|있는곳|가능한곳|비교|장소별|어느곳|어떤곳")


def comparison_rules(question):
    """장소를 지정하지 않은 규칙 검색이나 둘 이상을 비교하는 질문의 주제입니다."""
    text = re.sub(r"\s+", "", question)
    names = set(FACILITY.findall(text) + OTHER.findall(text))
    if len(names) == 1 or (not names and not re.search(r"곳|어디|장소|공원들|비교", text)):
        return set()
    return {title for title, pattern in RULES.items() if re.search(pattern, text)}


# 장소 이름의 일부지만 혼자서는 어디인지 알 수 없는 말입니다. "거리는?"은 가는 거리를, "어린이는?"은 요금을 묻는 말일 수 있습니다.
GENERIC_WORDS = frozenset(
    "거리 로데오거리 골목 먹자골목 시장 전통시장 전통 공원 대공원 광장 카페 입구 관광 특구 관광특구 마을 한옥 폭포 유적 호수 공항 "
    "운동장 단지 디지털 디지털단지 중심지 일대 명품 가구 어린이 서울 박물관".split()
)


def place_only(question, places):
    """'그럼 서울숲은?'처럼 질문의 내용이 장소 이름뿐인 경우입니다."""
    text = re.sub(r"\s+", "", question).rstrip("?!.,")
    name = re.sub(r"(?:은|는|도)요?$", "", re.sub(r"^(?:그럼|그러면)", "", text))
    if FACILITY.fullmatch(name) or OTHER.fullmatch(name) or name.lower() in core.PLACE_ALIASES:
        return name
    if name in GENERIC_WORDS:
        return None
    # find_places는 문장 안에 든 장소까지 찾으므로 검색어 전체가 이름의 일부인지 확인합니다.
    if len(name) >= 2 and any(name.lower() in p["name"].replace(" ", "").lower() for p in places):
        return name
    return None


def inherit_topic(history, places):
    """장소만 바꿔 물으면 직전 사용자 질문의 장소를 교체합니다. 모델 답변은 복사하지 않습니다."""
    question = history[-1]["text"]
    name = place_only(question, places)
    if not name or (len(history) > 1 and history[-2]["text"] == core.CHAT_ASK_START_MESSAGE):
        return question
    for message in reversed(history[:-1]):
        if message["role"] != "user":
            continue
        previous = message["text"]
        if place_only(previous, places):
            continue
        if not (GUIDE.search(previous) or RULE.search(previous) or live_topic(previous)
                or core.VISIT_PATTERN.search(previous) or core.TIME_PATTERN.search(previous)):
            break
        # "경복궁 입장료"와 "강남역 날씨" 모두 기존 장소를 남기지 않습니다.
        old_names = {part for p in places for part in re.split(r"[·()]", p["name"]) if part and part in previous}
        old_names.update(FACILITY.findall(previous) + OTHER.findall(previous))
        for old in sorted(old_names, key=len, reverse=True):
            previous = previous.replace(old, "")
        topic = re.sub(r"^(?:그럼\s*)?(?:에서|에는|은|는|에|의|도)?\s*", "", previous.strip())
        return f"{name} {topic}"
    return question


def live_topic(text):
    """위키와 분리할 실시간 주제입니다. 자전거도로 같은 규칙 표현은 도로 상황과 구분합니다."""
    return any(pattern.search(text) for pattern in (
        core.CROWD_PATTERN, core.WEATHER_PATTERN, core.LIVE_ACCESS_PATTERN, core.ACCESS_WORD_PATTERN,
    )) or bool(re.search(r"(?<!자전거)도로(?:가|는|에|\s|상황|교통|정체|어때|[?!.]|$)", text))


def split_live_question(question):
    """같은 장소의 실시간 질문과 이용 안내가 각각 독립된 문장일 때 나눕니다."""
    parts = re.split(r"(?<=[?!.])\s*|,\s*|(?:그리고|또한)\s*", question)
    live, guide = [], []
    for part in filter(str.strip, parts):
        if live_topic(part):
            live.append(part)
        else:
            guide.append(part)
    if not (guide and live):
        return None
    place = FACILITY.search(question)
    if not place:
        return None

    def with_place(parts):
        text = " ".join(parts)
        return text if FACILITY.search(text) or OTHER.search(text) else f"{place[0]} {text}"

    return with_place(guide), with_place(live)


def museum_request(question, history, places):
    """박물관의 현재·내일 개관 여부와 오늘의 추천만 코드로 처리합니다."""
    text = re.sub(r"\s+", "", question).rstrip("?!.")
    text = re.sub(r"^(?:그럼|그러면)", "", text)
    # 다른 시설이나 규칙을 함께 언급한 문장은 이 경로로 가로채지 않습니다.
    topic = re.sub(r"국립중앙박물관(?:에는|은|이|에|도)?", "", text)
    if re.fullmatch(r"(?:지금|현재|오늘|내일)?(?:은|도)?(?:문을?)?"
                    r"(?:열었|열어|여나|여는지|열려|여니|열까|닫았|개관|휴관|쉬어|쉬나|운영하)[가-힣]*", topic):
        intent = "tomorrow" if "내일" in topic else "open"
    elif re.fullmatch(r"(?:오늘|지금)?(?:은|도)?(?:몇시|언제).*(?:가면|가기|가는|가야|갈까|방문|추천).*"
                      r"|(?:오늘|지금)?(?:추천방문시간|추천시간|방문시간추천|가기좋은시간).*", topic):
        intent = "recommend"
    else:
        return None
    if RULE.search(topic) or live_topic(topic) or re.search(r"입장료|요금|가격|예매|예약|행사|전시회|비교|요일|휴관일|개관시간", topic):
        return None
    if core.MUSEUM in text:
        return intent
    # 모델 답변의 예시나 비교 대상은 다음 질문의 장소로 쓰지 않습니다.
    for message in reversed(history[:-1]):
        if message["role"] != "user":
            continue
        said = re.sub(r"\s+", "", message["text"])
        if recent := place_only(said, places):
            return intent if recent == core.MUSEUM else None
        names = set(FACILITY.findall(said) + OTHER.findall(said))
        if names or any(p["name"].replace(" ", "") in said for p in places) or core.FAMILY_PARK in said:
            return intent if names == {core.MUSEUM} and core.FAMILY_PARK not in said else None
        if COMPARE.search(said):
            break
    return None


# "어린이는?", "5살이면?"처럼 누구의 요금인지만 바꿔 묻는 말입니다.
AUDIENCE = re.compile(
    r"(?:그럼|그러면)?((?:(?:만)?\d{1,3}(?:살|세)(?:이상|이하|미만)?(?:아이|어린이)?"
    r"|어린이|아이|아기|유아|초등학생|중학생|고등학생|대학생|학생|청소년|어른|성인|노인|어르신|경로|장애인|외국인|단체)"
    r"(?:들)?)(?:은|는|도|이면|면)?요?[?!.]*"
)
FEE = re.compile(r"입장료|관람료|요금|가격|얼마|무료|공짜")


def inherit_fee(history, places):
    """사람만 바꿔 물으면 바로 앞의 요금 질문에 붙입니다. 앞 질문이 위키의 요금이 아니면 None입니다."""
    who = AUDIENCE.fullmatch(re.sub(r"\s+", "", history[-1]["text"]))[1]
    for index in range(len(history) - 2, -1, -1):
        message = history[index]
        if message["role"] != "user" or AUDIENCE.fullmatch(re.sub(r"\s+", "", message["text"])):
            continue
        parts = split_live_question(message["text"])
        previous = wiki_question(history[:index + 1], places, parts[0] if parts else None)
        return f"{previous} 다른 요금은 빼고 {who} 요금만 알려 주세요." if previous and FEE.search(previous) else None
    return None


def wiki_question(history, places, question=None):
    """실시간 질문은 제외하고, 장소를 생략한 후속 질문은 최근 사용자 발화로 보충합니다."""
    if not history:
        return None
    question = question or inherit_topic(history, places)
    text = re.sub(r"\s+", "", question)
    if AUDIENCE.fullmatch(text):
        return inherit_fee(history, places)
    if live_topic(question) or core.DISTANCE_PATTERN.search(question) or re.search(r"주차|행사|축제|공연|콘서트|전시회|전시추천|전시(?:중|해|있)|무슨전시|거리|실시간|추천(?:방문)?시간|지금가기", text):
        return None
    rule = RULE.search(text)
    if not rule and re.search(r"가면좋|가기좋|언제가면|시간추천|추천해|추천할|언제가좋", text):
        return None
    if not (rule or GUIDE.search(text) or times(text)):
        return None
    facilities = FACILITY.findall(text)
    others = set(OTHER.findall(text))
    if comparison_rules(question):
        return question
    if not rule and re.search(r"쉬|휴무|휴관|요일", text) and (
        len(set(facilities)) + len(others) > 1 or COMPARE.search(text) or "여는곳" in text
    ):
        return None
    if facilities:
        return question
    if others:
        return None
    # 새 장소가 나왔으면 그보다 앞선 장소로 거슬러 가지 않습니다.
    for msg in reversed(history):
        if msg["role"] != "user":
            continue
        said = re.sub(r"\s+", "", msg["text"])
        names = FACILITY.findall(said)
        if names:
            return f"{' '.join(names)}에 관한 이어진 질문입니다. {question}"
        if OTHER.search(said) or place_only(said, places) or any(p["name"].replace(" ", "") in said for p in places):
            return None
        if COMPARE.search(said):
            break
    return question if rule and re.search(r"곳|어디|장소|공원들|비교", text) else None


PROMPT = """서울 나들이 이용 안내에 답합니다. 아래 목차에서 직접 관련된 제목만 골라 read_wiki를 호출하세요.
규칙은 장소 요약보다 해당 규칙 문서를, 요금은 해당 입장료 문서를 우선합니다.
도구 결과의 본문만 근거로 간단한 한국어로 답하세요. 근거가 없으면 '위키에서 답을 찾지 못했어요.'라고 합니다.
'확인된 내용 없음'은 허용이나 금지로 해석하지 않습니다. 질문의 장소와 시설별 차이, 예외를 구별하세요.
여러 장소를 비교할 때는 확인된 장소별 조건을 말하세요. 질문에 없는 다른 규칙은 설명하지 않습니다.
방문 시간을 물으면 해당 장소 문서만 읽고, 묻지 않은 전세버스나 과태료, 통행 예외를 나열하지 마세요.
북촌은 북촌로11길 일대 레드존에만 관광 시간 제한이 있음을 분명히 하고, 질문 시각의 가능 여부와 방문 시간을 함께 답하세요.
시각은 HH:MM, 금액은 원 단위로 씁니다. 마크다운, 각주, 출처와 도구 이름은 쓰지 않습니다.
"""


def date_context(now):
    def stamp(at):
        return f"{at.year}년 {at.month}월 {at.day}일 {core.WEEKDAYS[at.weekday()]}요일 {at:%H:%M}"

    return (f"서울 기준 오늘은 {stamp(now)}, 내일 같은 시각은 {stamp(now + timedelta(days=1))}입니다.\n"
            "날짜와 요일은 문서의 조건을 적용하는 데 쓰세요. 기준 시각을 방문 시각으로 가정하거나 답에 반복하지 마세요.\n")


def answer_wiki(question):
    try:
        items = catalog()
        rules = comparison_rules(question)
        if rules:
            items = {title: entry for title, entry in items.items() if title in rules and entry[0].startswith("규칙/")}
        if not items:
            return NOT_FOUND, None
        menu = "\n".join(f"{title} — {desc}" for title, (_, desc) in items.items())
    except (OSError, ValueError):
        return NOT_FOUND, None
    model = ChatUpstage(model=core.MODEL, temperature=0, max_tokens=core.MAX_TOKENS,
                        api_key=os.getenv("UPSTAGE_API_KEY", "").strip())
    prompt = PROMPT + date_context(core.seoul_now())
    if rules:
        if "반려동물" in rules:
            prompt += "서울대공원은 공원과 동물원·테마가든을 나누고 보조견과 안내견의 적용 장소를 구분하세요.\n"
        prompt += ("비교할 때는 허용 장소와 조건을 먼저 답하세요. 시설별 제한과 예외는 원문대로 구분하세요. "
                   "장소별 내용은 규칙 문서 안에서 찾으세요. 장소명은 도구 인자에 넣지 마세요.\n"
                   f"read_wiki에 보낼 인자 {json.dumps({'titles': list(items)}, ensure_ascii=False)}\n")
    else:
        prompt += "답은 3문장 이내로 쓰세요.\n"
    answer, records = core.answer_with_tools(model, [
        SystemMessage(content=prompt + "[목차]\n" + menu), HumanMessage(content=question),
    ], [wiki_reader(items) if rules else read_wiki])
    rows = {row["이름"]: row for record in records for row in record["결과"]}
    if not rows:
        return NOT_FOUND, None
    text = checked_answer(answer, question, [row["풀이"] for row in rows.values()])
    documents = [reference(row, question) for row in rows.values()]
    return text or NOT_FOUND, {"tool": read_wiki.name, "documents": documents}

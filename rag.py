"""고궁과 한강공원 이용 안내 문서를 적재하고, 찾은 문단을 근거로 답하는 기능입니다.

- 문서는 data/guide_*.txt 이고, 빈 줄로 나뉜 문단 하나가 청크 하나입니다.
- 벡터는 Supabase의 outing_chunks 테이블에 둡니다. 수업에서 쓰는 chunks 테이블은 건드리지 않습니다.
- 문서를 고친 뒤에는 uv run python load_guides.py 로 다시 적재합니다.
"""
import os
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_postgres import PGEngine, PGVectorStore
from langchain_upstage import ChatUpstage, UpstageEmbeddings
from pydantic import BaseModel, Field

from core import (
    CLOSE_AFTER_ENTRY,
    CLOSED_WEEKDAY,
    FUTURE_DAY_PATTERN,
    GUIDED_WEEKDAYS,
    MAX_TOKENS,
    MODEL,
    PALACE_LAST_ENTRY,
    PALACE_OPEN,
    TIME_LEFT_PATTERN,
    TODAY_PATTERN,
    WEEKDAYS,
    answer_with_tools,
    minutes_text,
    palace_day,
)

TABLE = "outing_chunks"
EMBEDDING_MODEL = "solar-embedding-2"
SEARCH_COUNT = 4  # 질문마다 Solar에 보여 줄 문단 수
DATA_DIR = Path(__file__).resolve().parent / "data"

# 출처와 확인한 날짜는 화면에 보여 주기만 하고 검색에는 쓰지 않습니다.
GUIDES = {
    "palace": {
        "title": "고궁 관람 안내",
        "file": "guide_palace.txt",
        "url": "https://royal.khs.go.kr/ROYAL/contents/R702000000.do",
        "source": "궁능유적본부",
        "checked": "2026-12-19",
    },
    "hangang": {
        "title": "한강공원 이용 안내",
        "file": "guide_hangang.txt",
        "url": "https://hangang.seoul.go.kr",
        "source": "서울시 미래한강본부",
        "checked": "2026-12-19",
        # 문서를 만든 뒤에 더하거나 다시 확인한 문단만 따로 적습니다(문단 번호: 확인한 날).
        "checked_paragraphs": {15: "2026-12-20", 16: "2026-12-20", 17: "2026-12-20"},
    },
}

# 요일과 나이 비교는 Solar가 자주 틀려서 코드로 계산합니다. guide_palace.txt의 쉬는 날과 요금을 고치면 여기와 core.py의 CLOSED_WEEKDAY도 고칩니다.
PALACE_NAMES = ("경복궁", "창덕궁", "창경궁", "덕수궁", "종묘")
PalaceName = Literal["경복궁", "창덕궁", "창경궁", "덕수궁", "종묘"]
CLOSED_DAY_PARAGRAPH, JONGMYO_PARAGRAPH = 1, 6
HOURS_PARAGRAPH = {"경복궁": 2, "창덕궁": 3, "창경궁": 4, "덕수궁": 4, "종묘": JONGMYO_PARAGRAPH}  # 관람 시간을 설명하는 문단
FREE_MAX_AGE = {"내국인": 24, "외국인": 18}
FREE_MIN_AGE = 65
FREE_ENTRY_PARAGRAPH = 10  # guide_palace.txt에서 무료 대상을 설명하는 문단 번호
ADMISSION_FEE = {"경복궁": 3000, "창덕궁": 3000, "창경궁": 1000, "덕수궁": 1000, "종묘": 1000}
GARDEN_FEES = ((19, 5000), (7, 2500))  # 창덕궁 후원: (이 나이부터, 금액). 만 7세 미만은 문서에 없습니다
GROUP_SIZE = 10  # 요금을 내는 사람이 이만큼이면 단체 요금입니다
GROUP_FEE = {"경복궁": 2400, "창덕궁": 2400, "덕수궁": 800, "창경궁": 800}  # 종묘의 단체 요금은 문서에 없습니다
PASS_FEE = 6000  # 궁궐 통합관람권. 후원은 들어 있지 않습니다
ADMISSION_PARAGRAPH, GARDEN_PARAGRAPH, PASS_PARAGRAPH = 8, 9, 12
# 이름 대신 묶어 부르는 말입니다. 앞에서부터 처음 맞는 것을 씁니다.
PALACE_GROUPS = (
    (re.compile(r"(?:다섯|5)\s*(?:곳|군데|개)|(?:4|사)\s*대\s*궁.*종묘|종묘.*(?:4|사)\s*대\s*궁"), PALACE_NAMES),
    (re.compile(r"(?:4|사)\s*대\s*궁|(?:네|4)\s*(?:곳|군데|개)|궁[을를은는]?\s*(?:다|전부|모두)\s*(?:보|볼|봐|가|갈|돌|합)|모든\s*고?궁"), PALACE_NAMES[:4]),
)
WON_PATTERN = re.compile(r"(\d[\d,]*)\s*(만|천)?\s*원")
NO_SUM_MESSAGE = "합계 금액은 정확하게 계산해 드리지 못해요. 아래 근거에 적힌 금액을 확인해 주세요."
# "얼마나 걸려"와 "돈덕전"은 요금 질문이 아닙니다
FEE_PATTERN = re.compile(r"입장료|관람료|요금|얼마(?!나\s*(?:걸|오래|많))|무료|공짜|돈(?!덕)")

# "어른 2명"처럼 사람 수나 나이가 있으면 총액을 도구로 계산합니다.
PEOPLE_PATTERN = re.compile(
    r"\d+\s*(?:명|인(?!분)|살|세)|(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:명|분|사람|살)|둘이|셋이|넷이|"
    r"어른|성인|아이|애기|아기|어린이|청소년|부모님|엄마|아빠|할머니|할아버지"
)
AGE_PATTERN = re.compile(r"(\d{1,3})\s*(?:살|세)")
_PERSON = r"(?:어른|성인|부모님?|엄마|아빠|어머니|아버지|할머니|할아버지|남편|아내|부부|친구|저|나)"
_COUNT = r"(?:\d+|한|두|세|네|다섯)\s*(?:명|분|사람)"
ADULT_PATTERN = re.compile(rf"{_PERSON}|{_COUNT}|둘이|셋이|넷이")
CHILD_PATTERN = re.compile(r"아이|아기|애기|애들|애\s*\S*\s*명|어린이|청소년|학생|아들|딸|동생|조카|손주|손자|손녀|자녀")
# "외국인 친구 20살", "부모님 두 분 68세", "70살 어머니"처럼 나이와 함께 말한 사람입니다.
AGED_PERSON_PATTERN = re.compile(
    rf"(?:{_PERSON}\s*(?:은|는|이|가)?\s*)?(?:{_COUNT}\s*(?:은|는|이|가)?\s*)?(?:만\s*)?{AGE_PATTERN.pattern}"
    rf"\s*(?:인|된|짜리)?\s*(?:외국인|내국인)?\s*{_PERSON}?\s*(?:{_COUNT})?"
)
# 나이만으로 요금이 정해지지 않는 말입니다. 문단에서 찾아 답합니다.
SPECIAL_FEE_PATTERN = re.compile(r"한복|임산부|임신|장애|유공|다자녀|단체|할인|통합|환불|취소")

NOT_FOUND_MESSAGE = (
    "안내 문서에서 답을 찾지 못했어요. 고궁, 한강공원, 국립중앙박물관, 어린이박물관, 서울대공원, 북촌한옥마을의 이용 안내를 찾아볼 수 있어요.\n\n"
    "고궁은 [궁능유적본부](https://royal.khs.go.kr), 한강공원은 [미래한강본부](https://hangang.seoul.go.kr)나 "
    "120 다산콜센터, 그 밖의 장소와 맛집, 행사는 [비짓서울](https://korean.visitseoul.net)에서 확인해 주세요."
)

GUIDE_SYSTEM_PROMPT = """[역할]
당신은 서울 고궁과 한강공원의 이용 안내 문서를 보고 질문에 답하는 도우미입니다.

[배경]
질문과 비슷한 문단을 찾아 번호와 함께 제공합니다. 비슷하기만 하고 질문의 답은 없는 문단도 섞여 있습니다.
지금 날짜와 요일, 시각도 함께 제공합니다.

[할 일]
- "계산한 사실"이 있으면 이미 확인된 값이므로 결론을 그대로 따릅니다.
- 제공된 문단에 적힌 내용만으로 답합니다. 알고 있는 지식을 보태지 않습니다.
- 질문이 말한 장소와 항목을 직접 설명하는 문단만 근거로 씁니다. 다른 장소의 문단으로 답하지 않습니다.
- 직접 답하는 문단이 없으면 found를 false로 하고 나머지는 비웁니다.
- 계절, 요일, 나이에 따라 답이 달라지면 질문에 맞는 조건만 골라 답합니다. 질문에 때가 없으면 지금 날짜의 계절에 맞춥니다.
- "지금"이나 "오늘"을 물으면 지금 시각이 운영 시간 안인지, 입장 마감이 지났는지도 확인합니다.

[출력 형식]
- 답은 친근한 한국어 한 문장에서 세 문장으로 씁니다. 문단 번호는 답에 쓰지 않습니다."""


REWRITE_SYSTEM_PROMPT = """[역할]
당신은 안내 문서에서 답을 찾지 못한 질문을 다시 검색할 문장으로 바꾸는 도우미입니다.

[배경]
문서에는 서울 고궁과 한강공원의 이용 안내만 있고, 다루는 주제를 목록으로 제공합니다.

[할 일]
- 줄임말, 새로 생긴 말, 외래어는 먼저 쉬운 말로 풉니다. 예를 들어 "나이트 투어"는 밤에 보는 것, "치맥"은 음식과 술입니다.
- 풀어 쓴 뜻과 가까운 주제가 목록에 있으면, 장소는 그대로 두고 그 주제에 나오는 말로 검색 문장을 바꿔 씁니다.
- 다른 장소(박물관, 서울숲 등)나 목록에 없는 주제(맛집, 행사, 역사 등)를 물으면 has_topic을 false로 합니다.
- 질문에 없는 장소나 조건을 보태지 않습니다."""


GUIDE_TOOL_PROMPT = """[역할]
당신은 서울 고궁의 관람 시간과 입장료를 묻는 질문에 도구로 계산해 답하는 도우미입니다.

[할 일]
- 질문에 맞는 도구를 쓰고, 도구가 돌려준 값만 근거로 답합니다. 직접 계산하지 않습니다.
- 묻는 것에 먼저 답합니다. 얼마나 볼 수 있는지 물으면 문을 닫을 때까지 남은 시간으로 답하고, 입장 마감도 알려 줍니다.
- 지금 들어갈 수 없다는 결과가 나오면 그 까닭을 먼저 말합니다.
- 입장료를 물으면 총 금액을 먼저 말합니다. 결과에 무료인 사람이 있을 때만 누가 무료인지 알려 줍니다.
- 질문에 없는 내용(날씨, 혼잡도, 주차)은 말하지 않습니다.

[출력 형식]
- 제목과 목록 없이 친근한 한국어 한두 문장으로 씁니다."""


class GuideSearchError(Exception):
    """안내 문서 데이터베이스에 연결하거나 검색하지 못했을 때 발생합니다."""


class GuideAnswer(BaseModel):
    # 결론을 먼저 쓰면 뒤에 쓴 근거와 어긋나기도 해서, 조건을 확인하는 칸을 맨 앞에 둡니다. 화면에는 보이지 않습니다.
    check: str = Field(description="질문의 장소, 나이, 날짜, 시각이 문단의 어느 조건에 해당하는지 먼저 한두 문장으로 확인합니다.")
    found: bool = Field(description="제공된 문단에 질문의 답이 직접 적혀 있으면 true, 없으면 false입니다.")
    evidence: list[int] = Field(default_factory=list, description="답에 쓴 문단의 번호입니다. 쓰지 않은 문단은 넣지 않습니다.")
    answer: str = Field(default="", description="check에서 확인한 조건과 같은 결론으로 쓴 답입니다. found가 false이면 비웁니다.")


class GuideRewrite(BaseModel):
    has_topic: bool = Field(description="질문이 묻는 장소와 항목을 다루는 주제가 목록에 있으면 true, 없으면 false입니다.")
    query: str = Field(default="", description="문서에 나오는 말로 바꿔 쓴 검색 문장 하나입니다. has_topic이 false이면 비웁니다.")


def split_paragraphs(text):
    """빈 줄을 기준으로 글을 문단으로 나눕니다."""
    paragraphs = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [paragraph.strip() for paragraph in paragraphs if paragraph.strip()]


def guide_chunks():
    """안내 문서를 문단 청크로 바꿉니다. 문단 번호는 문서마다 1부터 셉니다."""
    chunks = []
    for guide_id, guide in GUIDES.items():
        text = (DATA_DIR / guide["file"]).read_text(encoding="utf-8")
        for number, paragraph in enumerate(split_paragraphs(text), start=1):
            chunks.append(Document(page_content=paragraph, metadata={"guide": guide_id, "paragraph": number}))
    return chunks


def search_text(chunk):
    """벡터를 만들 때 쓸 글입니다. 고궁 공통 규칙에는 궁 이름을 붙입니다. 화면과 Solar에는 원래 문단을 씁니다.

    "고궁"이라고만 적힌 문단은 "경복궁 돗자리"를 물으면 경복궁이 적힌 다른 문단에 밀립니다.
    """
    text = chunk.page_content
    if chunk.metadata["guide"] == "palace" and not any(name in text[:60] for name in PALACE_NAMES):
        return f"({', '.join(PALACE_NAMES)} 공통) {text}"
    return text


def _embeddings():
    return UpstageEmbeddings(model=EMBEDDING_MODEL, api_key=os.getenv("UPSTAGE_API_KEY", "").strip())


def _connect():
    url = os.getenv("SUPABASE_DB_URL", "").strip().split("?")[0]  # 주소 끝의 옵션은 asyncpg가 읽지 못합니다
    if not url:
        raise GuideSearchError("안내 문서를 찾을 수 없어요. SUPABASE_DB_URL 설정을 확인해 주세요.")
    url = re.sub(r"^postgres(ql)?(\+asyncpg)?://", "postgresql+asyncpg://", url)
    # 무료 DB의 연결 수를 아끼고, 오래 쉬어 끊긴 연결은 다시 맺습니다.
    return PGEngine.from_connection_string(url, pool_size=2, max_overflow=1, pool_pre_ping=True, pool_recycle=300)


_store = None


def get_store():
    """처음 찾을 때 한 번만 데이터베이스에 연결합니다."""
    global _store
    if _store is None:
        _store = PGVectorStore.create_sync(
            engine=_connect(),
            embedding_service=_embeddings(),
            table_name=TABLE,
            metadata_columns=["guide", "paragraph"],
        )
    return _store


def chunk_id(chunk):
    """문서와 문단 번호가 같으면 늘 같은 id를 돌려줍니다."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{TABLE}/{chunk.metadata['guide']}/{chunk.metadata['paragraph']}"))


def search_guides(question, count=SEARCH_COUNT):
    """질문과 가까운 문단을 (Document, 유사도) 목록으로 돌려줍니다."""
    try:
        results = get_store().similarity_search_with_score(question, k=count)
    except GuideSearchError:
        raise
    except Exception as error:
        # 오류 글에 접속 주소가 들어 있을 수 있어 종류만 남깁니다.
        raise GuideSearchError(
            f"안내 문서를 찾지 못했어요. 잠시 뒤 다시 물어봐 주세요. ({type(error).__name__})"
        ) from None
    return [(document, 1 - distance) for document, distance in results]


def _day_text(question, now):
    """지금 날짜와 시각을 알려 줍니다. 내일은 물었을 때만 넣습니다. 늘 넣으면 지금을 물어도 내일로 답하기도 합니다."""

    def day(value):
        return f"{value.year}년 {value.month}월 {value.day}일 {WEEKDAYS[value.weekday()]}요일"

    text = f"지금: {day(now)} {now:%H:%M}"
    if "내일" in question:
        text += f"\n내일: {day(now + timedelta(days=1))}"
    return text


def asked_palaces(question):
    """요금을 물은 궁 이름을 찾습니다. "4대궁"처럼 묶어 부르면 이름으로 풀어 줍니다."""
    if "궁" in question:
        for pattern, names in PALACE_GROUPS:
            # 이름을 직접 말했으면 "둘 다 보면" 같은 말을 전체로 넓히지 않습니다.
            if (match := pattern.search(question)) and ("대" in match.group() or not any(name in question for name in PALACE_NAMES[:4])):
                return list(names)
    has_garden = "후원" in question
    return [name for name in ADMISSION_FEE if name in question or (has_garden and name == "창덕궁")]


def remove_unknown_amounts(answer, source):
    """source에 없는 금액이 든 문장을 뺍니다. Solar가 직접 더하거나 곱한 금액은 자주 틀립니다."""

    def amounts(text):
        return {int(number.replace(",", "")) * {"만": 10000, "천": 1000}.get(unit, 1) for number, unit in WON_PATTERN.findall(text)}

    known = amounts(source) | ({0} if "무료" in source else set())  # "무료라서 0원"은 지어낸 금액이 아닙니다
    sentences = re.split(r"(?<=[.!?])\s+", answer.strip())
    kept = [sentence for sentence in sentences if amounts(sentence) <= known]
    if len(kept) == len(sentences):
        return answer.strip()
    if kept[:1] != sentences[:1]:
        return NO_SUM_MESSAGE  # 결론이 빠지면 남은 문장만으로는 뜻이 통하지 않습니다
    return " ".join([*kept, NO_SUM_MESSAGE])


def free_entry_answer(question):
    """나이로 고궁 무료입장이 정해지면 답을 만들고, 아니면 None을 돌려줍니다.

    Solar는 계산한 결과를 넘겨도 "20살은 만 25세 미만이라 요금을 낸다"처럼 거꾸로 답해서 문장까지 코드로 정합니다.
    """
    # 창덕궁 후원은 무료 대상이 다르고, 장소가 고궁이 아니면 이 규칙을 쓸 수 없습니다.
    is_palace = "고궁" in question or asked_palaces(question) or any(name in question for name in CLOSED_WEEKDAY)
    if not is_palace or "후원" in question or not FEE_PATTERN.search(question):
        return None
    visitor = "외국인" if "외국인" in question else "내국인"
    ages = dict.fromkeys(int(age) for age in re.findall(r"(\d{1,3})\s*(?:살|세)", question))
    is_free = {age: age <= FREE_MAX_AGE[visitor] or age >= FREE_MIN_AGE for age in ages}
    if not any(is_free.values()):
        return None  # 요금을 내는 나이면 금액은 문단에서 찾아 답합니다
    sentences = [
        f"{age}살 {visitor}은 " + ("고궁에 무료로 들어갈 수 있어요." if free else "입장료를 내야 해요.")
        for age, free in is_free.items()
    ]
    return " ".join(sentences) + f" 만 {FREE_MAX_AGE[visitor]}세 이하와 만 {FREE_MIN_AGE}세 이상이 무료이고, 나이를 확인할 수 있는 신분증이 필요해요."


def total_fee_answer(question):
    """창덕궁 후원이나 여러 궁의 요금을 더해 (답, 근거 문단 번호)를 만들고, 계산할 질문이 아니면 None을 돌려줍니다.

    Solar는 후원 요금만 말하고 함께 사야 하는 전각 관람권을 자주 빠뜨립니다.
    """
    has_garden = "후원" in question
    palaces = asked_palaces(question)
    if not FEE_PATTERN.search(question) or not (has_garden or len(palaces) > 1):
        return None
    # 나이만으로 요금이 정해지지 않는 질문은 문단에서 찾아 답합니다.
    if SPECIAL_FEE_PATTERN.search(question) or re.search(r"주차|한강", question):
        return None

    visitor = "외국인" if "외국인" in question else "내국인"
    ages = list(dict.fromkeys(int(age) for age in re.findall(r"(\d{1,3})\s*(?:살|세)", question)))
    sentences = []
    totals = []
    for age in ages or [None]:
        is_free = age is not None and (age <= FREE_MAX_AGE[visitor] or age >= FREE_MIN_AGE)
        fees = [(name + (" 전각" if has_garden and name == "창덕궁" else ""), 0 if is_free else ADMISSION_FEE[name]) for name in palaces]
        if has_garden:
            garden_fee = next((fee for start, fee in GARDEN_FEES if age is None or age >= start), None)
            if garden_fee is None:
                return None
            fees.append(("창덕궁 후원", garden_fee))
        total = sum(fee for _, fee in fees)
        totals.append(total)
        person = f"만 {FREE_MAX_AGE[visitor] + 1}~{FREE_MIN_AGE - 1}세 {visitor}" if age is None else f"{age}살 {visitor}"
        detail = ", ".join(f"{name} {f'{fee:,}원' if fee else '무료'}" for name, fee in fees)
        sentences.append(f"{person} 한 사람은 모두 {total:,}원이에요({detail}).")
    if not any(totals):
        return None  # 모두 무료면 free_entry_answer가 신분증 안내와 함께 답합니다

    paragraphs = [ADMISSION_PARAGRAPH]
    if has_garden:
        sentences.append("후원을 보려면 전각 관람권도 함께 있어야 해요.")
        paragraphs.append(GARDEN_PARAGRAPH)
    if not has_garden and max(totals) > PASS_FEE:
        sentences.append(f"궁궐 통합관람권은 {PASS_FEE:,}원이라 따로 사는 것보다 싸요.")
        paragraphs.append(PASS_PARAGRAPH)
    return " ".join(sentences), paragraphs


def closed_day_facts(question, now):
    """고궁이 그날 쉬는지 계산해 문장 목록으로 돌려줍니다. 공휴일 표가 있는 해에는 이동한 휴궁일도 반영합니다."""
    facts = []
    if re.search(r"오늘|지금|내일|열어|여나|여는", question):
        name, day = ("내일", now + timedelta(days=1)) if "내일" in question else ("오늘", now)
        weekday = WEEKDAYS[day.weekday()]
        for palace in CLOSED_WEEKDAY:
            if palace in question:
                status = palace_day(palace, day.date())
                if status.closed:
                    state = f"쉬는 날입니다({status.reason})"
                elif status.holiday:
                    state = f"휴궁일이 아닙니다({status.reason})"
                else:
                    state = "쉬는 요일이 아닙니다"
                particle = "는" if palace == "종묘" else "은"
                facts.append(f"{name}({weekday}요일) {palace}{particle} {state}.")
    return facts


def answer_from_chunks(question, documents, now=None):
    """문단만 근거로 답하고 (답, 근거 문단)을 돌려줍니다. 근거가 없으면 (None, [])입니다."""
    now = now or datetime.now(ZoneInfo("Asia/Seoul"))
    context = "\n\n".join(
        f"[문단 {number}] {GUIDES[document.metadata['guide']]['title']}\n{document.page_content}"
        for number, document in enumerate(documents, start=1)
    )
    facts = closed_day_facts(question, now)
    # 휴궁 여부만 물으면 확인된 날짜에 모델이 공휴일 단서를 다시 붙이지 않게 합니다.
    if facts and re.fullmatch(
        r"(?:오늘|내일)?(?:" + "|".join(CLOSED_WEEKDAY) + r")(?:은|는|이|가)?(?:오늘|내일)?"
        r"(?:문을?)?(?:열어|여나요|열어요|열리나요|쉬어|쉬나요|휴궁일이야)[?!.]*",
        re.sub(r"\s+", "", question),
    ):
        for doc in documents:
            if doc.metadata["guide"] == "palace" and doc.metadata["paragraph"] == CLOSED_DAY_PARAGRAPH:
                return facts[0], [doc]
    fact_text = "계산한 사실:\n" + "\n".join(f"- {fact}" for fact in facts) + "\n\n" if facts else ""
    model = ChatUpstage(
        model=MODEL,
        temperature=0,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    result = model.with_structured_output(GuideAnswer).invoke([
        SystemMessage(content=GUIDE_SYSTEM_PROMPT + ("\n계산에 없는 공휴일 조건을 덧붙이지 않습니다." if facts else "")),
        HumanMessage(content=f"{_day_text(question, now)}\n\n{fact_text}{context}\n\n질문: {question}"),
    ])
    # 근거 번호가 없거나 틀리면 답을 믿을 수 없으므로 찾지 못한 것으로 봅니다.
    if result is None or not result.found or not result.answer.strip():
        return None, []
    numbers = [number for number in dict.fromkeys(result.evidence) if 1 <= number <= len(documents)]
    if not numbers:
        return None, []
    return remove_unknown_amounts(result.answer, f"{question}\n{context}"), [documents[number - 1] for number in numbers]


def make_time_left_tool(now):
    """지금 시각(now)을 기준으로 고궁의 남은 시간을 계산하는 도구를 만듭니다. 시각과 요일은 모델이 넘기지 않습니다."""
    now = now.replace(second=0, microsecond=0)  # 화면에 보이는 시각과 계산이 1분 어긋나지 않게 합니다

    @tool
    def palace_time_left(palace: PalaceName, arrive_at: str = "") -> dict:
        """고궁의 입장 마감과 문 닫는 시각까지 오늘 얼마나 남았는지 계산합니다. "지금 가면 얼마나 볼 수 있어?", "마감까지 얼마나 남았어?" 같은 질문에 씁니다.

        palace는 사용자가 말한 궁 이름입니다. 여러 곳을 물으면 궁마다 한 번씩 부릅니다.
        arrive_at은 사용자가 말한 도착 시각입니다. 24시간제로 씁니다. 예: 오후 3시면 15:00. 지금을 묻거나 시각을 말하지 않았으면 비웁니다.
        """
        start = now
        if arrive_at.strip():
            try:
                start = datetime.combine(now, datetime.strptime(arrive_at.strip(), "%H:%M").time())
            except ValueError:
                return {"오류": "arrive_at은 15:00처럼 24시간제로 씁니다."}
            if start.time() < PALACE_OPEN:
                return {"오류": f"고궁은 {PALACE_OPEN:%H:%M}에 엽니다. 오후 시각을 물었으면 24시간제로 바꿔 다시 부릅니다."}
        weekday = WEEKDAYS[now.weekday()]
        condition = f"{palace}, {start:%H:%M} 기준"
        status = palace_day(palace, now.date())
        note = "날씨에 따라 관람 시간이 달라질 수 있어요." if status.known else "공휴일이나 날씨에 따라 관람 시간이 달라질 수 있어요."
        if status.closed:
            rows = [{"이름": palace, "값": "쉬는 날", "풀이": status.reason}]
            return {"조건": condition, "결과": rows, "참고": note}
        if not status.holiday and weekday in GUIDED_WEEKDAYS.get(palace, ""):
            rows = [{"이름": palace, "값": "시간제 관람", "풀이": f"{weekday}요일은 정해진 시간에 해설사와 50분 정도 함께 봅니다"}]
            return {"조건": condition, "결과": rows, "참고": note}

        last_entry = datetime.combine(now, next(entry for months, entry in PALACE_LAST_ENTRY[palace] if now.month in months))
        close = last_entry + CLOSE_AFTER_ENTRY

        def left(until):
            return minutes_text(int((until - start).total_seconds() // 60)) or "1분 미만"

        rows = []
        opening = datetime.combine(now, PALACE_OPEN)
        if start < opening:
            rows.append({"이름": "문 여는 시각까지", "값": left(opening), "풀이": f"{PALACE_OPEN:%H:%M}에 시작"})
            start = opening  # 아직 열지 않았으면 여는 시각부터 볼 수 있는 시간을 셉니다
        if start > last_entry:
            rows.append({"이름": "입장", "값": "마감됨", "풀이": f"{last_entry:%H:%M}에 입장 마감, 지금 들어갈 수 없음"})
        else:
            rows.append({"이름": "입장 마감까지", "값": left(last_entry), "풀이": f"{last_entry:%H:%M}에 입장 마감"})
            rows.append({"이름": "볼 수 있는 시간", "값": left(close), "풀이": f"{close:%H:%M}에 문을 닫음"})
        return {"조건": condition, "결과": rows, "참고": note}

    return palace_time_left


def make_palace_fee_tool(question):
    """총 입장료를 계산하는 도구를 만듭니다. 궁 이름과 후원은 질문에서 코드가 읽고, 모델은 누가 가는지만 넘깁니다."""
    names = asked_palaces(question)
    has_garden = "후원" in question

    @tool
    def calculate_palace_fee(
        ages: list[int] | None = None, foreign_ages: list[int] | None = None, adults: int = 0, children: int = 0,
    ) -> dict:
        """함께 가는 사람들의 고궁 총 입장료를 계산합니다. "어른 2명, 7살 아이 1명이면 경복궁 얼마야?"처럼 사람 수나 나이를 말하며 요금을 물을 때 한 번만 씁니다.

        궁은 이미 정해져 있으니 누가 가는지만 넘깁니다. 한 사람은 네 칸 가운데 한 곳에만 넣습니다.
        ages는 나이를 말한 내국인의 나이를 한 명씩 적은 목록입니다. 예: 68세 부모님 두 분이면 [68, 68].
        foreign_ages는 나이를 말한 외국인의 나이를 한 명씩 적은 목록입니다.
        adults는 나이를 말하지 않은 어른 수입니다. 묻는 사람도 함께 가는데 나이를 말하지 않았으면 여기에 셉니다.
        children은 나이를 말하지 않은 어린이와 청소년 수입니다.
        """
        ages, foreign_ages = list(ages or []), list(foreign_ages or [])
        everyone = ages + foreign_ages
        if min([adults, children, *everyone]) < 0 or not (everyone or adults or children):
            return {"오류": "사람 수를 ages, foreign_ages, adults, children 가운데 알맞은 곳에 넣습니다."}
        said = {int(age) for age in AGE_PATTERN.findall(question)}
        if not set(everyone) <= said:
            return {"오류": "질문에 나이가 없는 사람은 ages가 아니라 adults나 children에 셉니다."}
        if missing := sorted(said - set(everyone)):
            return {"오류": f"{', '.join(map(str, missing))}살은 adults나 children이 아니라 ages에 넣습니다."}
        if adults and everyone and not ADULT_PATTERN.search(AGED_PERSON_PATTERN.sub(" ", question)):
            return {"오류": "나이를 말한 사람을 adults에 또 세었습니다. adults를 0으로 하고 다시 부릅니다."}

        if children and not CHILD_PATTERN.search(question):
            return {"오류": "질문에 아이가 없습니다. 나이를 말하지 않은 사람은 adults에 셉니다."}

        paid = adults + sum(FREE_MAX_AGE["내국인"] < age < FREE_MIN_AGE for age in ages)
        paid += sum(FREE_MAX_AGE["외국인"] < age < FREE_MIN_AGE for age in foreign_ages)
        people = len(everyone) + adults + children
        rows, total = [], 0
        for name in names:
            fee = GROUP_FEE.get(name, ADMISSION_FEE[name]) if paid >= GROUP_SIZE else ADMISSION_FEE[name]
            steps = [f"{fee:,}원 × {paid}명"] if paid else []
            if people > paid:
                steps.append(f"무료 {people - paid}명")
            title = f"{name} 전각" if has_garden and name == "창덕궁" else name
            rows.append({"이름": title, "값": f"{fee * paid:,}원", "풀이": ", ".join(steps)})
            total += fee * paid
        if has_garden:
            fees = [next((fee for start, fee in GARDEN_FEES if age >= start), None) for age in everyone]
            unknown = fees.count(None)
            fees = [fee for fee in fees if fee is not None]
            fees += [GARDEN_FEES[0][1]] * adults + [GARDEN_FEES[1][1]] * children
            steps = [f"{fee:,}원 × {fees.count(fee)}명" for fee in dict.fromkeys(fees)]
            if unknown:
                steps.append(f"만 {GARDEN_FEES[1][0]}세 미만 {unknown}명은 요금을 알 수 없음(무료인지도 모름)")
            rows.append({"이름": "창덕궁 후원", "값": f"{sum(fees):,}원", "풀이": " + ".join(steps)})
            total += sum(fees)
        if len(rows) > 1:
            rows.append({"이름": "합계", "값": f"{total:,}원", "풀이": "모두 더한 금액"})

        notes = []
        if has_garden:
            notes.append("후원을 보려면 전각 관람권도 함께 있어야 해서 둘을 더했어요.")
            if unknown:
                notes.append(f"만 {GARDEN_FEES[1][0]}세 미만의 후원 요금은 안내 문서에 없어 {unknown}명은 후원 금액에서 뺐어요.")
        if people > paid:
            free = f"만 {FREE_MAX_AGE['내국인']}세 이하(외국인은 만 {FREE_MAX_AGE['외국인']}세 이하)"
            notes.append(f"{free}와 만 {FREE_MIN_AGE}세 이상은 무료이고 신분증이 필요해요.")
        if adults:
            notes.append(f"나이를 말하지 않은 어른은 만 {FREE_MAX_AGE['내국인'] + 1}~{FREE_MIN_AGE - 1}세로 계산했어요.")
        if has_garden and children:
            notes.append(f"아이의 후원 요금은 만 {GARDEN_FEES[1][0]}~{GARDEN_FEES[0][0] - 1}세로 계산했어요.")
        if paid >= GROUP_SIZE:
            notes.append(f"유료 관람객이 {GROUP_SIZE}명 이상이라 단체 요금이 있는 궁은 단체 요금으로 계산했어요.")
        elif paid and sum(ADMISSION_FEE[name] for name in names) > PASS_FEE:
            price = f"한 사람에 {PASS_FEE:,}원" + (f", {paid}명이면 {PASS_FEE * paid:,}원" if paid > 1 else "")
            notes.append(f"궁궐 통합관람권은 {price}이라 따로 사는 것보다 싸요(후원 제외).")
        return {"조건": f"{'·'.join(names)}, {people}명", "결과": rows, "참고": " ".join(notes)}

    return calculate_palace_fee


def guide_tools(question, now):
    """질문에 필요한 도구와, 그 도구의 근거가 되는 문단 번호를 돌려줍니다. 다른 질문은 전과 같이 문서에서 찾습니다."""
    if FEE_PATTERN.search(question) and PEOPLE_PATTERN.search(question) and not SPECIAL_FEE_PATTERN.search(question):
        if asked_palaces(question):
            numbers = [ADMISSION_PARAGRAPH, FREE_ENTRY_PARAGRAPH, *([GARDEN_PARAGRAPH] if "후원" in question else [])]
            return [make_palace_fee_tool(question)], numbers
    palaces = [name for name in PALACE_NAMES if name in question]
    if not palaces or "후원" in question:  # 후원은 입장 시간이 따로 있습니다
        return [], []
    is_today = TODAY_PATTERN.search(question) or not FUTURE_DAY_PATTERN.search(question)
    if TIME_LEFT_PATTERN.search(question) and is_today:
        return [make_time_left_tool(now)], [*dict.fromkeys(HOURS_PARAGRAPH[name] for name in palaces), CLOSED_DAY_PARAGRAPH]
    return [], []


def palace_paragraphs(numbers):
    """고궁 안내 문서에서 번호가 맞는 문단을 돌려줍니다."""
    return [
        chunk for chunk in guide_chunks()
        if chunk.metadata["guide"] == "palace" and chunk.metadata["paragraph"] in numbers
    ]


def check_total(answer, question, records):
    """요금 답에서 도구가 돌려주지 않은 금액을 빼고, 총 금액이 빠졌으면 코드가 앞에 붙입니다."""
    answer = remove_unknown_amounts(answer, f"{question}\n{records}").replace(NO_SUM_MESSAGE, "").strip()
    if records[-1]["도구"] != "calculate_palace_fee":
        return answer
    total = records[-1]["결과"][-1]["값"]
    if "무료" in answer and any("알 수 없음" in row["풀이"] for row in records[-1]["결과"]):
        return f"모두 {total}이에요. {records[-1]['참고']}"  # 요금을 모르는 어린아이를 무료라고 답하기도 합니다
    return answer if total in answer else f"모두 {total}이에요. {answer}".strip()


def tool_answer(question, now=None, note=""):
    """도구로 계산할 질문이면 (답, 근거 문단, 도구 기록)을 돌려줍니다. 모델이 도구를 부르지 않으면 (None, [], [])입니다.

    note는 다른 답이 맡은 내용을 말하지 않게 하는 말입니다.
    """
    now = (now or datetime.now(ZoneInfo("Asia/Seoul"))).replace(tzinfo=None)
    tools, numbers = guide_tools(question, now)
    if not tools:
        return None, [], []
    model = ChatUpstage(
        model=MODEL,
        temperature=0,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    answer, records = answer_with_tools(model, [
        SystemMessage(content=GUIDE_TOOL_PROMPT),
        HumanMessage(content=f"{_day_text(question, now)}\n\n질문: {question}{note}"),
    ], tools)
    if not records or not answer.strip():
        return None, [], []
    return check_total(answer, question, records), palace_paragraphs(numbers), records


def calculated_answer(question):
    """코드로 정해지는 요금 질문이면 (답, 근거 문단)을, 아니면 (None, [])를 돌려줍니다."""
    answer, numbers = total_fee_answer(question) or (free_entry_answer(question), [FREE_ENTRY_PARAGRAPH])
    if not answer:
        return None, []
    return answer, palace_paragraphs(numbers)


def rewrite_query(question, query):
    """답을 찾지 못한 검색 문장을 안내 문서의 말로 바꿉니다. 다룬 주제가 없으면 빈 글을 돌려줍니다."""
    topics = "\n".join(f"- {chunk.page_content.split('다.')[0]}다." for chunk in guide_chunks())
    model = ChatUpstage(
        model=MODEL,
        temperature=0,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    result = model.with_structured_output(GuideRewrite).invoke([
        SystemMessage(content=REWRITE_SYSTEM_PROMPT),
        HumanMessage(content=f"문서의 주제:\n{topics}\n\n사용자 질문: {question}\n답을 찾지 못한 검색 문장: {query}"),
    ])
    return result.query.strip() if result and result.has_topic else ""


def checked_date(guide_id, paragraph):
    """문단을 공식 누리집에서 확인한 날입니다. 따로 적지 않은 문단은 문서의 날짜를 씁니다."""
    guide = GUIDES[guide_id]
    return guide.get("checked_paragraphs", {}).get(paragraph, guide["checked"])


def evidence_cards(documents):
    """근거 문단을 화면에 보여 줄 목록으로 바꿉니다."""
    return [
        {
            "문서": GUIDES[document.metadata["guide"]]["title"],
            "문단": document.metadata["paragraph"],
            "글": document.page_content,
            "출처": GUIDES[document.metadata["guide"]]["source"],
            "주소": GUIDES[document.metadata["guide"]]["url"],
            "확인한 날": checked_date(document.metadata["guide"], document.metadata["paragraph"]),
        }
        for document in documents
    ]

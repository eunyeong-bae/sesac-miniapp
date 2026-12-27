"""API 응답 모양입니다. 고치면 web/src/lib/types.ts도 함께 고칩니다."""
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

Level = Literal["여유", "보통", "약간 붐빔", "붐빔"]


class Schema(BaseModel):
    """Python에서는 snake_case, JSON에서는 camelCase로 씁니다."""
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Place(Schema):
    code: str
    name: str
    category: str


class PlacePoint(Place):
    """좌표가 있는 장소입니다. 화면이 내 위치에서 가장 가까운 곳의 이름을 찾을 때 씁니다."""
    lat: float
    lng: float


class Congestion(Schema):
    level: Level | None
    message: str | None
    population_max: int | None
    updated_at: str | None


class Weather(Schema):
    temperature: str | None
    precipitation: str | None
    falling: Literal["비", "눈"] | None  # 지금 내리는 것. 화면의 비·눈 효과에 씁니다
    rain_forecast: str | None  # "없음" 또는 "19~21시 비"
    fine_dust: str | None
    updated_at: str | None


class Recommendation(Schema):
    hour: int
    level: Level
    reason: str


class Visit(Schema):
    """고궁에만 있습니다. is_open이 False면 오늘은 더 들어갈 수 없습니다."""
    state: str
    is_open: bool
    notice: str


class ForecastHour(Schema):
    hour: int
    is_tomorrow: bool
    level: Level
    population_max: int
    is_recommended: bool


class Road(Schema):
    state: str
    speed: str
    message: str


class Station(Schema):
    name: str
    lines: list[str]
    elevators: list[str]


class ParkingLot(Schema):
    name: str
    address: str
    fee: str
    capacity: int | None


class Parking(Schema):
    count: int
    lots: list[ParkingLot]


class BikeSpot(Schema):
    name: str
    bikes: int


class Bikes(Schema):
    count: int
    total: int
    spots: list[BikeSpot]


class Event(Schema):
    title: str
    venue: str
    start: date
    end: date
    image: str | None
    url: str | None


class Access(Schema):
    road: Road | None
    subway: list[Station]
    parking: Parking | None
    bikes: Bikes | None


class PlaceDetail(Place, Access):
    zone_notice: str | None = None
    congestion: Congestion
    weather: Weather | None
    recommendation: Recommendation | None
    visit: Visit | None
    forecast: list[ForecastHour]
    events: list[Event]


class PlaceNow(Place):
    """홈 카드에 쓰는 지금 상황입니다. 불러오지 못한 장소는 level이 None입니다."""
    level: Level | None
    zone_notice: str | None = None
    good_now: bool  # 지금 여유롭고 비가 오지 않으며 들어갈 수 있습니다
    best_hour: int | None
    visit_state: str | None  # 관람 시간 제한이 있는 곳
    event_count: int


class CityEvent(Event):
    """서울시 문화행사입니다."""
    kind: Literal["전시", "공연", "축제", "교육·체험", "기타"]
    is_free: bool
    night_hours: str | None  # 저녁에 시작해 밤까지 하는 행사의 시간
    lat: float | None
    lng: float | None


# ---- 대화 ----

ShortText = Annotated[str, Field(max_length=200)]


class ChatMessage(Schema):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=2000)


class PickTask(Schema):
    """이름에 맞는 장소가 여럿일 때, 고른 뒤 이어서 할 일입니다. 화면은 그대로 돌려보냅니다."""
    action: Literal["check", "access", "compare", "distance"]
    places: list[ShortText] = Field(max_length=10)
    condition: ShortText = ""
    topics: list[Literal["도로", "지하철", "주차", "따릉이"]] = []
    question: ShortText
    chosen: dict[ShortText, ShortText] = Field(default={}, max_length=10)  # 말한 이름 → 고른 장소 코드


class ChatRequest(Schema):
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)  # 마지막이 이번 질문입니다
    known: list[ShortText] = Field(default=[], max_length=3)  # 앞에서 조회한 장소 코드
    task: PickTask | None = None


class Source(Schema):
    kind: Literal["live", "guide", "event"]
    label: str  # 답 끝에 붙는 짧은 이름
    publisher: str
    title: str
    text: str
    url: str


class PlaceCard(Place):
    zone_notice: str | None = None
    level: Level | None
    temperature: str | None
    rain_forecast: str | None
    fine_dust: str | None
    best_hour: int | None
    visit_state: str | None


class RankedPlace(PlaceCard):
    rank: int | None  # 순위가 없거나 지금 모두 들어갈 수 없으면 None
    note: str | None  # 지금 들어갈 수 없는 까닭이나 순위에 쓴 교통 상황
    comment: str


class AccessCard(Place, Access):
    topics: list[str]


class ChatOptions(Schema):
    name: str
    places: list[Place]
    task: PickTask


class ToolRow(Schema):
    name: str
    value: str  # 8,640원 또는 계산할 수 없음


class ToolUse(Schema):
    """모델이 부른 도구의 결과입니다. 도구 이름과 계산 과정은 Streamlit 앱에서만 보여 주므로 넘기지 않습니다."""
    title: str  # 주차 요금 계산
    condition: str  # 2시간 주차
    rows: list[ToolRow]
    note: str


class WikiLink(Schema):
    label: str
    url: str


class WikiSource(Schema):
    links: list[WikiLink]
    checked: str


class WikiDocument(Schema):
    filename: str
    sources: list[WikiSource]


class WikiUse(Schema):
    tool: Literal["read_wiki"]
    documents: list[WikiDocument]


class ChatReply(Schema):
    wiki: WikiUse | None = None
    text: str
    is_error: bool = False
    place: PlaceCard | None = None
    access: AccessCard | None = None
    ranking: list[RankedPlace] = []
    ranked_by: str | None = None
    events: list[CityEvent] = []
    event_total: int = 0
    options: ChatOptions | None = None
    tools: list[ToolUse] = []
    sources: list[Source] = []


class ChatResponse(Schema):
    replies: list[ChatReply]
    known: list[str]
    follow_ups: list[str]

/** api/schemas.py와 같은 모양입니다. 한쪽을 고치면 함께 고칩니다. */
export type Level = "여유" | "보통" | "약간 붐빔" | "붐빔";

/** 지금 내리는 것입니다. */
export type Falling = "비" | "눈";

export type Place = {
  code: string;
  name: string;
  category: string;
};

/** 전체 장소 목록에만 좌표가 있습니다. */
export type PlacePoint = Place & { lat: number; lng: number };

export type ForecastHour = {
  hour: number;
  isTomorrow: boolean;
  level: Level;
  populationMax: number;
  isRecommended: boolean;
};

export type PlaceEvent = {
  title: string;
  venue: string;
  start: string;
  end: string;
  image: string | null;
  url: string | null;
};

/** 가는 방법입니다. */
export type Access = {
  road: { state: string; speed: string; message: string } | null;
  subway: { name: string; lines: string[]; elevators: string[] }[];
  parking: {
    count: number;
    lots: { name: string; address: string; fee: string; capacity: number | null }[];
  } | null;
  bikes: { count: number; total: number; spots: { name: string; bikes: number }[] } | null;
};

export type PlaceDetail = Place & Access & {
  congestion: {
    level: Level | null;
    message: string | null;
    populationMax: number | null;
    updatedAt: string | null;
  };
  weather: {
    temperature: string | null;
    precipitation: string | null;
    falling: Falling | null;
    rainForecast: string | null;
    fineDust: string | null;
    updatedAt: string | null;
  } | null;
  zoneNotice?: string | null;
  recommendation: { hour: number; level: Level; reason: string } | null;
  visit: { state: string; isOpen: boolean; notice: string } | null;
  forecast: ForecastHour[];
  events: PlaceEvent[];
};

export type PlaceNow = Place & {
  level: Level | null;
  zoneNotice?: string | null;
  goodNow: boolean;
  bestHour: number | null;
  visitState: string | null;
  eventCount: number;
};

export type EventKind = "전시" | "공연" | "축제" | "교육·체험" | "기타";

export type CityEvent = PlaceEvent & {
  kind: EventKind;
  isFree: boolean;
  nightHours: string | null; // 저녁에 시작해 밤까지 하는 행사만 있습니다
  lat: number | null;
  lng: number | null;
};

export type Source = {
  kind: "live" | "guide" | "event";
  label: string;
  publisher: string;
  title: string;
  text: string;
  url: string;
};

export type PlaceCard = Place & {
  zoneNotice?: string | null;
  level: Level | null;
  temperature: string | null;
  rainForecast: string | null;
  fineDust: string | null;
  bestHour: number | null;
  visitState: string | null;
};

export type RankedPlace = PlaceCard & { rank: number | null; note: string | null; comment: string };

export type AccessTopic = "도로" | "지하철" | "주차" | "따릉이";

/** 장소를 고른 뒤 이어서 할 일입니다. chosen에 고른 장소만 더해 그대로 돌려보냅니다. */
export type PickTask = {
  action: "check" | "access" | "compare" | "distance";
  places: string[];
  condition: string;
  topics: AccessTopic[];
  question: string;
  chosen: Record<string, string>;
};

/** 답에 쓴 계산 결과입니다. */
export type ToolUse = {
  title: string;
  condition: string;
  rows: { name: string; value: string }[];
  note: string;
};

export type WikiUse = {
  tool: "read_wiki";
  documents: {
    filename: string;
    sources: { checked: string; links: { label: string; url: string }[] }[];
  }[];
};

export type ChatReply = {
  wiki?: WikiUse | null;
  text: string;
  isError: boolean;
  place: PlaceCard | null;
  access: (Place & Access & { topics: AccessTopic[] }) | null;
  ranking: RankedPlace[];
  rankedBy: string | null;
  events: CityEvent[];
  eventTotal: number;
  options: { name: string; places: Place[]; task: PickTask } | null;
  tools: ToolUse[];
  sources: Source[];
};

export type ChatRequest = {
  messages: { role: "user" | "assistant"; text: string }[];
  known: string[];
  task: PickTask | null;
};

export type ChatResponse = { replies: ChatReply[]; known: string[]; followUps: string[] };

/** 질문 횟수를 넘었을 때(429)의 응답입니다. api/main.py의 limit_reached와 같은 모양입니다. */
export type ChatLimit = { detail: string; canRetry: boolean };

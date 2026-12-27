import { eventPeriod, eventTitle, hourText, LEVELS } from "./format";
import { placeCover } from "./place-art";
import type { CityEvent, Level, Place, PlaceNow, PlacePoint } from "./types";

export type Point = { lat: number; lng: number };

export const CITY_HALL: Point = { lat: 37.5663, lng: 126.9779 };

export const TABS = [
  { id: "all", name: "전체" },
  { id: "park", name: "공원" },
  { id: "palace", name: "고궁" },
  { id: "museum", name: "박물관" },
  { id: "fest", name: "축제" },
  { id: "show", name: "공연·전시" },
] as const;

export type TabId = (typeof TABS)[number]["id"];

export const toTab = (value: string | null): TabId => TABS.find(({ id }) => id === value)?.id ?? "all";

export type Card = {
  key: string;
  image: string;
  fallback: string; // 그림이 열리지 않을 때 보여 줄 삽화
  title: string;
  badge: string;
  level: Level | null;
  lines: string[];
  zoneNotice?: string | null;
  href: string | null;
  isExternal: boolean;
};

export type Section = { id: string; title: string; note: string; cards: Card[] };

/** 직접 고른 인기 명소입니다. 서울시 데이터에는 인기 순위가 없습니다. */
const POPULAR = [
  "DDP(동대문디자인플라자)",
  "경복궁",
  "잠실롯데타워·석촌호수",
  "북촌한옥마을",
  "성수카페거리",
  "남산공원",
  "서울숲공원",
  "여의도한강공원",
  "명동 관광특구",
  "홍대 관광특구",
];
const ROW_LIMIT = 10;
const UPCOMING_DAYS = 30;
const BANNER_DAYS = 14;
const BANNER_LIMIT = 5;

/** "2026-12-25"에서 days일 뒤의 날짜입니다. */
function addDays(date: string, days: number) {
  const day = new Date(`${date}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

export function distanceKm(a: Point, b: Point) {
  const middle = ((a.lat + b.lat) / 2) * (Math.PI / 180);
  return 111.2 * Math.hypot(a.lat - b.lat, (a.lng - b.lng) * Math.cos(middle));
}

const NEARBY_KM = 2;

/** 이 위치와 가장 가까운 곳의 이름입니다. 2km 안에 아는 곳이 없으면 null입니다. "홍대입구역(2호선)", "창덕궁·종묘"처럼 긴 이름은 앞부분만 씁니다. */
export function nearbyName(here: Point, places: PlacePoint[]) {
  let nearest = { name: "서울시청", km: distanceKm(here, CITY_HALL) };
  for (const place of places) {
    const km = distanceKm(here, place);
    if (km < nearest.km) nearest = { name: place.name, km };
  }
  return nearest.km <= NEARBY_KM ? nearest.name.replace(/\(.*?\)|·.*/g, "") : null;
}

/** 0.34 → "300m", 1.26 → "1.3km" */
function distanceText(km: number) {
  if (km >= 0.95) return `${km.toFixed(1)}km`;
  return km < 0.1 ? "100m 안" : `${Math.round(km * 10) * 100}m`;
}

/** 판정은 API가 하고, 여기서는 문장으로만 바꿉니다. */
function placeLine({ goodNow, bestHour, visitState, level }: PlaceNow) {
  if (visitState === "쉬는 날") return "오늘은 쉬는 날이에요";
  if (visitState === "입장 마감") return "오늘 입장은 끝났어요";
  if (visitState === "곧 입장 마감") return "곧 입장을 마감해요";
  if (goodNow) return "지금 가도 여유로워요";
  if (bestHour !== null) return `${hourText(bestHour)}가 가장 좋아요`;
  return level ? "오늘은 추천할 시간이 없어요" : "실시간 정보를 받지 못했어요";
}

function placeCard(place: PlaceNow): Card {
  const cover = placeCover(place);
  return {
    key: place.code,
    image: cover.src,
    fallback: cover.fallback,
    title: place.name,
    badge: place.level ? `지금 ${place.level}` : "정보 없음",
    level: place.level,
    zoneNotice: place.zoneNotice,
    lines: [
      ...(place.zoneNotice && place.bestHour === null ? [] : [placeLine(place)]),
      place.zoneNotice ?? "",
      place.eventCount ? `행사 ${place.eventCount}개 진행 중` : "",
    ].filter(Boolean),
    href: `/places/${place.code}`,
    isExternal: false,
  };
}

const NO_POSTER = "/art/gallery.svg";

function eventCard(event: CityEvent, today: string, badge: string = event.kind): Card {
  return {
    key: `${event.title}${event.venue}`,
    image: event.image ?? NO_POSTER,
    fallback: NO_POSTER, // 서울시 서버에 포스터가 없는 행사도 있습니다
    title: eventTitle(event.title),
    badge,
    level: null,
    lines: [event.venue, `${event.isFree ? "무료, " : ""}${eventPeriod(event, today)}`],
    href: event.url,
    isExternal: true,
  };
}

const isOngoing = (event: CityEvent, today: string) => event.start <= today && event.end >= today;

/** 홈에 쓰는 행사만 남깁니다. 신청을 받는 강좌가 많은 교육·체험은 대화에서 찾을 수 있습니다. */
export function homeEvents(events: CityEvent[], today: string) {
  const until = addDays(today, UPCOMING_DAYS);
  return events
    .filter((event) => event.kind !== "교육·체험" && event.end >= today && event.start <= until)
    .sort((a, b) => Number(a.start > today) - Number(b.start > today) || a.end.localeCompare(b.end));
}

/** 곧 시작하는 축제를 먼저, 그다음에 가장 최근에 시작한 축제를 보여 줍니다. */
export function bannerEvents(events: CityEvent[], today: string) {
  const until = addDays(today, BANNER_DAYS);
  const festivals = events.filter((event) => event.kind === "축제" && event.start <= until);
  const upcoming = festivals.filter((event) => event.start > today).sort((a, b) => a.start.localeCompare(b.start));
  const ongoing = festivals.filter((event) => event.start <= today).sort((a, b) => b.start.localeCompare(a.start));
  return [...upcoming, ...ongoing].slice(0, BANNER_LIMIT);
}

export function homeSections({
  tab,
  places,
  events,
  today,
  here,
  hereName,
}: {
  tab: TabId;
  places: PlaceNow[];
  events: CityEvent[];
  today: string;
  here: Point;
  hereName: string;
}): Section[] {
  const isAll = tab === "all";
  const row = <T,>(items: T[]) => (isAll ? items.slice(0, ROW_LIMIT) : items);
  const calmFirst = (items: PlaceNow[]) => {
    const order = (level: Level | null) => (level ? LEVELS.indexOf(level) : LEVELS.length);
    return [...items].sort((a, b) => order(a.level) - order(b.level) || b.eventCount - a.eventCount);
  };
  const inCategory = (...names: string[]) => places.filter(({ category }) => names.includes(category));
  const ofKind = (...kinds: string[]) => events.filter(({ kind }) => kinds.includes(kind));

  const near = events
    .flatMap((event) =>
      event.lat !== null && event.lng !== null && isOngoing(event, today) && !event.venue.includes("온라인")
        ? [{ event, km: distanceKm(here, { lat: event.lat, lng: event.lng }) }]
        : [],
    )
    .sort((a, b) => a.km - b.km)
    .slice(0, ROW_LIMIT);
  const popular = POPULAR.flatMap((name) => places.find((place) => place.name === name) ?? []);
  const night = events.filter(({ nightHours }) => nightHours).sort((a, b) => a.end.localeCompare(b.end));
  const exhibitions = ofKind("전시").filter((event) => /박물관|미술관/.test(event.venue + event.title));

  const sections: (Section & { on: TabId[] })[] = [
    {
      id: "near",
      on: ["all"],
      title: "내 주변에서 지금 열려요",
      note: `${hereName}에서 가까운 순서예요`,
      cards: near.map(({ event, km }) => eventCard(event, today, distanceText(km))),
    },
    { id: "popular", on: ["all"], title: "서울 인기 명소", note: "점 색이 진할수록 붐벼요", cards: popular.map(placeCard) },
    {
      id: "night",
      on: ["all"],
      title: "밤에 열려요",
      note: "곧 끝나는 행사부터 보여 드려요",
      cards: night.map((event) => ({
        ...eventCard(event, today),
        lines: [event.venue, eventPeriod(event, today), event.nightHours ?? ""],
      })),
    },
    {
      id: "park",
      on: ["all", "park"],
      title: "공원",
      note: "한산한 곳부터 보여 드려요",
      cards: row(calmFirst(inCategory("공원"))).map(placeCard),
    },
    {
      id: "palace",
      on: ["all", "palace"],
      title: "고궁과 한옥",
      note: "쉬는 날과 입장 마감까지 확인했어요",
      cards: inCategory("고궁·역사").map(placeCard),
    },
    {
      id: "museum",
      on: ["all", "museum"],
      title: "박물관과 미술관",
      note: "곧 끝나는 전시부터 보여 드려요",
      cards: row([...inCategory("박물관").map(placeCard), ...exhibitions.map((event) => eventCard(event, today))]),
    },
    {
      id: "street",
      on: ["all"],
      title: "거리와 시장",
      note: "한산한 곳부터 보여 드려요",
      cards: row(calmFirst(inCategory("거리·시장"))).map(placeCard),
    },
    {
      id: "fest",
      on: ["fest"],
      title: "축제와 행사",
      note: "한 달 안에 열리는 축제예요",
      cards: ofKind("축제", "기타").map((event) => eventCard(event, today)),
    },
    { id: "show", on: ["show"], title: "공연", note: "곧 끝나는 공연부터 보여 드려요", cards: ofKind("공연").map((event) => eventCard(event, today)) },
    { id: "exhibition", on: ["show"], title: "전시", note: "곧 끝나는 전시부터 보여 드려요", cards: ofKind("전시").map((event) => eventCard(event, today)) },
  ];
  return sections.filter(({ on, cards }) => on.includes(tab) && cards.length > 0);
}

export type MapPlace = { card: Card; point: Point };

/** 장소가 있는 분류만 지도로 볼 수 있습니다. null이면 모든 장소입니다. */
const MAP_CATEGORY: Partial<Record<TabId, string | null>> = { all: null, park: "공원", palace: "고궁·역사", museum: "박물관" };

export const canMap = (tab: TabId) => tab in MAP_CATEGORY;

/** 지도에 올릴 장소입니다. 좌표는 전체 목록에만 있어 합칩니다. */
export function mapPlaces(tab: TabId, places: PlacePoint[], placesNow: PlaceNow[]): MapPlace[] {
  const category = MAP_CATEGORY[tab];
  const points = new Map(places.map(({ code, lat, lng }) => [code, { lat, lng }]));
  return placesNow
    .filter((place) => !category || place.category === category)
    .flatMap((place) => {
      const point = points.get(place.code);
      return point ? [{ card: placeCard(place), point }] : [];
    });
}

/** 띄어쓰기와 가운뎃점, 대소문자를 빼고 비교합니다. */
const plain = (text: string) => text.toLowerCase().replace(/[\s·()]/g, "");

/** 낱말이 모두 들어 있는 것만 남깁니다. "한강 축제"는 한강에서 열리는 축제를 찾습니다. */
function search<T>(items: T[], query: string, text: (item: T) => string) {
  const words = query.split(/\s+/).map(plain).filter(Boolean);
  return words.length ? items.filter((item) => words.every((word) => plain(text(item)).includes(word))) : [];
}

/** 이름이 찾는 말로 시작하는 장소부터 보여 줍니다. */
export function searchPlaces(places: Place[], query: string) {
  const isNotStart = ({ name }: Place) => Number(!plain(name).startsWith(plain(query)));
  return search(places, query, ({ name, category }) => name + category).sort((a, b) => isNotStart(a) - isNotStart(b));
}

type SearchData = { query: string; places: Place[]; placesNow: PlaceNow[]; events: CityEvent[]; today: string };

/** 검색 결과입니다. 홈에 없는 교육·체험과 한참 뒤의 행사도 찾습니다. */
export function searchSections({ query, places, placesNow, events, today }: SearchData): Section[] {
  const foundPlaces = searchPlaces(places, query).map((place): Card => {
    const now = placesNow.find(({ code }) => code === place.code);
    if (now) return placeCard(now);
    // 역 주변은 홈에서 혼잡도를 받지 않으므로 분류만 보여 줍니다.
    const lines = ["눌러서 지금 혼잡도 보기"];
    const cover = placeCover(place);
    return { key: place.code, image: cover.src, fallback: cover.fallback, title: place.name, badge: place.category, level: null, lines, href: `/places/${place.code}`, isExternal: false };
  });
  const foundEvents = search(events, query, ({ title, venue, kind }) => title + venue + kind)
    .filter(({ end }) => end >= today)
    .sort((a, b) => Number(a.start > today) - Number(b.start > today) || a.end.localeCompare(b.end))
    .map((event) => eventCard(event, today));
  return [
    { id: "found-places", title: "장소", note: `${foundPlaces.length}곳`, cards: foundPlaces },
    { id: "found-events", title: "행사", note: `${foundEvents.length}개`, cards: foundEvents },
  ].filter(({ cards }) => cards.length > 0);
}

/** 배너에 쓸 그림입니다. 어울리는 삽화가 없으면 행사 포스터를 씁니다. */
export function bannerImage(event: CityEvent) {
  const text = event.title + event.venue;
  const art = [
    ["보신각", "bell"],
    ["DDP", "ddp-night"],
    ["한강", "hangang-fest"],
    ["식물원", "poinsettia"],
  ].find(([word]) => text.includes(word));
  return art ? { src: `/art/${art[1]}.svg`, isPoster: false } : { src: event.image ?? "/art/city.svg", isPoster: event.image !== null };
}

import photos from "./place-photos.json";
import type { Place } from "./types";

const PHOTO_HOST = "https://tong.visitkorea.or.kr/";
const PHOTOS: Record<string, string[]> = photos;

/** 사진이 없거나 열리지 않을 때 쓰는 삽화입니다. 앞에 있는 이름부터 맞춰 봅니다. */
const ART_BY_NAME: [string, string[]][] = [
  ["DDP", ["ddp", "ddp-stairs", "ddp-plaza", "gallery", "ddp-night"]],
  ["덕수궁길", ["jeongdong"]],
  ["덕수궁", ["deoksu"]],
  ["경복궁", ["palace"]],
  ["창덕궁", ["palace2"]],
  ["보신각", ["bell"]],
  ["국립중앙박물관", ["museum"]],
  ["남산", ["tower"]],
  ["석촌호수", ["jamsil"]],
  ["성수", ["seongsu"]],
  ["올림픽공원", ["lonetree"]],
  ["서울식물원", ["botanic"]],
  ["한강공원", ["hangang"]],
];

const ART_BY_CATEGORY: Record<string, string> = {
  공원: "forest",
  "고궁·역사": "hanok",
  "거리·시장": "seongsu",
};

export function placeArt(place: Pick<Place, "name" | "category">) {
  const names = ART_BY_NAME.find(([name]) => place.name.includes(name))?.[1] ?? [ART_BY_CATEGORY[place.category] ?? "city"];
  return names.map((name) => `/art/${name}.svg`);
}

/** 한국관광공사 사진입니다. 앞의 것이 대표 사진이고, 사진이 없는 장소는 빈 배열입니다. */
export const placePhotos = ({ code }: Pick<Place, "code">) => (PHOTOS[code] ?? []).map((path) => PHOTO_HOST + path);

export const isPlacePhoto = (src: string) => src.startsWith(PHOTO_HOST);

/** 카드에 넣을 대표 그림입니다. 사진이 없으면 삽화를 씁니다. */
export function placeCover(place: Pick<Place, "code" | "name" | "category">) {
  const fallback = placeArt(place)[0];
  return { src: placePhotos(place)[0] ?? fallback, fallback };
}

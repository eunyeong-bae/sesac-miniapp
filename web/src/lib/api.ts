import { cacheLife } from "next/cache";
import type { CityEvent, PlaceDetail, PlaceNow, PlacePoint } from "./types";

const API_URL = process.env.API_URL || "http://127.0.0.1:8000";

async function request(path: string) {
  const response = await fetch(`${API_URL}${path}`, { signal: AbortSignal.timeout(25_000) });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`API가 ${response.status}로 응답했습니다: ${path}`);
  return response.json();
}

export async function getPlaces(): Promise<PlacePoint[]> {
  "use cache";
  cacheLife("hours");
  return (await request("/places")) ?? [];
}

/** 실시간 데이터라 1분마다 새로 받고, 5분이 지난 값은 보여 주지 않습니다. 없는 장소면 null입니다. */
export async function getPlace(code: string): Promise<PlaceDetail | null> {
  "use cache";
  cacheLife({ stale: 60, revalidate: 60, expire: 300 });
  return request(`/places/${encodeURIComponent(code)}`);
}

/** 홈 카드에 쓰는 지금 상황입니다. 5분마다 새로 받습니다. */
export async function getPlacesNow(): Promise<PlaceNow[]> {
  "use cache";
  cacheLife({ stale: 60, revalidate: 300, expire: 900 });
  return (await request("/places/now")) ?? [];
}

/** 끝나지 않은 문화행사입니다. API가 6시간 동안 기억하므로 여기서는 한 시간마다 확인합니다. */
export async function getEvents(): Promise<CityEvent[]> {
  "use cache";
  cacheLife("hours");
  return (await request("/events")) ?? [];
}

/** body는 ChatRequest를 JSON으로 바꾼 글입니다. address는 한 사람의 질문 횟수를 세는 데만 씁니다. */
export function postChat(body: string, address: string) {
  return fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-chat-secret": process.env.CHAT_PROXY_SECRET ?? "", // API 서버가 이 화면에서 온 질문인지 확인합니다
      "x-client-address": address,
    },
    body,
    signal: AbortSignal.timeout(55_000),
  });
}

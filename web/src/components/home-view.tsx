"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { ask, setDraft, useChat } from "@/lib/chat-store";
import {
  bannerEvents,
  canMap,
  CITY_HALL,
  distanceKm,
  homeEvents,
  homeSections,
  nearbyName,
  searchSections,
  toTab,
  type Point,
  type TabId,
} from "@/lib/home";
import { isPlacePhoto } from "@/lib/place-art";
import type { CityEvent, PlaceNow, PlacePoint } from "@/lib/types";
import { CardSection } from "./card-section";
import { CategoryNav } from "./category-nav";
import { EventBanner } from "./event-banner";
import { HomeMap } from "./home-map";
import { HomeSearch } from "./home-search";
import { CheckIcon, ListIcon, MapIcon, PinIcon } from "./icons";
import { PhotoCredit } from "./photo-credit";
import { SiteHeader } from "./site-header";

const SEOUL_RADIUS_KM = 25;

type Location = { point: Point; isMine: boolean; message: string; isFinding: boolean };

const DEFAULT_LOCATION: Location = { point: CITY_HALL, isMine: false, message: "", isFinding: false };

/** 내 위치입니다. 거리는 브라우저 안에서만 계산하고 서버로 보내지 않습니다. */
function useMyLocation(places: PlacePoint[]) {
  const [location, setLocation] = useState(DEFAULT_LOCATION);
  const stay = (message: string) => setLocation({ ...DEFAULT_LOCATION, message });

  function find() {
    if (!("geolocation" in navigator)) return stay("이 브라우저에서는 위치를 확인할 수 없어요.");
    setLocation((value) => ({ ...value, isFinding: true, message: "" }));
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        const point = { lat: coords.latitude, lng: coords.longitude };
        if (distanceKm(point, CITY_HALL) > SEOUL_RADIUS_KM) {
          return stay("지금 서울 밖에 있어서 서울시청을 기준으로 보여 드려요.");
        }
        const near = nearbyName(point, places);
        setLocation({
          point,
          isMine: true,
          message: `내 위치${near ? `(${near} 근처)` : ""}를 적용했어요.`,
          isFinding: false,
        });
      },
      (error) =>
        stay(
          error.code === error.PERMISSION_DENIED
            ? "위치 권한이 꺼져 있어 서울시청을 기준으로 보여 드려요."
            : "위치를 찾지 못해 서울시청을 기준으로 보여 드려요.",
        ),
      { maximumAge: 300_000, timeout: 10_000 },
    );
  }

  const area = location.isMine ? nearbyName(location.point, places) : "서울시청";
  return { ...location, area: area ?? "내 위치", find };
}

/** 찾는 것이 없을 때만 대화를 권합니다. */
function NoResult({ query }: { query: string }) {
  const router = useRouter();
  const { isPending } = useChat();
  return (
    <div className="py-12 text-center">
      <p className="text-lg font-bold">맞는 장소나 행사를 찾지 못했어요</p>
      <p className="mt-1.5 text-sub">낱말을 줄여서 다시 찾거나, 궁금한 것이라면 대화로 물어보세요.</p>
      <button
        type="button"
        onClick={() => {
          if (isPending) setDraft(query); // 앞 질문의 답을 기다리는 중이면 입력칸에 적어 둡니다.
          else void ask(query);
          router.push("/chat");
        }}
        className="mt-6 min-h-12 rounded-full bg-gold-300 px-7 font-bold hover:bg-gold-200"
      >
        대화로 물어보기
      </button>
    </div>
  );
}

/** 홈의 주소입니다. 지도로 보던 중이면 분류를 바꿔도 지도로 보여 줍니다. */
function homeUrl(tab: TabId, isMap: boolean, picked: string | null = null) {
  const params = new URLSearchParams();
  if (tab !== "all") params.set("tab", tab);
  if (isMap) params.set("view", "map");
  if (isMap && picked) params.set("place", picked);
  return params.size ? `/?${params}` : "/";
}

type Props = {
  places: PlacePoint[];
  placesNow: PlaceNow[] | null; // null이면 불러오지 못한 것입니다
  events: CityEvent[] | null;
  today: string;
};

export function HomeView({ places, placesNow, events, today }: Props) {
  const params = useSearchParams();
  const tab = toTab(params.get("tab"));
  const query = (params.get("q") ?? "").trim();
  const location = useMyLocation(places);
  const shownEvents = homeEvents(events ?? [], today);
  const sections = query
    ? searchSections({ query, places, placesNow: placesNow ?? [], events: events ?? [], today })
    : homeSections({
        tab,
        places: placesNow ?? [],
        events: shownEvents,
        today,
        here: location.point,
        hereName: location.isMine ? "내 위치" : "서울시청",
      });
  const hasMap = !query && placesNow !== null && canMap(tab);
  const wantsMap = params.get("view") === "map";
  const isMap = hasMap && wantsMap;
  const pick = (code: string | null) => window.history.replaceState(null, "", homeUrl(tab, true, code));
  const levels = new Map((placesNow ?? []).map(({ code, level }) => [code, level]));
  const missing = [placesNow ? "" : "실시간 혼잡도", events ? "" : "문화행사"].filter(Boolean).join("와 ");

  return (
    <>
      <SiteHeader
        action={
          <button
            type="button"
            onClick={() => {
              location.find();
              if (isMap) pick(null); // 내 위치로 옮기면 앞에서 고른 장소는 화면에 없을 수 있습니다
            }}
            disabled={location.isFinding}
            aria-label={`${location.area} 근처. ${location.isMine ? "내 위치 다시 찾기" : "내 위치로 바꾸기"}`}
            className={`flex min-h-11 max-w-[calc(100vw-210px)] items-center gap-1.5 rounded-full px-3 text-sm sm:max-w-none sm:gap-2 sm:px-4 sm:text-[15px] ${location.isMine ? "bg-gold-300 font-bold hover:bg-gold-200" : "bg-gold-100 font-medium hover:bg-gold-200"}`}
          >
            {location.isMine && !location.isFinding ? (
              <CheckIcon className="size-4 flex-none sm:size-[18px]" />
            ) : (
              <PinIcon className="size-4 flex-none sm:size-[18px] text-gold-800" />
            )}
            <span className="truncate">
              {location.isFinding ? "위치 찾는 중" : location.area}
              {!location.isFinding && <span className={location.isMine ? "max-sm:hidden" : ""}> 근처</span>}
            </span>
          </button>
        }
      >
        <CategoryNav
          current={query ? undefined : tab}
          onPick={(next) => window.history.pushState(null, "", homeUrl(next, wantsMap))}
        />
        <HomeSearch key={query} places={places} levels={levels} current={query} />
        <p role="status" className="mx-auto max-w-[760px] text-center text-[15px] text-sub">
          {location.message}
        </p>
      </SiteHeader>
      <main>
        {!query && <h1 className="sr-only">지금 가기 좋은 서울 나들이</h1>}
        {!query && !isMap && tab === "all" && <EventBanner events={bannerEvents(shownEvents, today)} today={today} />}
        <div className="mx-auto flex max-w-[1200px] flex-col gap-14 px-5 pt-9 pb-16">
          {query && (
            <div className="flex flex-wrap items-center justify-between gap-x-5 gap-y-1">
              <h1 className="text-[27px] leading-tight font-bold tracking-tight break-all sm:text-4xl">“{query}” 검색 결과</h1>
              <button
                type="button"
                onClick={() => window.history.pushState(null, "", "/")}
                className="min-h-11 rounded-full bg-gold-50 px-[18px] text-[15px] font-medium hover:bg-gold-100"
              >
                검색 지우기
              </button>
            </div>
          )}
          {missing && (
            <p role="alert" className="rounded-3xl bg-gold-50 px-6 py-5">
              {missing} 정보를 불러오지 못했어요. 조금 뒤 새로고침해 주세요.
            </p>
          )}
          {isMap ? (
            <HomeMap
              tab={tab}
              places={places}
              placesNow={placesNow}
              here={location.isMine ? location.point : null}
              picked={params.get("place")}
              onPick={pick}
            />
          ) : (
            sections.map((section) => (
              <CardSection key={`${query}-${tab}-${section.id}`} section={section} isRow={!query && tab === "all"} />
            ))
          )}
          {!sections.length && query && <NoResult query={query} />}
          {!sections.length && !query && !missing && <p className="py-16 text-center text-sub">지금 보여 드릴 소식이 없어요.</p>}
          {sections.some(({ cards }) => cards.some(({ image }) => isPlacePhoto(image))) && <PhotoCredit />}
        </div>
        {hasMap && (
          <button
            type="button"
            onClick={() => {
              window.history.pushState(null, "", homeUrl(tab, !isMap));
              window.scrollTo({ top: 0, behavior: "instant" });
            }}
            className="sticky bottom-[max(26px,env(safe-area-inset-bottom))] z-20 mx-auto mb-6 flex min-h-12 w-fit items-center gap-2 rounded-full bg-ink px-5 font-bold text-white shadow-pop hover:bg-gold-900"
          >
            {isMap ? <ListIcon className="size-5" /> : <MapIcon className="size-5" />}
            {isMap ? "목록으로 보기" : "지도로 보기"}
          </button>
        )}
      </main>
    </>
  );
}

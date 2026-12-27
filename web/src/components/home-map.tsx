"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { LEVEL_COLOR, LEVELS } from "@/lib/format";
import { CITY_HALL, mapPlaces, type MapPlace, type Point, type TabId } from "@/lib/home";
import { kakaoMaps, toLatLng, type KakaoMap } from "@/lib/kakao-map";
import type { PlaceNow, PlacePoint } from "@/lib/types";
import { CloseIcon } from "./icons";
import { MapPin, useKakaoMap, ZoomButtons } from "./kakao-map";
import { Art } from "./season";

const START_LEVEL = 8;
const CLOSE_LEVEL = 6; // 한 곳이나 내 위치를 볼 때
const NAME_LEVEL = 6; // 이만큼 가까워지면 핀에 이름도 보여 줍니다

/** 지금 확대한 정도입니다. 숫자가 작을수록 가깝습니다. */
function useZoomLevel(map: KakaoMap | null) {
  const [level, setLevel] = useState(START_LEVEL);
  useEffect(() => {
    if (!map) return;
    const update = () => setLevel(map.getLevel());
    const { event } = kakaoMaps();
    event.addListener(map, "zoom_changed", update);
    return () => event.removeListener(map, "zoom_changed", update);
  }, [map]);
  return level;
}

function PlacePin({ item, isPicked, hasName, onPick }: { item: MapPlace; isPicked: boolean; hasName: boolean; onPick: () => void }) {
  const { title, level, badge } = item.card;
  return (
    <button
      type="button"
      onClick={onPick}
      aria-pressed={isPicked}
      aria-label={`${title}, ${badge}`}
      className="group grid min-h-8 min-w-8 place-items-center"
    >
      <span
        className={`flex items-center gap-1.5 rounded-full border-2 text-sm leading-tight whitespace-nowrap shadow-field ${
          isPicked ? "border-ink bg-ink font-bold text-white" : "border-white bg-white font-medium group-hover:border-ink"
        } ${isPicked || hasName ? "py-1 pr-2.5 pl-1.5" : ""}`}
      >
        <span aria-hidden="true" className={`size-4 rounded-full ${level ? LEVEL_COLOR[level] : "bg-line"}`} />
        {(isPicked || hasName) && title}
      </span>
    </button>
  );
}

function PickedCard({ card, onClose }: { card: MapPlace["card"]; onClose: () => void }) {
  return (
    <div className="absolute inset-x-3 top-3 z-2 rounded-3xl bg-white shadow-pop transition-[opacity,translate] duration-200 ease-out sm:top-4 sm:right-auto sm:left-4 sm:w-[380px] starting:opacity-0 motion-safe:starting:-translate-y-2">
      <Link href={card.href ?? "/"} className="group flex items-center gap-4 rounded-3xl p-3 pr-14">
        <Art
          src={card.image}
          fallback={card.fallback}
          alt=""
          width={192}
          height={192}
          sizes="96px"
          className="size-24 flex-none rounded-2xl bg-gold-100 object-cover"
        />
        <span className="min-w-0">
          <strong className="line-clamp-2 text-[17px] leading-snug tracking-tight group-hover:underline">{card.title}</strong>
          <span className="mt-1 flex items-center gap-1.5 text-[15px] font-medium">
            {card.level && <span aria-hidden="true" className={`size-[11px] rounded-full ${LEVEL_COLOR[card.level]}`} />}
            {card.badge}
          </span>
          <span className="mt-0.5 block text-[15px] text-sub">{card.lines[0]}</span>
          {card.zoneNotice && card.lines[0] !== card.zoneNotice && <span className="text-sm text-sub">{card.zoneNotice}</span>}
        </span>
      </Link>
      <button
        type="button"
        onClick={onClose}
        aria-label="장소 카드 닫기"
        className="absolute top-1.5 right-1.5 grid size-11 place-items-center rounded-full hover:bg-gold-50"
      >
        <CloseIcon className="size-5" />
      </button>
    </div>
  );
}

type Props = {
  tab: TabId;
  places: PlacePoint[];
  placesNow: PlaceNow[];
  here: Point | null; // 내 위치를 적용했을 때만 있습니다
  picked: string | null;
  onPick: (code: string | null) => void;
};

/** 장소를 혼잡도 색 핀으로 보여 줍니다. 핀을 누르면 장소 카드가 나옵니다. */
export function HomeMap({ tab, places, placesNow, here, picked, onPick }: Props) {
  const items = useMemo(() => mapPlaces(tab, places, placesNow), [tab, places, placesNow]);
  const { box, map, isFailed } = useKakaoMap({ center: CITY_HALL, level: START_LEVEL });
  const level = useZoomLevel(map);
  const pickedItem = items.find(({ card }) => card.key === picked);
  const restored = useRef(pickedItem?.point); // 장소를 보고 돌아왔을 때 그 자리부터 보여 줍니다

  useEffect(() => {
    if (!map) return;
    const near = restored.current ?? here;
    restored.current = undefined;
    if (near) {
      map.setLevel(CLOSE_LEVEL);
      map.setCenter(toLatLng(near));
      return;
    }
    const bounds = new (kakaoMaps().LatLngBounds)();
    for (const { point } of items) bounds.extend(toLatLng(point));
    map.setBounds(bounds, 40, 40, 40, 40);
    // 모든 장소를 담으면 서울이 너무 작게 보여, 가운데를 한 단계 더 가까이 보여 줍니다.
    if (tab === "all") map.setLevel(map.getLevel() - 1);
  }, [map, tab, items, here]);

  function pick({ card, point }: MapPlace) {
    onPick(card.key);
    const isCalm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (isCalm) map?.setCenter(toLatLng(point));
    else map?.panTo(toLatLng(point));
  }

  if (isFailed) {
    return (
      <p role="alert" className="rounded-3xl bg-gold-50 px-6 py-5">
        지도를 불러오지 못했어요. 목록으로 보거나 조금 뒤 새로고침해 주세요.
      </p>
    );
  }

  return (
    <section aria-label="장소 지도" className="max-sm:-mx-5">
      <ul aria-label="핀 색의 뜻" className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-[15px] max-sm:px-5">
        {LEVELS.map((name) => (
          <li key={name} className="flex items-center gap-1.5">
            <span aria-hidden="true" className={`size-3 rounded-full ${LEVEL_COLOR[name]}`} />
            {name}
          </li>
        ))}
      </ul>
      <div className="relative isolate overflow-hidden sm:rounded-[28px]">
        <div ref={box} className="h-[max(420px,calc(100dvh-340px))] w-full bg-gold-50" />
        {map && <ZoomButtons map={map} className="top-1/2 -translate-y-1/2" />}
        {map && here && (
          <MapPin map={map} point={here} zIndex={2} isCentered>
            <span className="grid size-6 place-items-center rounded-full bg-ink/15">
              <span className="size-3.5 rounded-full border-2 border-white bg-ink" />
              <span className="sr-only">내 위치</span>
            </span>
          </MapPin>
        )}
        {map &&
          items.map((item) => {
            const isPicked = item === pickedItem;
            return (
              <MapPin key={item.card.key} map={map} point={item.point} zIndex={isPicked ? 3 : 1} isCentered>
                <PlacePin item={item} isPicked={isPicked} hasName={level <= NAME_LEVEL} onPick={() => pick(item)} />
              </MapPin>
            );
          })}
        {pickedItem && <PickedCard key={pickedItem.card.key} card={pickedItem.card} onClose={() => onPick(null)} />}
      </div>
    </section>
  );
}

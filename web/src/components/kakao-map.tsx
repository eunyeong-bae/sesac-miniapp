"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { Point } from "@/lib/home";
import { kakaoMaps, loadKakaoMaps, toLatLng, type KakaoMap } from "@/lib/kakao-map";
import { MinusIcon, PlusIcon } from "./icons";

type Options = { center: Point; level: number; scrollwheel?: boolean };

/** box에 지도를 그립니다. 화면에 가까워졌을 때만 불러와 하루 무료 횟수를 아낍니다. */
export function useKakaoMap({ center: { lat, lng }, level, scrollwheel = true }: Options) {
  const box = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<KakaoMap | null>(null);
  const [isFailed, setIsFailed] = useState(false);

  useEffect(() => {
    const element = box.current;
    if (!element) return;
    let isGone = false;

    async function draw(target: HTMLElement) {
      try {
        const maps = await loadKakaoMaps();
        if (isGone) return;
        setMap(new maps.Map(target, { center: new maps.LatLng(lat, lng), level, scrollwheel }));
      } catch (error) {
        console.error(error);
        if (!isGone) setIsFailed(true);
      }
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        observer.disconnect();
        void draw(element);
      },
      { rootMargin: "300px" },
    );
    observer.observe(element);
    return () => {
      isGone = true;
      observer.disconnect();
      element.replaceChildren(); // 화면을 옮겼다가 돌아오면 새로 그립니다
      setMap(null);
    };
  }, [lat, lng, level, scrollwheel]);

  useEffect(() => {
    const element = box.current;
    if (!map || !element) return;
    const observer = new ResizeObserver(() => map.relayout());
    observer.observe(element);
    return () => observer.disconnect();
  }, [map]);

  return { box, map, isFailed };
}

type PinProps = { map: KakaoMap; point: Point; zIndex?: number; isCentered?: boolean; children: React.ReactNode };

/** children을 지도 위의 이 자리에 올립니다. 아래 끝이 자리를 가리키고, isCentered면 가운데가 가리킵니다. */
export function MapPin({ map, point: { lat, lng }, zIndex = 1, isCentered = false, children }: PinProps) {
  const [element] = useState(() => document.createElement("div"));

  useEffect(() => {
    const overlay = new (kakaoMaps().CustomOverlay)({
      map,
      position: toLatLng({ lat, lng }),
      content: element,
      xAnchor: 0.5,
      yAnchor: isCentered ? 0.5 : 1,
      zIndex,
      clickable: true,
    });
    return () => overlay.setMap(null);
  }, [map, lat, lng, zIndex, isCentered, element]);

  return createPortal(children, element);
}

const ZOOM_BUTTON = "grid size-11 place-items-center bg-white hover:bg-gold-50 active:scale-100";

export function ZoomButtons({ map, className = "top-4" }: { map: KakaoMap; className?: string }) {
  const zoom = (step: 1 | -1) =>
    map.setLevel(map.getLevel() + step, { animate: !window.matchMedia("(prefers-reduced-motion: reduce)").matches });
  return (
    <div className={`absolute right-4 z-1 flex flex-col divide-y divide-line overflow-hidden rounded-2xl shadow-field ${className}`}>
      <button type="button" onClick={() => zoom(-1)} aria-label="지도 확대" className={ZOOM_BUTTON}>
        <PlusIcon className="size-5" />
      </button>
      <button type="button" onClick={() => zoom(1)} aria-label="지도 축소" className={ZOOM_BUTTON}>
        <MinusIcon className="size-5" />
      </button>
    </div>
  );
}

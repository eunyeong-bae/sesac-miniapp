"use client";

import type { PlacePoint } from "@/lib/types";
import { MapPin, useKakaoMap, ZoomButtons } from "./kakao-map";

/** 가는 방법에 넣는 작은 지도입니다. 불러오지 못하면 숨기고, 아래의 지도 링크를 씁니다. */
export function PlaceMap({ place }: { place: PlacePoint }) {
  const { box, map, isFailed } = useKakaoMap({ center: place, level: 5, scrollwheel: false });
  if (isFailed) return null;

  return (
    <div className="mt-4">
      <div className="relative isolate overflow-hidden rounded-[28px]">
        {/* 휴대폰에서는 카카오맵이 터치를 가로채 페이지가 내려가지 않으므로, 손가락이 지도를 지나가게 합니다. */}
        <div
          ref={box}
          role="group"
          aria-label={`${place.name} 주변 지도`}
          className="h-[260px] w-full bg-gold-50 sm:h-[340px] pointer-coarse:pointer-events-none"
        />
        {map && <ZoomButtons map={map} />}
        {map && (
          <MapPin map={map} point={place}>
            <span className="flex flex-col items-center">
              <span className="rounded-full bg-ink px-4 py-2 text-[15px] leading-tight font-bold text-white shadow-pop">{place.name}</span>
              <span className="h-2.5 w-0.5 bg-ink" />
              <span className="-mb-1 size-2 rounded-full bg-ink" />
            </span>
          </MapPin>
        )}
      </div>
      <p className="mt-2.5 text-[13px] text-sub">핀은 이 주변의 대략적인 위치예요. 입구는 아래 지도 앱에서 확인해 주세요.</p>
    </div>
  );
}

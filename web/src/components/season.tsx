"use client";

import Image, { type ImageProps } from "next/image";
import { createContext, useContext, useEffect, useState, useSyncExternalStore } from "react";
import { isPlacePhoto } from "@/lib/place-art";
import { isSeason, seasonColors, type Season } from "@/lib/season";

const SeasonContext = createContext<Season>("autumn");

// 주소에 ?season=spring처럼 적으면 그 계절로 미리 봅니다. 새로고침하기 전까지 화면을 옮겨도 유지됩니다.
const wanted = typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("season");
const preview = isSeason(wanted) ? wanted : null;
const subscribe = () => () => {};

export function SeasonProvider({ season, children }: { season: Season; children: React.ReactNode }) {
  useEffect(() => {
    if (!preview) return; // 오늘의 계절 색은 서버가 <html>에 넣어 둡니다
    for (const [name, value] of Object.entries(seasonColors(preview))) document.documentElement.style.setProperty(name, value);
  }, []);

  return <SeasonContext value={season}>{children}</SeasonContext>;
}

type ArtProps = Omit<ImageProps, "src" | "onError"> & { src: string; fallback?: string };

/** next/image와 같습니다. 삽화(/art/…)면 계절 색으로 칠한 그림을 보여 주고, 사진이 열리지 않으면 fallback을 보여 줍니다. */
export function Art({ src, alt, fallback, ...props }: ArtProps) {
  const today = useContext(SeasonContext);
  // 늦게 도착한 부분도 서버가 그린 그림으로 시작한 다음 미리보기 계절로 바뀌도록, 그림마다 확인합니다.
  const season = useSyncExternalStore(subscribe, () => preview ?? today, () => today);
  const [broken, setBroken] = useState<string | null>(null);
  const shown = fallback && broken === src ? fallback : src;
  return (
    <Image
      {...props}
      alt={alt}
      src={shown.replace(/^\/art\//, `/art/${season}/`)}
      unoptimized={shown.startsWith("http") && !isPlacePhoto(shown)} // 행사 포스터는 서버마다 주소가 달라 원본을 그대로 씁니다
      onError={() => setBroken(src)}
    />
  );
}

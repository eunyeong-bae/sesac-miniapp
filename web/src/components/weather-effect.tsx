"use client";

import { useState } from "react";
import type { Falling } from "@/lib/types";
import { Rainfall } from "./rain";
import { Snowfall } from "./snow";

const WEATHER = {
  비: { text: "지금 비가 내려요", Particles: Rainfall },
  눈: { text: "지금 눈이 내려요", Particles: Snowfall },
};

/** 지금 비나 눈이 오는 장소에서 화면 전체에 내리는 효과입니다. 글자를 가리지 않게 본문은 이 층보다 위(z-1)에 둡니다. */
export function WeatherEffect({ falling }: { falling: Falling }) {
  const [isOn, setIsOn] = useState(true);
  const { text, Particles } = WEATHER[falling];

  return (
    <>
      <p className="relative z-1 mt-1.5 flex flex-wrap items-center gap-x-2">
        <strong className="text-gold-800">{text}</strong>
        <button
          type="button"
          onClick={() => setIsOn(!isOn)}
          className="min-h-11 rounded-full px-3 text-[15px] text-sub hover:bg-gold-50 hover:text-ink motion-reduce:hidden"
        >
          {isOn ? "효과 끄기" : "효과 켜기"}
        </button>
      </p>
      {isOn && (
        <div aria-hidden="true" data-snow={falling === "눈" || undefined} className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
          <Particles />
        </div>
      )}
    </>
  );
}

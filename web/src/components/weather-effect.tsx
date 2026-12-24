"use client";

import { useState } from "react";
import type { Falling } from "@/lib/types";

/** 시드가 같으면 늘 같은 값을 냅니다. 서버와 브라우저가 같은 자리에 그려야 하므로 Math.random을 쓰지 않습니다. */
function seeded(seed: number) {
  let state = seed;
  return (min: number, max: number) => {
    state = (state * 48271) % 2147483647;
    return min + (state / 2147483647) * (max - min);
  };
}

const DROPS = 10;
const STREAKS = 14;

// 음수 지연은 화면을 열자마자 이미 내리고 있는 모습으로 보이게 합니다.
/** 가까운 물방울입니다. 저마다 다른 높이에 닿아 물결을 남깁니다. 먼 곳에서 떨어질수록 오래 걸려 빠르기는 같습니다. */
function makeDrops(): React.CSSProperties[] {
  const pick = seeded(20261210);
  return Array.from({ length: DROPS }, (_, index) => {
    const land = pick(45, 97);
    const cycle = ((land + 8) * 0.068) / 0.82; // globals.css에서 한 바퀴의 82%가 떨어지는 시간입니다
    return {
      left: `${(((index + pick(0.1, 0.9)) / DROPS) * 100).toFixed(2)}%`, // 한쪽에 몰리지 않게 나눠 둡니다
      top: `${land.toFixed(2)}%`,
      "--fall": `${(land + 8).toFixed(2)}vh`,
      "--size": pick(0.75, 1.15).toFixed(2),
      "--cycle": `${cycle.toFixed(2)}s`,
      "--delay": `-${pick(0, cycle).toFixed(2)}s`,
    } as React.CSSProperties;
  });
}

/** 멀리 내리는 가는 빗줄기입니다. 물방울보다 옅게 깔아 깊이를 더합니다. */
function makeStreaks(): React.CSSProperties[] {
  const pick = seeded(1225);
  return Array.from({ length: STREAKS }, (_, index) => {
    const cycle = pick(5, 6.5);
    return {
      left: `${(((index + pick(0, 1)) / STREAKS) * 100).toFixed(2)}%`,
      height: `${pick(26, 46).toFixed(0)}px`,
      "--cycle": `${cycle.toFixed(2)}s`,
      "--delay": `-${pick(0, cycle).toFixed(2)}s`,
    } as React.CSSProperties;
  });
}

function makeSnow(): React.CSSProperties[] {
  const pick = seeded(20261210);
  return Array.from({ length: 40 }, () => {
    const size = `${pick(6, 12).toFixed(0)}px`;
    return {
      left: `${pick(0, 100).toFixed(2)}%`,
      width: size,
      height: size,
      animationDelay: `-${pick(0, 16).toFixed(2)}s`,
      animationDuration: `${pick(9, 16).toFixed(2)}s`,
      "--flake-top": `${pick(4, 96).toFixed(2)}%`,
    } as React.CSSProperties;
  });
}

const DROP_STYLES = makeDrops();
const STREAK_STYLES = makeStreaks();
const FLAKE_STYLES = makeSnow();

function Rain() {
  return (
    <>
      {STREAK_STYLES.map((style, index) => (
        <span key={index} className="rain-streak" style={style} />
      ))}
      {DROP_STYLES.map((style, index) => (
        <span key={index} className="rain-spot" style={style}>
          <svg viewBox="0 0 12 22" className="rain-drop">
            <path d="M6 1C6.5 6 11 10.5 11 15.5A5 5.5 0 0 1 1 15.5C1 10.5 5.5 6 6 1Z" />
            <path d="M3.4 15.6A2.7 3 0 0 0 5.6 18.4" />
          </svg>
          <span className="rain-ripple" />
          <span className="rain-splash" />
        </span>
      ))}
    </>
  );
}

function Snow() {
  return FLAKE_STYLES.map((style, index) => <span key={index} className="snowflake" style={style} />);
}

const WEATHER = {
  비: { text: "지금 비가 내려요", Particles: Rain },
  눈: { text: "지금 눈이 내려요", Particles: Snow },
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
        <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
          <Particles />
        </div>
      )}
    </>
  );
}

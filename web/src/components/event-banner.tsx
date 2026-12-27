"use client";

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { eventPeriod, eventTitle } from "@/lib/format";
import { bannerImage } from "@/lib/home";
import type { CityEvent } from "@/lib/types";
import { NextIcon, PreviousIcon } from "./icons";
import { Art } from "./season";

const COLORS = ["bg-gold-300", "bg-gold-400", "bg-gold-600", "bg-gold-200", "bg-gold-400"];
const SECONDS = 5;
const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";

function subscribe(onChange: () => void) {
  const query = window.matchMedia(REDUCED_MOTION);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

const BUTTON = "grid size-11 place-items-center rounded-full bg-gold-50 hover:bg-gold-100";

/** 0번은 마지막 장, count+1번은 첫 장과 같습니다. */
const toReal = (position: number, count: number) => ((position - 1 + count) % count) + 1;

/** 축제 배너입니다. 5초마다 넘어가고, 마우스를 올리거나 포커스가 있으면 멈춥니다. */
export function EventBanner({ events, today }: { events: CityEvent[]; today: string }) {
  const [slide, setSlide] = useState({ position: 1, isInstant: false });
  const [isPlaying, setIsPlaying] = useState(true);
  const [isHeld, setIsHeld] = useState(false);
  const isCalm = useSyncExternalStore(subscribe, () => window.matchMedia(REDUCED_MOTION).matches, () => true);
  const count = events.length;
  const isMoving = isPlaying && !isHeld && !isCalm && count > 1;

  // 앞뒤에 하나씩 더 둔 장(0번, count+1번)에 있으면, 똑같이 생긴 진짜 장으로 소리 없이 옮깁니다.
  const settle = useCallback(() => {
    setSlide((value) => {
      const position = toReal(value.position, count);
      return position === value.position ? value : { position, isInstant: true };
    });
  }, [count]);

  const go = useCallback(
    (step: number) => {
      settle();
      // 자리를 옮긴 것이 화면에 그려진 다음에 넘겨야 이어서 움직입니다.
      requestAnimationFrame(() =>
        requestAnimationFrame(() => setSlide(({ position }) => ({ position: toReal(position, count) + step, isInstant: false }))),
      );
    },
    [count, settle],
  );

  useEffect(() => {
    if (!isMoving) return;
    // 다른 탭을 보는 동안에는 넘기지 않습니다. 쌓였다가 돌아왔을 때 한꺼번에 넘어가기 때문입니다.
    const timer = setInterval(() => {
      if (!document.hidden) go(1);
    }, SECONDS * 1000);
    return () => clearInterval(timer);
  }, [isMoving, go]);

  if (!count) return null;
  const index = toReal(slide.position, count) - 1;
  // 양 끝이 비어 보이지 않도록 마지막 장과 첫 장을 앞뒤에 하나씩 더 둡니다.
  const reel = count > 1 ? [events[count - 1], ...events, events[0]] : events;
  const offset = count > 1 ? 1 : 0;
  const current = count > 1 ? slide.position : 0;

  // 틀을 본문 너비(1200px)로 막아, 넓은 화면에서도 양옆 배너가 보이지 않게 합니다. 넘어갈 때는 양 끝 20px이 흐려집니다.
  return (
    <section
      aria-label="축제 소식"
      className="mx-auto max-w-[1200px] overflow-hidden pt-7 [--slide:min(1160px,calc(100%-40px))] min-[1200px]:mask-x-from-[calc(100%-20px)]"
      onPointerEnter={() => setIsHeld(true)}
      onPointerLeave={() => setIsHeld(false)}
      onFocus={() => setIsHeld(true)}
      onBlur={() => setIsHeld(false)}
    >
      <div
        className={`flex gap-5 ${slide.isInstant ? "" : "transition-transform duration-500 ease-out motion-reduce:transition-none"}`}
        style={{ transform: `translateX(calc((100% - var(--slide)) / 2 - ${current} * (var(--slide) + 20px)))` }}
        onTransitionEnd={(event) => event.target === event.currentTarget && settle()}
      >
        {reel.map((event, position) => {
          const image = bannerImage(event);
          const color = COLORS[(position - offset + count) % count % COLORS.length];
          return (
            <a
              key={position}
              href={event.url ?? undefined}
              target="_blank"
              rel="noreferrer"
              inert={position !== current}
              className={`flex w-(--slide) flex-none flex-wrap overflow-hidden rounded-[32px] -outline-offset-4 ${color}`}
            >
              <span className="flex min-w-0 flex-[1_1_300px] flex-col justify-center gap-3 p-[clamp(28px,4vw,56px)]">
                <strong className="line-clamp-3 text-balance text-[clamp(26px,3.3vw,42px)] leading-tight tracking-tight">
                  {eventTitle(event.title)}
                </strong>
                <span className="text-[17px] leading-relaxed">
                  <span className="line-clamp-2">{event.venue}</span>
                  {eventPeriod(event, today)}
                  {event.isFree && ", 무료"}
                </span>
              </span>
              <Art
                src={image.src}
                alt=""
                width={image.isPoster ? 1080 : 640}
                height={image.isPoster ? 1527 : 400}
                preload={position === offset}
                className="h-[clamp(210px,28vw,350px)] min-w-0 flex-[1_1_330px] rounded-l-full object-cover"
              />
            </a>
          );
        })}
      </div>
      {count > 1 && (
        <div className="mt-3.5 flex items-center justify-center gap-1.5 px-5">
          <button type="button" onClick={() => go(-1)} aria-label="이전 소식" className={BUTTON}>
            <PreviousIcon className="size-[18px]" />
          </button>
          <span className="min-w-14 text-center text-[15px] text-sub tabular-nums">
            <strong className="text-ink">{index + 1}</strong> / {count}
          </span>
          <button type="button" onClick={() => go(1)} aria-label="다음 소식" className={BUTTON}>
            <NextIcon className="size-[18px]" />
          </button>
          {!isCalm && (
            <button type="button" onClick={() => setIsPlaying(!isPlaying)} className="min-h-11 rounded-full px-3.5 text-[15px] hover:bg-gold-50">
              {isPlaying ? "자동 넘김 멈추기" : "자동으로 넘기기"}
            </button>
          )}
        </div>
      )}
    </section>
  );
}

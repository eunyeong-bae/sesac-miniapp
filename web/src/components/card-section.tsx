"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { LEVEL_COLOR } from "@/lib/format";
import type { Card, Section } from "@/lib/home";
import { NextIcon, PreviousIcon } from "./icons";
import { Art } from "./season";

const PAGE = 20;

function CardLink({ card }: { card: Card }) {
  const content = (
    <>
      <span className="relative block transition-[scale] duration-150 ease-out motion-safe:group-active:scale-[0.98]">
        <Art
          src={card.image}
          fallback={card.fallback}
          alt=""
          width={480}
          height={480}
          sizes="(min-width: 640px) 240px, 50vw"
          className="aspect-square w-full rounded-3xl bg-gold-100 object-cover outline -outline-offset-1 outline-ink/8"
        />
        <span className="absolute top-3 left-3 flex items-center gap-1.5 rounded-full bg-white px-3 py-1.5 text-sm leading-tight font-bold">
          {card.level && <span aria-hidden="true" className={`size-[11px] rounded-full ${LEVEL_COLOR[card.level]}`} />}
          {card.badge}
        </span>
      </span>
      <strong className="mt-3 line-clamp-2 text-[17px] leading-snug tracking-tight group-hover:underline">{card.title}</strong>
      <span className="mt-1 block text-[15px] leading-normal text-sub">
        {card.lines.map((line) => (
          <span key={line} className={line === card.zoneNotice ? "block" : "line-clamp-1"}>
            {line}
          </span>
        ))}
      </span>
    </>
  );
  const className = "group block rounded-3xl -outline-offset-3";
  if (!card.href) return <div className={className}>{content}</div>;
  return card.isExternal ? (
    <a href={card.href} target="_blank" rel="noreferrer" className={className}>
      {content}
    </a>
  ) : (
    <Link href={card.href} className={className}>
      {content}
    </Link>
  );
}

const RAIL_BUTTON =
  "grid size-10 place-items-center rounded-full bg-gold-50 hover:bg-gold-100 disabled:cursor-default disabled:bg-transparent disabled:text-line";

/** 옆으로 넘기는 줄이 양 끝에 닿았는지 알려 줍니다. */
function useRail(isRow: boolean) {
  const rail = useRef<HTMLUListElement>(null);
  const [edge, setEdge] = useState({ isStart: true, isEnd: true });

  useEffect(() => {
    const element = rail.current;
    if (!isRow || !element) return;
    const measure = () => {
      const isStart = element.scrollLeft <= 1;
      const isEnd = element.scrollLeft + element.clientWidth >= element.scrollWidth - 1;
      setEdge((value) => (value.isStart === isStart && value.isEnd === isEnd ? value : { isStart, isEnd }));
    };
    const observer = new ResizeObserver(measure); // 처음 한 번도 불립니다
    observer.observe(element);
    element.addEventListener("scroll", measure, { passive: true });
    return () => {
      observer.disconnect();
      element.removeEventListener("scroll", measure);
    };
  }, [isRow]);

  function slide(direction: 1 | -1) {
    const isCalm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const element = rail.current;
    element?.scrollBy({ left: direction * element.clientWidth * 0.8, behavior: isCalm ? "auto" : "smooth" });
  }

  return { rail, slide, ...edge };
}

/** 전체 탭에서는 옆으로 넘기는 한 줄로, 분류를 고르면 여러 줄로 보여 줍니다. */
export function CardSection({ section, isRow }: { section: Section; isRow: boolean }) {
  const [limit, setLimit] = useState(PAGE);
  const { rail, slide, isStart, isEnd } = useRail(isRow);
  const cards = section.cards.slice(0, limit);

  return (
    <section aria-labelledby={`section-${section.id}`}>
      <div className="flex min-h-10 flex-wrap items-center justify-between gap-x-5 gap-y-1">
        <h2 id={`section-${section.id}`} className="text-2xl leading-snug font-bold tracking-tight">
          {section.title}
        </h2>
        <div className="flex items-center gap-3">
          <p className="text-[15px] text-sub">{section.note}</p>
          {isRow && !(isStart && isEnd) && (
            // 터치 화면에서는 손으로 넘기므로 마우스를 쓸 때만 보여 줍니다.
            <div className="hidden gap-1 pointer-fine:flex">
              <button type="button" disabled={isStart} onClick={() => slide(-1)} aria-label={`${section.title} 앞으로`} className={RAIL_BUTTON}>
                <PreviousIcon className="size-4" />
              </button>
              <button type="button" disabled={isEnd} onClick={() => slide(1)} aria-label={`${section.title} 더 보기`} className={RAIL_BUTTON}>
                <NextIcon className="size-4" />
              </button>
            </div>
          )}
        </div>
      </div>
      <ul
        ref={rail}
        className={
          isRow
            ? "scrollbar-none -mx-5 mt-4 grid snap-x scroll-px-5 snap-proximity auto-cols-[minmax(196px,calc((100%-80px)/5))] grid-flow-col gap-5 overflow-x-auto px-5"
            : "mt-4 grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 lg:grid-cols-5"
        }
      >
        {cards.map((card) => (
          <li key={card.key} className="min-w-0 snap-start">
            <CardLink card={card} />
          </li>
        ))}
      </ul>
      {section.cards.length > limit && (
        <button
          type="button"
          onClick={() => setLimit(limit + PAGE)}
          className="mx-auto mt-8 block min-h-12 rounded-full bg-gold-100 px-7 font-medium hover:bg-gold-200"
        >
          {section.cards.length - limit}개 더 보기
        </button>
      )}
    </section>
  );
}

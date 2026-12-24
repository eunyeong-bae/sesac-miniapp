"use client";

import { useEffect, useRef } from "react";
import type { Source } from "@/lib/types";
import { CloseIcon } from "./icons";
import { Art } from "./season";

const ICON: Record<Source["kind"], string> = { live: "/art/i-all.svg", guide: "/art/i-palace.svg", event: "/art/i-show.svg" };

const PAGE =
  "starting:opacity-0 lg:starting:translate-y-2 max-lg:starting:translate-y-full max-lg:fixed max-lg:inset-x-0 max-lg:bottom-0 max-lg:z-30 max-lg:max-h-[72dvh] max-lg:rounded-t-[28px] lg:sticky lg:top-5 lg:max-h-[calc(100dvh-40px)] lg:w-[370px] lg:flex-none lg:rounded-[28px]";
const INSIDE = "absolute inset-x-0 bottom-0 z-10 max-h-[75%] rounded-t-[28px] starting:translate-y-full";

type Props = {
  sources: Source[];
  selected: Source | null;
  isInside?: boolean; // 플로팅 대화창 안에서는 늘 아래에서 올라옵니다
  onClose: () => void;
};

/** 답의 출처입니다. 넓은 화면에서는 옆에, 휴대폰에서는 아래에서 올라옵니다. */
export function SourcePanel({ sources, selected, isInside = false, onClose }: Props) {
  const panel = useRef<HTMLElement>(null);

  useEffect(() => {
    panel.current?.focus({ preventScroll: true });
    panel.current?.querySelector("[data-selected]")?.scrollIntoView({ block: "nearest" });
  }, [selected]);

  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  return (
    <aside
      ref={panel}
      tabIndex={-1}
      aria-label="출처"
      className={`overflow-y-auto overscroll-contain bg-white px-3 pt-2.5 pb-3.5 shadow-pop transition-[translate,opacity] duration-300 ease-drawer motion-reduce:translate-none outline-none ${isInside ? INSIDE : PAGE}`}
    >
      <div className="sticky top-0 flex items-center justify-between bg-white pl-3">
        <h2 className="text-lg font-bold">출처</h2>
        <button type="button" onClick={onClose} aria-label="출처 닫기" className="grid size-11 place-items-center rounded-full hover:bg-gold-50">
          <CloseIcon className="size-5" />
        </button>
      </div>
      <ul>
        {sources.map((source, index) => {
          const isSelected = source === selected;
          return (
            <li key={index} data-selected={isSelected || undefined}>
              <a
                href={source.url}
                target="_blank"
                rel="noreferrer"
                className={`mt-1 flex gap-3 rounded-[18px] px-3 py-3.5 -outline-offset-3 ${isSelected ? "bg-gold-100" : "hover:bg-gold-50"}`}
              >
                <Art src={ICON[source.kind]} alt="" width={28} height={28} className="size-7 flex-none" />
                <span className="min-w-0">
                  <span className="block text-sm text-sub">{source.publisher}</span>
                  <strong className="mt-0.5 block leading-normal">{source.title}</strong>
                  <span className="mt-1 block text-[15px] leading-relaxed text-sub">{source.text}</span>
                </span>
              </a>
            </li>
          );
        })}
      </ul>
    </aside>
  );
}

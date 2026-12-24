"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { searchPlaces } from "@/lib/home";
import { placeCover } from "@/lib/place-art";
import type { Level, Place } from "@/lib/types";
import { SearchIcon } from "./icons";
import { Art } from "./season";

const SUGGESTION_LIMIT = 4;
const QUERY_LIMIT = 50;

type Props = { places: Place[]; levels: Map<string, Level | null>; current: string };

/** 장소와 행사를 찾는 입력칸입니다. 적는 동안 장소를 바로 보여 주고, 엔터를 누르면 검색 결과를 보여 줍니다. */
export function HomeSearch({ places, levels, current }: Props) {
  const [query, setQuery] = useState(current);
  const [isOpen, setIsOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const text = query.trim();
  const found = searchPlaces(places, text).slice(0, SUGGESTION_LIMIT);

  function submit() {
    if (!text) return;
    setIsOpen(false);
    input.current?.blur(); // 휴대폰에서 키보드를 내려 결과가 보이게 합니다.
    if (text !== current) window.history.pushState(null, "", `/?q=${encodeURIComponent(text)}`);
  }

  return (
    <div
      className="relative mx-auto mt-5 mb-4 max-w-[760px]"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setIsOpen(false);
      }}
    >
      <form
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
        className="flex items-center gap-2 rounded-full bg-white p-2 pl-7 shadow-field focus-within:outline-3 focus-within:outline-gold-800"
      >
        <label className="min-w-0 flex-1 py-1">
          <span className="block text-[13px] font-bold">어디로 갈까요?</span>
          <input
            ref={input}
            type="text"
            enterKeyHint="search"
            value={query}
            maxLength={QUERY_LIMIT}
            autoComplete="off"
            onChange={(event) => {
              setQuery(event.target.value);
              setIsOpen(true);
            }}
            onKeyDown={(event) => event.key === "Escape" && setIsOpen(false)}
            placeholder="장소나 행사를 검색해 보세요"
            className="block w-full bg-transparent py-1 text-[17px] outline-none placeholder:text-sub"
          />
        </label>
        <button type="submit" aria-label="검색" className="grid size-14 flex-none place-items-center rounded-full bg-gold-300 hover:bg-gold-200">
          <SearchIcon className="size-6" />
        </button>
      </form>
      {isOpen && text && (
        <div
          onMouseDown={(event) => event.preventDefault()} // 누르는 동안 입력칸의 포커스가 풀려 목록이 먼저 닫히지 않게 합니다.
          className="absolute inset-x-0 top-full z-20 mt-2.5 rounded-[28px] bg-white p-3 shadow-pop"
        >
          <ul>
            {found.map((place) => {
              const level = levels.get(place.code);
              return (
                <li key={place.code}>
                  <Link
                    href={`/places/${place.code}`}
                    onClick={() => setIsOpen(false)}
                    className="flex items-center gap-3.5 rounded-2xl px-3 py-2 hover:bg-gold-50"
                  >
                    <Art {...placeCover(place)} alt="" width={48} height={48} className="size-12 rounded-xl object-cover" />
                    <span>
                      <strong className="block">{place.name}</strong>
                      <span className="text-sm text-sub">
                        {place.category}
                        {level && `, 지금 ${level}`}
                      </span>
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
          <button
            type="button"
            onClick={submit}
            className="mt-1 flex min-h-[52px] w-full items-center gap-3.5 rounded-2xl bg-gold-50 px-4 py-2 text-left hover:bg-gold-100 active:scale-100 active:bg-gold-200"
          >
            <SearchIcon className="size-5 flex-none text-gold-800" />
            <span className="min-w-0 truncate">
              “{text}” <strong>검색 결과 모두 보기</strong>
            </span>
          </button>
        </div>
      )}
    </div>
  );
}

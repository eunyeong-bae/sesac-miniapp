"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { placeArt } from "@/lib/place-art";
import type { Place } from "@/lib/types";
import { SearchIcon } from "./icons";

const CATEGORY_ORDER = ["명소", "고궁·역사", "공원", "박물관", "거리·시장", "역 주변"];

/** 띄어쓰기와 가운뎃점, 대소문자를 빼고 비교합니다. */
const plain = (text: string) => text.toLowerCase().replace(/[\s·()]/g, "");

export function PlaceFinder({ places }: { places: Place[] }) {
  const [query, setQuery] = useState("");
  const found = places.filter((place) => plain(place.name).includes(plain(query)));

  return (
    <>
      <div className="bg-gold-50 px-5 pt-3 pb-8">
        <label className="mx-auto flex max-w-[760px] items-center gap-2 rounded-full bg-white p-2 pl-7 shadow-[0_6px_24px_rgba(166,63,0,0.14)] focus-within:outline-3 focus-within:outline-gold-800">
          <span className="min-w-0 flex-1 py-1">
            <span className="block text-[13px] font-bold">어디로 갈까요?</span>
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="장소 이름을 적어 보세요"
              className="block w-full bg-transparent py-1 text-[17px] outline-none placeholder:text-sub"
            />
          </span>
          <span className="grid size-14 flex-none place-items-center rounded-full bg-gold-300">
            <SearchIcon className="size-6" />
          </span>
        </label>
      </div>
      <main className="mx-auto flex max-w-[1200px] flex-col gap-12 px-5 pt-9 pb-16">
        <h1 className="sr-only">서울 나들이 장소 찾기</h1>
        <p role="status" className={found.length ? "sr-only" : "py-10 text-center text-sub"}>
          {found.length ? `장소 ${found.length}곳` : `"${query}"에 맞는 장소가 없어요. 다른 이름으로 찾아보세요.`}
        </p>
        {CATEGORY_ORDER.map((category) => {
          const items = found.filter((place) => place.category === category);
          if (!items.length) return null;
          return (
            <section key={category}>
              <h2 className="text-2xl font-bold tracking-tight">{category}</h2>
              <ul className="mt-4 grid grid-cols-2 gap-x-5 gap-y-7 sm:grid-cols-3 lg:grid-cols-5">
                {items.map((place) => (
                  <li key={place.code}>
                    <Link href={`/places/${place.code}`} className="block rounded-3xl hover:text-gold-800">
                      <Image
                        src={placeArt(place)[0]}
                        alt=""
                        width={480}
                        height={360}
                        className="aspect-square w-full rounded-3xl object-cover"
                      />
                      <span className="mt-3 block text-[17px] leading-snug font-bold tracking-tight">{place.name}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </main>
    </>
  );
}

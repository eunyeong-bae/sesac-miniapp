"use client";

import Link from "next/link";
import { TABS, type TabId } from "@/lib/home";
import { Art } from "./season";

type Props = { current?: TabId; onPick?: (tab: TabId) => void };

/** 분류 메뉴입니다. 홈에서는 onPick으로 주소만 바꿔, 데이터를 다시 받지 않고 목록을 바꿉니다.
 * 좁은 화면에서는 글자를 아이콘 아래에 두어 여섯 개가 한 줄에 다 보입니다. */
export function CategoryNav({ current, onPick }: Props) {
  return (
    <nav aria-label="분류" className="mt-1.5">
      <ul className="mx-auto flex max-w-[480px] md:max-w-none md:justify-center md:gap-1.5">
        {TABS.map(({ id, name }) => {
          const isCurrent = id === current;
          return (
            <li key={id} className="flex-auto md:flex-none">
              <Link
                href={id === "all" ? "/" : `/?tab=${id}`}
                aria-current={isCurrent ? "page" : undefined}
                onClick={(event) => {
                  if (!onPick || event.metaKey || event.ctrlKey || event.shiftKey) return;
                  event.preventDefault();
                  onPick(id);
                }}
                className={`flex min-h-14 flex-col items-center justify-center gap-0.5 border-b-3 text-[13px] whitespace-nowrap -outline-offset-3 md:min-h-[60px] md:flex-row md:gap-2 md:px-3.5 md:text-base ${
                  isCurrent ? "border-ink font-bold" : "border-transparent text-sub hover:text-ink"
                }`}
              >
                <Art src={`/art/i-${id}.svg`} alt="" width={36} height={36} className="size-[26px] md:size-9" />
                {name}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

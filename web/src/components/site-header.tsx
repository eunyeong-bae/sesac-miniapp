import Form from "next/form";
import Link from "next/link";
import { SearchIcon } from "./icons";
import { Art } from "./season";

type Props = {
  showSearch?: boolean;
  action?: React.ReactNode;
  children?: React.ReactNode;
};

export function SiteHeader({ showSearch = false, action, children }: Props) {
  return (
    <header className="bg-gold-50 px-5 py-2.5">
      <div className="relative z-1 mx-auto flex max-w-[1160px] flex-wrap items-center justify-between gap-x-1.5 gap-y-2">
        <Link href="/" className="flex min-h-12 items-center gap-1.5 text-[17px] font-bold tracking-tight sm:gap-2 sm:text-[19px]">
          <Art src="/art/i-all.svg" alt="" width={34} height={34} className="size-7 sm:size-[34px]" />
          서울 나들이 타이밍
        </Link>
        {action}
        {showSearch && (
          <Form
            action="/"
            role="search"
            className="flex min-h-[50px] min-w-0 flex-[0_1_400px] items-center gap-3 rounded-full bg-white pr-1.5 pl-6 shadow-field focus-within:outline-3 focus-within:outline-gold-800"
          >
            <input
              name="q"
              type="text"
              enterKeyHint="search"
              required
              maxLength={50}
              autoComplete="off"
              aria-label="다른 장소나 행사 찾기"
              placeholder="다른 장소 찾기"
              className="min-h-11 min-w-0 flex-1 bg-transparent outline-none placeholder:text-sub"
            />
            <button type="submit" aria-label="검색" className="grid size-[38px] flex-none place-items-center rounded-full bg-gold-300 hover:bg-gold-200">
              <SearchIcon className="size-[18px]" />
            </button>
          </Form>
        )}
      </div>
      {children}
    </header>
  );
}

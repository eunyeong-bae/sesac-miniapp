import Link from "next/link";
import { SiteHeader } from "@/components/site-header";

export default function NotFound() {
  return (
    <>
      <SiteHeader />
      <main className="px-5 py-24 text-center">
        <h1 className="text-2xl font-bold tracking-tight">찾는 장소가 없어요</h1>
        <p className="mt-2 text-sub">서울 주요 장소 121곳에서 다시 찾아보세요.</p>
        <Link href="/" data-press className="mt-6 inline-flex min-h-12 items-center rounded-full bg-gold-300 px-7 font-bold hover:bg-gold-200">
          장소 찾기
        </Link>
      </main>
    </>
  );
}

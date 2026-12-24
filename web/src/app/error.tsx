"use client";

import { useEffect } from "react";
import { SiteHeader } from "@/components/site-header";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <>
      <SiteHeader />
      <main className="px-5 py-24 text-center">
        <h1 className="text-2xl font-bold tracking-tight">실시간 정보를 불러오지 못했어요</h1>
        <p className="mt-2 text-sub">서울시 데이터가 잠시 응답하지 않아요. 조금 뒤 다시 시도해 주세요.</p>
        <button type="button" onClick={() => retry()} className="mt-6 min-h-12 rounded-full bg-gold-300 px-7 font-bold hover:bg-gold-200">
          다시 불러오기
        </button>
      </main>
    </>
  );
}

import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { CategoryNav } from "@/components/category-nav";
import { ChatView } from "@/components/chat-view";
import { SiteHeader } from "@/components/site-header";
import { seoulToday } from "@/lib/format";

export const metadata: Metadata = { title: "대화" };

async function Chat() {
  await connection(); // 오늘 날짜는 요청이 왔을 때 정합니다.
  return <ChatView today={seoulToday()} />;
}

export default function ChatPage() {
  return (
    <>
      <SiteHeader>
        <CategoryNav />
      </SiteHeader>
      <Suspense fallback={<main className="min-h-[60vh]" />}>
        <Chat />
      </Suspense>
    </>
  );
}

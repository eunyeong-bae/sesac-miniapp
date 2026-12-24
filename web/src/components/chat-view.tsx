"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import { resetChat, useChat } from "@/lib/chat-store";
import { AskForm, Conversation, useSources } from "./conversation";
import { PreviousIcon } from "./icons";
import { SourcePanel } from "./source-panel";

export function ChatView({ today }: { today: string }) {
  const { messages, draft } = useChat();
  const { sources, selected, isOpen, open, close } = useSources();
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (draft) input.current?.focus();
  }, [draft]);

  return (
    <main className="mx-auto flex max-w-[1200px] items-start gap-14 px-5 pt-5 pb-10">
      <section aria-label="대화" className="mx-auto flex min-h-[calc(100dvh-240px)] w-full max-w-[760px] min-w-0 flex-1 flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link href="/" className="flex min-h-11 items-center gap-1.5 rounded-full pr-3.5 pl-2 text-[15px] text-sub hover:text-ink">
            <PreviousIcon className="size-[18px]" />
            둘러보기로 돌아가기
          </Link>
          {messages.length > 0 && (
            <button
              type="button"
              onClick={() => {
                close();
                resetChat();
              }}
              className="min-h-11 rounded-full px-3.5 text-[15px] text-sub hover:bg-gold-50 hover:text-ink"
            >
              새 대화 시작
            </button>
          )}
        </div>
        <h1 className={messages.length ? "sr-only" : "mt-6 text-[27px] leading-tight font-bold tracking-tight sm:text-4xl"}>
          서울, 지금 어디로 갈까요?
        </h1>
        <Conversation today={today} onSource={open} />
        <div className="sticky bottom-4 mt-auto">
          <AskForm inputRef={input} />
        </div>
      </section>
      {isOpen && <SourcePanel sources={sources} selected={selected} onClose={close} />}
    </main>
  );
}

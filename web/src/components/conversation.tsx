"use client";

import { useEffect, useId, useRef, useState } from "react";
import { ask, QUESTION_LIMIT, setDraft, useChat } from "@/lib/chat-store";
import type { Source } from "@/lib/types";
import { ChatAnswer } from "./chat-answer";
import { FollowIcon, SendIcon } from "./icons";

const EXAMPLES = [
  "지금 경복궁 가도 괜찮아?",
  "서울숲이랑 북촌 중 어디가 덜 붐벼?",
  "이번 주말 무료 전시 알려줘",
  "경복궁에 차 가져가도 돼?",
  "한강공원에 텐트 쳐도 돼?",
];

function QuestionList({ questions, label }: { questions: string[]; label: string }) {
  return (
    <ul aria-label={label} className="border-t border-line">
      {questions.map((question) => (
        <li key={question}>
          <button
            type="button"
            onClick={() => ask(question)}
            className="flex min-h-[52px] w-full items-center gap-3 text-left hover:text-gold-800 active:scale-100 active:text-gold-800"
          >
            <FollowIcon className="size-5 flex-none text-gold-700" />
            {question}
          </button>
        </li>
      ))}
    </ul>
  );
}

/** 어느 답의 출처를 열었는지 기억하고, 닫으면 눌렀던 버튼으로 돌아갑니다. */
export function useSources() {
  const { messages } = useChat();
  const [opened, setOpened] = useState<{ messageId: string; source: Source } | null>(null);
  const trigger = useRef<Element | null>(null);
  const message = messages.find(({ id }) => id === opened?.messageId);
  const sources = message?.role === "assistant" ? message.replies.flatMap((reply) => reply.sources) : [];

  function open(messageId: string, source: Source) {
    trigger.current = document.activeElement;
    setOpened({ messageId, source });
  }

  function close() {
    setOpened(null);
    if (trigger.current instanceof HTMLElement) trigger.current.focus({ preventScroll: true });
    trigger.current = null;
  }

  return { sources, selected: opened?.source ?? null, isOpen: sources.length > 0, open, close };
}

type ConversationProps = { today: string; onSource: (messageId: string, source: Source) => void };

/** 주고받은 말입니다. 대화 화면과 플로팅 대화창이 함께 씁니다. */
export function Conversation({ today, onSource }: ConversationProps) {
  const { messages, isPending } = useChat();
  const lastQuestion = useRef<HTMLDivElement>(null);
  const last = messages.at(-1);
  const lastQuestionId = messages.findLast(({ role }) => role === "user")?.id;

  // 질문을 보냈을 때와 답이 왔을 때, 질문부터 읽을 수 있게 맞춥니다.
  useEffect(() => {
    lastQuestion.current?.scrollIntoView({ block: "start" });
  }, [lastQuestionId, messages.length]);

  return (
    <>
      {!messages.length && (
        <>
          <p className="text-[17px] leading-relaxed text-sub">
            실시간 혼잡도와 날씨, 가는 방법, 고궁과 한강공원 이용 안내, 서울의 행사를 확인해 답해 드려요.
          </p>
          <QuestionList questions={EXAMPLES} label="이렇게 물어보세요" />
        </>
      )}
      {messages.map((message) => {
        if (message.role === "user") {
          const isLast = message.id === lastQuestionId;
          return (
            <div key={message.id} ref={isLast ? lastQuestion : undefined} className="max-w-[85%] scroll-mt-4 self-end">
              <p className="rounded-[26px] rounded-br-md bg-gold-100 px-6 py-3 text-[17px] leading-normal font-medium">{message.text}</p>
            </div>
          );
        }
        const count = message.replies.reduce((sum, { sources }) => sum + sources.length, 0);
        const open = (source: Source) => onSource(message.id, source);
        const firstSource = message.replies.flatMap(({ sources }) => sources)[0];
        return (
          <div
            key={message.id}
            className="flex flex-col gap-5 transition-[opacity,translate] duration-300 ease-out starting:translate-y-2 starting:opacity-0 motion-reduce:translate-none"
          >
            {message.replies.map((reply, index) => (
              <ChatAnswer key={index} reply={reply} today={today} canPick={message === last && !isPending} onSource={open} />
            ))}
            {count > 0 && (
              <button
                type="button"
                onClick={() => open(firstSource)}
                className="min-h-11 self-start rounded-full bg-gold-50 px-[18px] text-[15px] font-medium hover:bg-gold-100"
              >
                출처 {count}개
              </button>
            )}
            {message === last && message.followUps.length > 0 && <QuestionList questions={message.followUps} label="이어서 물어보기" />}
          </div>
        );
      })}
      <p role="status" className={isPending ? "flex items-center gap-3 text-[17px] text-sub" : "sr-only"}>
        {isPending && (
          <>
            <span aria-hidden="true" className="size-3 rounded-full bg-gold-500 motion-safe:animate-ping" />
            실시간 데이터와 안내를 확인하고 있어요
          </>
        )}
      </p>
    </>
  );
}

/** 질문 입력칸입니다. 적던 말은 두 화면이 함께 씁니다. */
export function AskForm({ inputRef }: { inputRef: React.RefObject<HTMLInputElement | null> }) {
  const { messages, isPending, draft } = useChat();
  const id = useId();
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (!isPending) void ask(draft);
      }}
      className="flex items-center gap-2 rounded-full bg-white p-[7px] pl-[26px] shadow-field focus-within:outline-3 focus-within:outline-gold-800"
    >
      <label htmlFor={id} className="sr-only">
        질문하기
      </label>
      <input
        ref={inputRef}
        id={id}
        type="text"
        value={draft}
        maxLength={QUESTION_LIMIT}
        autoComplete="off"
        onChange={(event) => setDraft(event.target.value)}
        placeholder={messages.length ? "이어서 물어보세요" : "궁금한 장소나 행사를 물어보세요"}
        className="min-h-12 min-w-0 flex-1 bg-transparent text-[17px] outline-none placeholder:text-sub"
      />
      <button
        type="submit"
        aria-label="보내기"
        disabled={isPending || !draft.trim()}
        className="grid size-[50px] flex-none place-items-center rounded-full bg-gold-300 hover:bg-gold-200 disabled:bg-gold-100 disabled:text-sub"
      >
        <SendIcon className="size-[22px]" />
      </button>
    </form>
  );
}

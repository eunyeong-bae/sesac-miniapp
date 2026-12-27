"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { resetChat, useChat } from "@/lib/chat-store";
import { seoulToday } from "@/lib/format";
import { AskForm, Conversation, useSources } from "./conversation";
import { ChatIcon, CloseIcon, ExpandIcon } from "./icons";
import { SnowCap } from "./snow";
import { SourcePanel } from "./source-panel";

const PHONE = "(max-width: 639px)";
const ICON_BUTTON = "grid size-11 flex-none place-items-center rounded-full hover:bg-gold-100";

/** 넓은 화면에서는 오른쪽 아래의 작은 창으로, 휴대폰에서는 화면 전체로 열립니다. */
function ChatDialog({ onClose }: { onClose: () => void }) {
  const { messages } = useChat();
  const { sources, selected, isOpen, open, close } = useSources();
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const element = dialog.current;
    if (!element || element.open) return;
    // 작은 창일 때는 뒤의 화면도 계속 쓸 수 있고, 화면을 다 덮을 때는 뒤를 막습니다.
    if (window.matchMedia(PHONE).matches) element.showModal();
    else element.show();
    // 터치 화면에서는 열자마자 키보드가 올라와 대화를 가리지 않게 합니다.
    if (window.matchMedia("(pointer: fine)").matches) input.current?.focus({ preventScroll: true });
    else element.focus({ preventScroll: true });
  }, []);

  return (
    <dialog
      ref={dialog}
      tabIndex={-1}
      aria-labelledby="chat-widget-title"
      onClose={onClose}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || event.nativeEvent.isComposing) return;
        event.preventDefault(); // 출처가 열려 있으면 출처만 닫습니다. 출처 창이 스스로 닫습니다.
        if (!isOpen) onClose();
      }}
      onClick={(event) => {
        // 화면을 덮고 있을 때 장소로 이동하면 대화창을 닫아 그 화면을 보여 줍니다.
        const link = event.target instanceof Element && event.target.closest('a[href^="/"]');
        if (link && dialog.current?.matches(":modal")) onClose();
      }}
      className="fixed top-auto right-0 bottom-0 left-auto z-40 m-0 flex h-dvh max-h-none w-full max-w-none origin-bottom-right flex-col overflow-hidden bg-white text-ink shadow-pop outline-none transition-[scale,translate,opacity] duration-300 ease-drawer motion-reduce:scale-none motion-reduce:translate-none sm:duration-200 sm:ease-out sm:right-6 sm:bottom-6 sm:h-[min(700px,calc(100dvh-48px))] sm:w-[420px] sm:rounded-[28px] starting:opacity-0 max-sm:starting:translate-y-full sm:starting:scale-95"
    >
      <div className="flex items-center gap-0.5 bg-gold-50 py-2 pr-2 pl-5">
        <h2 id="chat-widget-title" className="mr-auto text-[17px] font-bold tracking-tight">
          대화로 물어보기
        </h2>
        {messages.length > 0 && (
          <button
            type="button"
            onClick={() => {
              resetChat();
              input.current?.focus();
            }}
            className="min-h-11 rounded-full px-3 text-[15px] text-sub hover:bg-gold-100 hover:text-ink"
          >
            새 대화
          </button>
        )}
        <Link href="/chat" onClick={onClose} aria-label="큰 화면으로 보기" title="큰 화면으로 보기" className={ICON_BUTTON}>
          <ExpandIcon className="size-5" />
        </Link>
        <button type="button" onClick={onClose} aria-label="대화창 닫기" className={ICON_BUTTON}>
          <CloseIcon className="size-5" />
        </button>
      </div>
      <div className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto overscroll-contain px-5 py-5 [overflow-anchor:none]">
        <Conversation today={seoulToday()} onSource={open} />
      </div>
      <div className="px-3 pt-1 pb-3">
        <AskForm inputRef={input} />
      </div>
      {isOpen && <SourcePanel sources={sources} selected={selected} isInside onClose={close} />}
    </dialog>
  );
}

/** 어느 화면에서나 대화를 여는 버튼입니다. 대화 화면에서는 필요 없어 숨깁니다. */
export function ChatWidget() {
  const isChatPage = usePathname() === "/chat";
  const [isOpen, setIsOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);

  // 대화 화면으로 옮겨 가면 닫아 두어, 돌아왔을 때 저절로 열리지 않게 합니다.
  if (isChatPage && isOpen) setIsOpen(false);
  if (isChatPage) return null;

  return (
    <>
      <button
        ref={button}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={isOpen}
        tabIndex={isOpen ? -1 : undefined}
        onClick={() => setIsOpen(true)}
        data-weather="surface"
        className="fixed right-5 bottom-[max(20px,env(safe-area-inset-bottom))] z-30 flex size-[60px] items-center justify-center gap-2 rounded-full bg-gold-300 font-bold shadow-pop hover:bg-gold-200 sm:right-6 sm:w-auto sm:px-6"
      >
        <SnowCap isRound className="-top-1.5 left-0 h-[22px] w-full sm:hidden" />
        <SnowCap className="bottom-[calc(100%-2px)] left-6 h-3.5 w-[calc(100%-48px)] max-sm:hidden" />
        <ChatIcon className="size-7 flex-none" />
        <span className="max-sm:sr-only">대화로 물어보기</span>
      </button>
      {isOpen && (
        <ChatDialog
          onClose={() => {
            setIsOpen(false);
            button.current?.focus({ preventScroll: true });
          }}
        />
      )}
    </>
  );
}

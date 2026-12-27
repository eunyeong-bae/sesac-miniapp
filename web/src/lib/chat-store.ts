"use client";

import { useSyncExternalStore } from "react";
import type { ChatLimit, ChatReply, ChatRequest, ChatResponse, PickTask } from "./types";

export type UserMessage = { id: string; role: "user"; text: string };
export type AssistantMessage = { id: string; role: "assistant"; replies: ChatReply[]; followUps: string[] };
export type Message = UserMessage | AssistantMessage;

type ChatState = {
  messages: Message[];
  known: string[]; // 이어 묻는 질문에 쓰는, 앞에서 조회한 장소 코드
  isPending: boolean;
  draft: string; // 입력칸에 적던 말
};

const STORAGE_KEY = "outing-chat";
const HISTORY_LIMIT = 8;
export const QUESTION_LIMIT = 200;
const EMPTY: ChatState = { messages: [], known: [], isPending: false, draft: "" };
const NETWORK_ERROR = "연결이 끊겨 답을 받지 못했어요. 잠시 뒤 다시 물어봐 주세요.";

let state = EMPTY;
let isLoaded = false;
let controller: AbortController | null = null;
const listeners = new Set<() => void>();

/** 새로고침해도 대화가 남도록 이 탭에만 저장합니다. 탭을 닫으면 지워집니다. */
function load() {
  if (isLoaded) return;
  isLoaded = true;
  try {
    const saved = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? "null");
    if (Array.isArray(saved?.messages)) state = { ...EMPTY, messages: saved.messages, known: saved.known ?? [] };
  } catch {
    // 저장한 대화를 읽지 못하면 새 대화로 시작합니다.
  }
}

function update(change: Partial<ChatState>) {
  state = { ...state, ...change };
  if (change.messages) save();
  listeners.forEach((listener) => listener());
}

function save() {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ messages: state.messages, known: state.known }));
  } catch {
    // 저장할 자리가 없어도 대화는 이어 갑니다.
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function getSnapshot() {
  load();
  return state;
}

export const useChat = () => useSyncExternalStore(subscribe, getSnapshot, () => EMPTY);

/** 답을 받지 못했을 때, 같은 질문을 다시 누를 수 있게 이어서 물어보기에 넣어 둡니다. 다시 물어도 안 되면 넣지 않습니다. */
function failure(text: string, question: string, canRetry = true): AssistantMessage {
  const reply: ChatReply = {
    text, isError: true, place: null, access: null, ranking: [], rankedBy: null, events: [], eventTotal: 0, options: null, tools: [], sources: [],
  };
  return { id: crypto.randomUUID(), role: "assistant", replies: [reply], followUps: canRetry ? [question] : [] };
}

function history(messages: Message[]): ChatRequest["messages"] {
  const recent = messages.slice(-HISTORY_LIMIT).map((message) => ({
    role: message.role,
    text: (message.role === "user" ? message.text : message.replies.map(({ text }) => text).join("\n")).slice(0, 2000),
  }));
  return recent.filter(({ text }) => text);
}

/** 질문을 보냅니다. 답을 기다리는 동안에는 새 질문을 받지 않습니다. */
export async function ask(question: string, task: PickTask | null = null) {
  load();
  const text = question.trim().slice(0, QUESTION_LIMIT);
  if (!text || state.isPending) return;
  const messages: Message[] = [...state.messages, { id: crypto.randomUUID(), role: "user", text }];
  update({ messages, isPending: true, draft: "" });

  const current = new AbortController();
  controller = current;
  let answer: AssistantMessage;
  let known = state.known;
  try {
    const body: ChatRequest = { messages: history(messages), known, task };
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
      signal: current.signal,
    });
    if (response.status === 429) {
      const limit: ChatLimit = await response.json();
      answer = failure(limit.detail, text, limit.canRetry);
    } else {
      if (!response.ok) throw new Error(`대화 API가 ${response.status}로 응답했습니다.`);
      const data: ChatResponse = await response.json();
      answer = { id: crypto.randomUUID(), role: "assistant", replies: data.replies, followUps: data.followUps };
      known = data.known;
    }
  } catch (error) {
    if (current.signal.aborted) return;
    console.error(error);
    answer = failure(NETWORK_ERROR, text);
  }
  update({ messages: [...messages, answer], known, isPending: false });
}

export function resetChat() {
  controller?.abort();
  update(EMPTY);
}

export function setDraft(draft: string) {
  load();
  update({ draft });
}

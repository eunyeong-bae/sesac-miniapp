import type { Level } from "./types";

export const LEVELS: Level[] = ["여유", "보통", "약간 붐빔", "붐빔"];

export const LEVEL_COLOR: Record<Level, string> = {
  여유: "bg-gold-300",
  보통: "bg-gold-500",
  "약간 붐빔": "bg-gold-700",
  붐빔: "bg-gold-800",
};

export const LEVEL_SENTENCE: Record<Level, string> = {
  여유: "여유로워요",
  보통: "보통이에요",
  "약간 붐빔": "조금 붐벼요",
  붐빔: "붐벼요",
};

/** 서울의 오늘 날짜입니다. 2026-12-25 모양이라 글자로 견줄 수 있습니다. */
export const seoulToday = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });

/** 19 → "저녁 7시" */
export function hourText(hour: number) {
  const part =
    hour === 0 ? "밤" : hour < 6 ? "새벽" : hour < 12 ? "오전" : hour === 12 ? "낮" : hour < 18 ? "오후" : hour < 21 ? "저녁" : "밤";
  return `${part} ${hour % 12 || 12}시`;
}

/** "[DDP] Dream in Light" → "Dream in Light". 앞의 기관 이름만 떼고, 뒤의 대괄호는 작품 이름이라 둡니다. */
export function eventTitle(title: string) {
  return title.replace(/^(\s*\[[^\]]*\]\s*)+(?=\S{2})/, "");
}

export function eventPeriod(event: { start: string; end: string }, today: string) {
  const thisYear = Number(today.slice(0, 4));
  const end = event.end === today ? "오늘" : dateText(event.end, thisYear);
  if (event.start === event.end) return event.start === today ? "오늘 하루" : end;
  return event.start > today ? `${dateText(event.start, thisYear)}부터 ${end}까지` : `${end}까지`;
}

/** "2026-12-31" → "12월 31일". 올해가 아니면 연도도 적습니다. */
export function dateText(date: string, thisYear: number) {
  const [year, month, day] = date.split("-").map(Number);
  return `${year === thisYear ? "" : `${year}년 `}${month}월 ${day}일`;
}

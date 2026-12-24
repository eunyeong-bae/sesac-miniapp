/** 계절마다 바뀌는 서비스 색입니다. 가을이 기본이고, 색 이름(gold)은 가을에서 왔습니다. */
export type Season = "spring" | "summer" | "autumn" | "winter";

/** 3~5월 봄, 6~8월 여름, 9~11월 가을, 12~2월 겨울입니다. 서울 날짜로 정합니다. */
export function seasonOf(date: Date): Season {
  const month = Number(date.toLocaleDateString("en-US", { timeZone: "Asia/Seoul", month: "numeric" }));
  return month === 12 || month <= 2 ? "winter" : month <= 5 ? "spring" : month <= 8 ? "summer" : "autumn";
}

export const isSeason = (value: unknown): value is Season =>
  value === "spring" || value === "summer" || value === "autumn" || value === "winter";

/**
 * 색 표입니다. 화면(globals.css의 --color-*)과 삽화(public/art)를 함께 바꿉니다.
 * 가을 값은 globals.css와 삽화 파일에 들어 있는 색과 같아야 합니다.
 * 혼잡도는 300 → 500 → 700 → 800 순서로 진해지므로 밝기 순서를 지킵니다.
 */
export const PALETTES: Record<Season, Record<string, string>> = {
  spring: {
    "gold-50": "#fff6f6", "gold-100": "#ffe6e8", "gold-200": "#ffd0d8", "gold-300": "#ffbccb", "gold-400": "#ffa5b9",
    "gold-500": "#fb8aa5", "gold-600": "#f0789a", "gold-700": "#dc4f80", "gold-800": "#a02a5c", "gold-900": "#5a1a3c",
    "gold-950": "#3a0f28", line: "#f6d9de", sub: "#6a4c57",
  },
  summer: {
    "gold-50": "#f6fbe9", "gold-100": "#e6f5c6", "gold-200": "#d2ec98", "gold-300": "#bde26e", "gold-400": "#9dd45a",
    "gold-500": "#74c04c", "gold-600": "#52ad5a", "gold-700": "#2b8c56", "gold-800": "#12613f", "gold-900": "#0b3b30",
    "gold-950": "#06251f", line: "#dbe9c0", sub: "#47594a",
  },
  autumn: {
    "gold-50": "#fffaea", "gold-100": "#fff0c2", "gold-200": "#ffe28a", "gold-300": "#ffd954", "gold-400": "#ffbf3a",
    "gold-500": "#ffa800", "gold-600": "#f58220", "gold-700": "#ec6503", "gold-800": "#a63f00", "gold-900": "#5c2305",
    "gold-950": "#3a1503", line: "#f1e3b8", sub: "#61523f",
  },
  winter: {
    "gold-50": "#f2f9ff", "gold-100": "#dff0fd", "gold-200": "#c6e4fa", "gold-300": "#addaf7", "gold-400": "#92c8f3",
    "gold-500": "#74b0ec", "gold-600": "#6a9ae4", "gold-700": "#4a74cc", "gold-800": "#2f4690", "gold-900": "#1d2856",
    "gold-950": "#111838", line: "#d3e4f2", sub: "#4a566c",
  },
};

/** <html>의 style에 넣어 globals.css의 기본값을 덮습니다. */
export const seasonColors = (season: Season) =>
  Object.fromEntries(Object.entries(PALETTES[season]).map(([name, value]) => [`--color-${name}`, value]));

/** 가을 색으로 그린 삽화를 계절 색으로 바꿉니다. */
export function paintSvg(svg: string, season: Season) {
  const colors = new Map(Object.entries(PALETTES.autumn).map(([name, value]) => [value, PALETTES[season][name]]));
  return svg.replace(/#[0-9a-f]{6}\b/gi, (color) => colors.get(color.toLowerCase()) ?? color);
}

"use client";

import { useState } from "react";
import { hourText, LEVEL_COLOR, LEVEL_SENTENCE, LEVELS } from "@/lib/format";
import type { ForecastHour, Level } from "@/lib/types";

type Props = {
  current: { level: Level; populationMax: number } | null;
  forecast: ForecastHour[];
};

type Bar = { key: string; label: string; when: string; level: Level; population: number; isRecommended: boolean };

export function CrowdChart({ current, forecast }: Props) {
  const bars: Bar[] = forecast.map((item) => ({
    key: `${item.isTomorrow}-${item.hour}`,
    label: `${item.hour}`,
    when: `${item.isTomorrow ? "내일 " : ""}${hourText(item.hour)}에는`,
    level: item.level,
    population: item.populationMax,
    isRecommended: item.isRecommended,
  }));
  if (current) {
    bars.unshift({ key: "now", label: "지금", when: "지금은", level: current.level, population: current.populationMax, isRecommended: false });
  }

  const [picked, setPicked] = useState(() => (bars.find((bar) => bar.isRecommended) ?? bars[0])?.key);
  const selected = bars.find((bar) => bar.key === picked) ?? bars[0];
  if (!selected) return null;
  const highest = Math.max(...bars.map((bar) => bar.population), 1);

  return (
    <>
      <p aria-live="polite" className="mt-1.5 text-sub">
        {selected.when} {LEVEL_SENTENCE[selected.level]}. 최대 {selected.population.toLocaleString("ko-KR")}명 예상
        {selected.isRecommended && ", 오늘 추천 시간이에요"}
      </p>
      <div role="group" aria-label="시간대별 혼잡도" className="mt-5 flex h-[220px] gap-1 sm:gap-2">
        {bars.map((bar) => {
          const isSelected = bar === selected;
          return (
            <button
              key={bar.key}
              type="button"
              onClick={() => setPicked(bar.key)}
              aria-pressed={isSelected}
              aria-label={`${bar.when} ${bar.level}`}
              className="flex min-w-0 flex-1 origin-bottom flex-col justify-end gap-2 tabular-nums"
            >
              <span
                style={{ height: `${Math.max((bar.population / highest) * 100, 6)}%` }}
                className={`block w-full rounded-lg sm:rounded-xl ${LEVEL_COLOR[bar.level]} ${
                  isSelected ? "ring-3 ring-ink ring-offset-3" : ""
                }`}
              />
              <span className={`text-[13px] whitespace-nowrap sm:text-[15px] ${isSelected ? "font-bold" : ""}`}>
                {bar.label}
                {bar.key !== "now" && <span className="hidden sm:inline">시</span>}
              </span>
            </button>
          );
        })}
      </div>
      <ul className="mt-4 flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-sub">
        {LEVELS.map((level) => (
          <li key={level} className="flex items-center gap-1.5">
            <span className={`size-3 rounded-full ${LEVEL_COLOR[level]}`} />
            {level}
          </li>
        ))}
      </ul>
    </>
  );
}

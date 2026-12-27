import { hourText } from "@/lib/format";
import type { PlaceDetail } from "@/lib/types";
import { SnowCap } from "./snow";

const UNKNOWN = "정보 없음";

/** 오늘 갈 수 있는지와 추천 시간입니다. 판정은 API(core.py)가 하고 여기서는 보여 주기만 합니다. */
function verdict({ visit, recommendation, zoneNotice: placeNotice }: PlaceDetail) {
  if (visit && !visit.isOpen) {
    return { label: "오늘 관람 안내", headline: visit.state, text: visit.notice };
  }
  if (recommendation) {
    return { label: "오늘 추천 시간", headline: hourText(recommendation.hour), text: [recommendation.reason, placeNotice].filter(Boolean).join(" ") };
  }
  if (placeNotice) {
    return { label: "오늘 추천 시간", headline: "추천할 시간이 없어요", text: placeNotice };
  }
  return {
    label: "오늘 추천 시간",
    headline: visit?.state === "곧 입장 마감" ? "곧 입장 마감" : "추천할 시간이 없어요",
    text: visit ? "" : "오늘 남은 시간에는 추천할 만한 때가 없어요. 내일 다시 확인해 주세요.",
  };
}

export function VisitCard({ place }: { place: PlaceDetail }) {
  const { label, headline, text } = verdict(place);
  const { congestion, weather, visit } = place;
  const facts = [
    ["지금 혼잡도", congestion.level],
    ["기온", weather?.temperature && `${weather.temperature}℃`],
    ["오늘 비·눈 예보", weather?.rainForecast],
    ["미세먼지", weather?.fineDust],
  ];

  return (
    <aside
      aria-label="오늘 방문 판단"
      data-weather="surface"
      className="relative order-first w-full rounded-[28px] bg-gold-50 p-6 lg:sticky lg:top-20 lg:order-none lg:w-[360px] lg:flex-none"
    >
      <SnowCap className="bottom-[calc(100%-2px)] left-[18px] h-[22px] w-[calc(100%-36px)] -scale-x-100" />
      <p className="text-sub">{label}</p>
      <p className="mt-0.5 text-[30px] leading-tight font-bold tracking-tight">{headline}</p>
      {text && <p className="mt-2 leading-relaxed">{text}</p>}
      {visit?.isOpen && <p className="mt-2 leading-relaxed text-gold-800">{visit.notice}</p>}
      <dl className="mt-5 grid grid-cols-2 gap-px overflow-hidden rounded-[20px] bg-line">
        {facts.map(([name, value]) => (
          <div key={name} className="bg-white px-4 py-3.5">
            <dt className="text-sm text-sub">{name}</dt>
            <dd className="mt-0.5 leading-normal font-bold">
              {/* "15시 눈날림, 16시 눈"처럼 여러 시간대가 오면 한 줄에 하나씩 보여 줍니다. */}
              {(value || UNKNOWN).split(", ").map((line) => (
                <span key={line} className="block">
                  {line}
                </span>
              ))}
            </dd>
          </div>
        ))}
      </dl>
      {congestion.updatedAt && <p className="mt-3 text-sm text-sub">혼잡도 {congestion.updatedAt} 기준</p>}
    </aside>
  );
}

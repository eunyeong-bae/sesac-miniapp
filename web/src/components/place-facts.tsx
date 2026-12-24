import { eventTitle } from "@/lib/format";
import type { PlaceDetail } from "@/lib/types";
import { BikeIcon, CarIcon, EventIcon, SubwayIcon } from "./icons";

/** 정보가 오는 항목만 보여 줍니다. 값이 없다고 시설이 없다는 뜻은 아니라서 "없음"이라고 적지 않습니다. */
export function PlaceFacts({ place }: { place: PlaceDetail }) {
  const { subway, parking, events, bikes } = place;
  const lot = parking?.lots[0];
  const facts = [
    subway[0] && { Icon: SubwayIcon, title: subway[0].name, text: subway[0].lines.join(", ") },
    lot && { Icon: CarIcon, title: lot.name, text: lot.fee },
    events.length > 0 && { Icon: EventIcon, title: `행사 ${events.length}개`, text: eventTitle(events[0].title) },
    bikes && { Icon: BikeIcon, title: `따릉이 ${bikes.total}대`, text: `가까운 대여소 ${bikes.count}곳` },
  ].filter((fact) => !!fact);

  return (
    <ul className="grid gap-x-7 gap-y-5 sm:grid-cols-2">
      {facts.map(({ Icon, title, text }) => (
        <li key={title} className="flex gap-3.5">
          <Icon className="size-7 flex-none text-gold-800" />
          <span className="min-w-0 leading-normal">
            <strong className="block">{title}</strong>
            <span className="line-clamp-2 text-sub">{text}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

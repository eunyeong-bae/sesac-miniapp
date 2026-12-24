import Image from "next/image";
import { eventPeriod, eventTitle } from "@/lib/format";
import type { CityEvent, PlaceEvent } from "@/lib/types";

export function EventList({ events, today }: { events: (PlaceEvent | CityEvent)[]; today: string }) {
  return (
    // 대화창처럼 좁은 곳에도 들어가므로 화면이 아니라 놓인 칸의 너비로 열 수를 정합니다.
    <div className="@container mt-3">
      <ul className="grid gap-x-7 @xl:grid-cols-2">
        {events.map((event) => {
          const content = (
            <>
              {event.image && (
                // 서울시 서버의 작은 이미지를 그대로 씁니다.
                <Image
                  src={event.image}
                  alt=""
                  width={92}
                  height={92}
                  unoptimized
                  className="size-[92px] flex-none rounded-[20px] bg-gold-100 object-cover outline -outline-offset-1 outline-ink/10"
                />
              )}
              <span className="min-w-0 text-[15px] leading-relaxed text-sub">
                <strong className="line-clamp-2 text-[17px] leading-snug text-ink">{eventTitle(event.title)}</strong>
                <span className="line-clamp-1">{event.venue}</span>
                {"isFree" in event && event.isFree && "무료, "}
                {eventPeriod(event, today)}
              </span>
            </>
          );
          return (
            <li key={`${event.title}${event.venue}`}>
              {event.url ? (
                <a href={event.url} target="_blank" rel="noreferrer" className="flex items-center gap-4 py-3 hover:underline">
                  {content}
                </a>
              ) : (
                <div className="flex items-center gap-4 py-3">{content}</div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";
import { AccessInfo } from "@/components/access-info";
import { CrowdChart } from "@/components/crowd-chart";
import { EventList } from "@/components/event-list";
import { PlaceFacts } from "@/components/place-facts";
import { PlaceIntro } from "@/components/place-intro";
import { PlaceMap } from "@/components/place-map";
import { PlacePhotos } from "@/components/place-photos";
import { SiteHeader } from "@/components/site-header";
import { VisitCard } from "@/components/visit-card";
import { WeatherEffect } from "@/components/weather-effect";
import { getPlace, getPlaces } from "@/lib/api";
import { seoulToday } from "@/lib/format";

type Props = PageProps<"/places/[code]">;

const HEADING = "text-2xl font-bold tracking-tight";

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { code } = await params;
  const place = (await getPlaces()).find((item) => item.code === code);
  return { title: place?.name ?? "장소를 찾을 수 없어요" };
}

async function PlaceContent({ params }: Pick<Props, "params">) {
  await connection(); // 오늘 날짜는 요청이 왔을 때 정합니다.
  const { code } = await params;
  const [place, places] = await Promise.all([getPlace(code), getPlaces()]);
  if (!place) notFound();
  const point = places.find((item) => item.code === code);

  const { congestion, forecast, events, weather } = place;
  const today = seoulToday();
  const current =
    congestion.level && congestion.populationMax
      ? { level: congestion.level, populationMax: congestion.populationMax }
      : null;
  const sections = [
    ["about", "소개", true],
    ["crowd", "시간대별 혼잡도", forecast.length > 0],
    ["events", "행사", events.length > 0],
    ["access", "가는 방법", true],
  ].filter(([, , isShown]) => isShown) as [string, string, boolean][];

  return (
    <main className="mx-auto max-w-[1200px] px-5 pt-7 pb-16">
      <h1 className="relative z-1 text-[27px] leading-tight font-bold tracking-tight sm:text-4xl">{place.name}</h1>
      <p className="relative z-1 mt-1.5 text-sub">{place.category}</p>
      {weather?.falling && <WeatherEffect falling={weather.falling} />}
      <PlacePhotos place={place} />
      <nav
        aria-label="이 장소의 정보"
        className="sticky top-0 z-10 mt-3 flex gap-6 overflow-x-auto border-b border-line bg-white whitespace-nowrap"
      >
        {sections.map(([id, label]) => (
          <a key={id} href={`#${id}`} className="py-4 hover:text-gold-800">
            {label}
          </a>
        ))}
      </nav>
      <div className="relative z-1 flex flex-col items-start gap-x-16 gap-y-9 pt-7 lg:flex-row">
        <div className="flex w-full min-w-0 flex-1 flex-col gap-16">
          <section id="about">
            <h2 className="sr-only">소개</h2>
            <PlaceIntro code={place.code} />
            <PlaceFacts place={place} />
            {congestion.message && <p className="mt-7 max-w-[38em] text-[17px] leading-loose">{congestion.message}</p>}
          </section>
          {forecast.length > 0 && (
            <section id="crowd">
              <h2 className={HEADING}>시간대별 혼잡도</h2>
              <CrowdChart current={current} forecast={forecast} />
            </section>
          )}
          {events.length > 0 && (
            <section id="events">
              <h2 className={HEADING}>여기서 열리는 행사</h2>
              <EventList events={events} today={today} />
            </section>
          )}
          <section id="access">
            <h2 className={HEADING}>가는 방법</h2>
            {point && <PlaceMap place={point} />}
            <AccessInfo place={place} />
          </section>
        </div>
        <VisitCard place={place} />
      </div>
    </main>
  );
}

function PlaceSkeleton() {
  return (
    <div role="status" className="mx-auto max-w-[1200px] px-5 pt-7 pb-16 motion-safe:animate-pulse">
      <span className="sr-only">실시간 정보를 불러오고 있어요.</span>
      <div className="h-10 w-72 max-w-full rounded-xl bg-gold-100" />
      <div className="mt-10 h-[230px] rounded-[28px] bg-gold-100 sm:h-[340px]" />
      <div className="mt-20 h-64 rounded-[28px] bg-gold-50" />
    </div>
  );
}

export default function PlacePage({ params }: Props) {
  return (
    <>
      <SiteHeader showSearch />
      <Suspense fallback={<PlaceSkeleton />}>
        <PlaceContent params={params} />
      </Suspense>
    </>
  );
}

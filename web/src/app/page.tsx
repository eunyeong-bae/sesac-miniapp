import { connection } from "next/server";
import { Suspense } from "react";
import { CategoryNav } from "@/components/category-nav";
import { HomeView } from "@/components/home-view";
import { SiteHeader } from "@/components/site-header";
import { getEvents, getPlaces, getPlacesNow } from "@/lib/api";
import { seoulToday } from "@/lib/format";

/** 한쪽을 불러오지 못해도 나머지는 보여 줍니다. */
async function orNull<T>(promise: Promise<T>) {
  try {
    return await promise;
  } catch (error) {
    console.error(error);
    return null;
  }
}

async function Home() {
  await connection(); // 배포용으로 빌드할 때 API 서버가 없어도 되도록 요청이 왔을 때 부릅니다.
  const [places, placesNow, events] = await Promise.all([getPlaces(), orNull(getPlacesNow()), orNull(getEvents())]);
  return <HomeView places={places} placesNow={placesNow} events={events} today={seoulToday()} />;
}

function HomeSkeleton() {
  return (
    <>
      <SiteHeader>
        <CategoryNav />
        <div className="mx-auto mt-5 mb-4 h-[72px] max-w-[760px] rounded-full bg-white" />
      </SiteHeader>
      <div role="status" className="mx-auto max-w-[1200px] px-5 pt-7 pb-16 motion-safe:animate-pulse">
        <span className="sr-only">실시간 정보를 불러오고 있어요.</span>
        <div className="h-[clamp(420px,28vw,350px)] rounded-[32px] bg-gold-100 sm:h-[350px]" />
        <div className="mt-24 grid grid-cols-2 gap-5 sm:grid-cols-5">
          {Array.from({ length: 5 }, (_, index) => (
            <div key={index} className="aspect-square rounded-3xl bg-gold-50 max-sm:nth-[n+3]:hidden" />
          ))}
        </div>
      </div>
    </>
  );
}

export default function HomePage() {
  return (
    <Suspense fallback={<HomeSkeleton />}>
      <Home />
    </Suspense>
  );
}

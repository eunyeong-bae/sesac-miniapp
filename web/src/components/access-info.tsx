import type { Access, AccessTopic, PlaceDetail } from "@/lib/types";

const NO_INFO = "제공되는 정보가 없어요.";

/** 가는 방법 목록입니다. only를 주면 그 항목만 보여 줍니다. */
export function AccessTopics({ access, only }: { access: Access; only?: AccessTopic[] }) {
  const { road, subway, parking, bikes } = access;
  const topics: { id: AccessTopic; title: string; lines: string[] }[] = [
    {
      id: "지하철",
      title: "지하철",
      lines: subway.map(({ name, lines, elevators }) =>
        [`${name} ${lines.join(", ")}`, ...elevators.map((text) => `엘리베이터 ${text}`)].join(". "),
      ),
    },
    { id: "도로", title: "도로", lines: road ? [`${road.state}, ${road.speed}`, road.message].filter(Boolean) : [] },
    {
      id: "주차",
      title: "주차장",
      lines: parking
        ? [
            ...parking.lots.map((lot) => `${lot.name}. ${lot.fee}${lot.capacity ? `, 전체 ${lot.capacity}면` : ""}`),
            "빈자리는 확인할 수 없어요.",
          ]
        : [],
    },
    { id: "따릉이", title: "따릉이", lines: bikes ? bikes.spots.map((spot) => `${spot.name} ${spot.bikes}대`) : [] },
  ];

  return (
    <div className="@container">
      <dl className="grid gap-x-9 gap-y-6 @xl:grid-cols-2">
        {topics
          .filter(({ id }) => !only || only.includes(id))
          .map(({ title, lines }) => (
            <div key={title} className="leading-relaxed">
              <dt className="font-bold">{title}</dt>
              {(lines.length ? lines : [NO_INFO]).map((line) => (
                <dd key={line} className="mt-1.5 leading-normal text-sub">
                  {line}
                </dd>
              ))}
            </div>
          ))}
      </dl>
    </div>
  );
}

export function AccessInfo({ place }: { place: PlaceDetail }) {
  const query = encodeURIComponent(place.name);

  return (
    <>
      <div className="mt-4 flex flex-wrap gap-2">
        {[
          ["카카오맵에서 위치 보기", `https://map.kakao.com/?q=${query}`],
          ["네이버 지도에서 위치 보기", `https://map.naver.com/p/search/${query}`],
        ].map(([label, href]) => (
          <a
            key={href}
            href={href}
            target="_blank"
            rel="noreferrer"
            data-press
            className="flex min-h-11 items-center rounded-full bg-gold-100 px-5 text-[15px] font-medium hover:bg-gold-200"
          >
            {label}
          </a>
        ))}
      </div>
      <div className="mt-6">
        <AccessTopics access={place} />
      </div>
    </>
  );
}

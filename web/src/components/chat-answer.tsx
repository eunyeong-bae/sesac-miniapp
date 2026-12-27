import Link from "next/link";
import { ask } from "@/lib/chat-store";
import { hourText, LEVEL_COLOR } from "@/lib/format";
import { placeCover, placePhotos } from "@/lib/place-art";
import type { ChatReply, PlaceCard, RankedPlace, Source, ToolUse } from "@/lib/types";
import { AccessTopics } from "./access-info";
import { EventList } from "./event-list";
import { PhotoCredit } from "./photo-credit";
import { Art } from "./season";

const CARD = "overflow-hidden rounded-3xl bg-gold-50";
const MORE = "font-bold text-gold-800 underline underline-offset-4 hover:text-ink";

/** 첫 문장을 굵게 보여 줍니다. 모델이 넣은 Markdown 기호는 뺍니다. */
function AnswerText({ text, children }: { text: string; children?: React.ReactNode }) {
  const paragraphs = text.replaceAll("**", "").split(/\n+/).filter(Boolean);
  return paragraphs.map((paragraph, index) => {
    const lead = index === 0 ? (paragraph.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? "") : "";
    return (
      <p key={index}>
        {lead && <strong>{lead}</strong>}
        {paragraph.slice(lead.length)}
        {index === paragraphs.length - 1 && children}
      </p>
    );
  });
}

function Facts({ place }: { place: PlaceCard }) {
  const isClosed = place.visitState !== null && place.visitState !== "관람 가능";
  const facts = [
    ["혼잡도", place.level],
    ["기온", place.temperature && `${place.temperature}℃`],
    ["비·눈 예보", place.rainForecast],
    ["미세먼지", place.fineDust],
    ["관람", isClosed && place.visitState],
    ["안내", place.zoneNotice],
    ["추천 시간", place.bestHour !== null && hourText(place.bestHour)],
  ].filter((fact): fact is [string, string] => Boolean(fact[1]));
  return (
    <dl className="flex flex-wrap gap-x-5 gap-y-1 text-[15px] leading-normal">
      {facts.map(([name, value]) => (
        <div key={name} className="flex items-center gap-1.5">
          <dt className="text-sub">{name}</dt>
          <dd className="flex items-center gap-1.5 font-bold">
            {name === "혼잡도" && place.level && (
              <span aria-hidden="true" className={`size-[11px] rounded-full ${LEVEL_COLOR[place.level]}`} />
            )}
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function PlaceResult({ place }: { place: PlaceCard }) {
  return (
    <div className={`${CARD} flex flex-wrap`}>
      <Art {...placeCover(place)} alt="" width={360} height={270} className="h-[168px] min-w-0 flex-[1_1_180px] object-cover" />
      <div className="flex flex-[3_1_260px] flex-col justify-center gap-2 px-6 py-4">
        <strong className="text-lg">{place.name}</strong>
        <Facts place={place} />
        <Link href={`/places/${place.code}`} className={`${MORE} self-start text-[15px]`}>
          장소 자세히 보기
        </Link>
      </div>
    </div>
  );
}

function Ranking({ places, rankedBy }: { places: RankedPlace[]; rankedBy: string | null }) {
  return (
    <div className="@container">
      {rankedBy && <p className="mb-2 text-[15px] text-sub">순위 기준은 {rankedBy.replaceAll(" → ", ", ")} 순서예요.</p>}
      <ol className="flex flex-col gap-3">
        {places.map((place) => (
          <li key={place.code} className={`${CARD} flex flex-wrap`}>
            <Art {...placeCover(place)} alt="" width={360} height={270} className="h-[140px] min-w-0 flex-[1_1_150px] object-cover @xl:h-auto @xl:min-h-[140px]" />
            <div className="flex flex-[4_1_280px] flex-col gap-1.5 px-6 py-4 leading-relaxed">
              <strong className="text-lg">
                {place.rank !== null && `${place.rank}위 `}
                <Link href={`/places/${place.code}`} className="hover:underline">
                  {place.name}
                </Link>
              </strong>
              {place.note && <p className="text-[15px] font-medium text-gold-800">{place.note}</p>}
              <Facts place={place} />
              {place.comment && <p className="text-[15px] text-sub">{place.comment}</p>}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** 주차 요금 같은 계산 결과입니다. 금액은 모델이 쓴 글이 아니라 코드가 계산한 값입니다. */
function ToolResult({ tool }: { tool: ToolUse }) {
  return (
    <section aria-label={tool.title} className={`${CARD} px-6 py-5`}>
      <strong className="text-lg">
        {tool.title}, {tool.condition}
      </strong>
      <dl className="mt-3 flex flex-col gap-3 text-base leading-normal">
        {tool.rows.map((row) => (
          <div key={row.name} className="grid grid-cols-[1fr_auto] gap-x-4">
            <dt className="min-w-0 break-keep">{row.name}</dt>
            <dd className="text-right font-bold">{row.value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-[13px] text-sub">{tool.note}</p>
    </section>
  );
}

type Props = {
  reply: ChatReply;
  today: string;
  canPick: boolean; // 지난 대화의 장소 고르기 버튼은 누를 수 없습니다
  onSource: (source: Source) => void;
};

export function ChatAnswer({ reply, today, canPick, onSource }: Props) {
  if (reply.isError) {
    return (
      <p role="alert" className="rounded-3xl bg-gold-100 px-6 py-4">
        {reply.text}
      </p>
    );
  }
  // 이름이 같은 출처는 버튼 하나로 묶고, 누르면 그중 첫 번째를 보여 줍니다.
  const chips = reply.sources.filter(({ label }, index, all) => all.findIndex((source) => source.label === label) === index);
  const { options } = reply;

  return (
    <div className="flex flex-col gap-3.5 text-[17px] leading-[1.75]">
      <div className="flex max-w-[40em] flex-col gap-2">
        <AnswerText text={reply.text}>
          {chips.map((source) => (
            <button
              key={source.label}
              type="button"
              onClick={() => onSource(source)}
              aria-label={`출처 보기: ${source.label}`}
              className="ml-2 inline-flex min-h-7 items-center rounded-full bg-gold-100 px-3 align-[2px] text-[13px] leading-none font-medium text-gold-900 hover:bg-gold-200"
            >
              {source.label}
            </button>
          ))}
        </AnswerText>
      </div>
      {reply.wiki && (
        <aside aria-label="위키 출처" className="space-y-2 border-t border-gold-200 pt-2 text-[13px] leading-relaxed text-gold-900">
          <p>사용한 도구: <strong>{reply.wiki.tool}</strong></p>
          {reply.wiki.documents.map(({ filename, sources }) => (
            <div key={filename} className="wrap-anywhere">
              <p className="font-semibold">참고 문서 · {filename}</p>
              {sources.map(({ links, checked }) => (
                <p key={links.map((link) => link.url).join()}>
                  {links.map(({ label, url }) => (
                    <a key={url} href={url} target="_blank" rel="noopener noreferrer"
                      className="mr-2 underline underline-offset-2 hover:text-gold-700">{label}</a>
                  ))}
                  <span>확인한 날 {checked}</span>
                </p>
              ))}
            </div>
          ))}
        </aside>
      )}
      {/* 이 기능을 넣기 전에 저장한 대화에는 tools가 없습니다. */}
      {reply.tools?.map((tool) => <ToolResult key={tool.title + tool.condition} tool={tool} />)}
      {reply.place && <PlaceResult place={reply.place} />}
      {reply.access && (
        <div className={`${CARD} px-6 py-5 text-base`}>
          <strong className="text-lg">{reply.access.name}</strong>
          <div className="mt-3">
            <AccessTopics access={reply.access} only={reply.access.topics} />
          </div>
          <Link href={`/places/${reply.access.code}`} className={`${MORE} mt-4 inline-block text-[15px]`}>
            장소 자세히 보기
          </Link>
        </div>
      )}
      {reply.ranking.length > 0 && <Ranking places={reply.ranking} rankedBy={reply.rankedBy} />}
      {[reply.place, ...reply.ranking].some((place) => place && placePhotos(place).length > 0) && <PhotoCredit />}
      {reply.events.length > 0 && (
        <div>
          <EventList events={reply.events} today={today} />
          {reply.eventTotal > reply.events.length && (
            <p className="mt-2 text-[15px] text-sub">
              이 밖에 {reply.eventTotal - reply.events.length}개가 더 있어요. 장소나 날짜를 좁혀 물어보면 더 잘 찾아 드려요.
            </p>
          )}
        </div>
      )}
      {options && canPick && (
        <div role="group" aria-label="장소 고르기" className="flex flex-wrap gap-2">
          {options.places.map((place) => (
            <button
              key={place.code}
              type="button"
              onClick={() =>
                ask(place.name, { ...options.task, chosen: { ...options.task.chosen, [options.name]: place.code } })
              }
              className="min-h-11 rounded-full bg-gold-100 px-5 text-base font-medium hover:bg-gold-200"
            >
              {place.name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

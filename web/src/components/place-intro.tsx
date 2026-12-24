import intros from "@/lib/place-intro.json";

const INTROS: Record<string, string> = intros;

/** 한국관광공사 소개 글의 사실을 짧게 정리한 글입니다. 글이 없는 장소에는 아무것도 보여 주지 않습니다. */
export function PlaceIntro({ code }: { code: string }) {
  const intro = INTROS[code];
  if (!intro) return null;

  return (
    <div className="mb-11">
      <p className="max-w-[38em] text-[17px] leading-loose">{intro}</p>
      <p className="mt-1.5 text-[13px] text-sub">
        <a href="https://korean.visitkorea.or.kr" target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-ink">
          한국관광공사
        </a>
        의 소개를 바탕으로 정리했어요
      </p>
    </div>
  );
}

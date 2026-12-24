/** 공공누리 제1유형은 출처를 밝히면 쓸 수 있습니다. 장소 사진이 나오는 화면마다 넣습니다. */
export function PhotoCredit({ className = "" }: { className?: string }) {
  return (
    <p className={`text-[13px] text-sub ${className}`}>
      장소 사진 출처:{" "}
      <a href="https://phoko.visitkorea.or.kr" target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-ink">
        한국관광공사
      </a>
      , 공공누리 제1유형
    </p>
  );
}

import { useEffect, useRef } from "react";

const FADE_SECONDS = 0.8;

export type Frame = {
  context: CanvasRenderingContext2D;
  width: number;
  height: number;
  /** 초 단위의 지금 시각과, 앞 장면에서 지난 시간입니다. */
  now: number;
  step: number;
  /** 전체의 진하기(0~1)입니다. 입자마다 곱합니다. */
  shown: number;
};

type Scene = {
  resize: (width: number, height: number) => void;
  draw: (frame: Frame) => void;
};

export const between = ([min, max]: readonly [number, number]) => min + Math.random() * (max - min);

/** 눈비가 사진 위에서 흰색이 되고, 비가 닿아 튀는 자리입니다. 사진은 data-weather="photo", 카드와 버튼은 "surface"입니다. */
export const weatherPhoto = () => document.querySelector<HTMLElement>('[data-weather="photo"]');
export const weatherSurfaces = () => [...document.querySelectorAll<HTMLElement>("[data-weather]")];

export const isInside = (area: DOMRect | undefined, x: number, y: number) =>
  area !== undefined && x > area.left && x < area.right && y > area.top && y < area.bottom;

/**
 * 화면 전체를 덮는 캔버스에 비나 눈을 그립니다. makeScene은 컴포넌트 밖에 둔 함수여야 합니다.
 * 소개 다음 구역(보통 시간대별 혼잡도)부터는 읽는 데 방해되지 않게 서서히 사라지고, 위로 돌아오면 다시 내립니다.
 */
export function useParticleCanvas(makeScene: (canvas: HTMLCanvasElement) => Scene) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;

    const scene = makeScene(canvas);
    const isStill = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let width = 0;
    let height = 0;
    let frame = 0;
    let last = 0;
    let isReading = false; // 소개 다음 구역을 읽고 있는지
    let shown = 1; // 0이면 그리기를 멈춥니다

    const draw = (time: number) => {
      const now = time / 1000;
      const step = last ? Math.min(now - last, 0.05) : 0; // 다른 탭에 다녀와도 한꺼번에 떨어지지 않게 합니다
      last = now;
      const change = isStill ? 1 : step / FADE_SECONDS;
      shown = isReading ? Math.max(shown - change, 0) : Math.min(shown + change, 1);

      context.clearRect(0, 0, width, height);
      scene.draw({ context, width, height, now, step: isStill ? 0 : step, shown });
      if (!isStill && !(isReading && shown === 0)) frame = requestAnimationFrame(draw);
    };
    const redraw = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(draw);
    };

    const sizing = new ResizeObserver(() => {
      const ratio = Math.min(window.devicePixelRatio, 2);
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      canvas.width = width * ratio;
      canvas.height = height * ratio;
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      scene.resize(width, height);
      redraw();
    });
    sizing.observe(canvas);

    // 구역의 위쪽이 화면 가운데를 넘으면 읽는 중으로 봅니다. 위로 넉넉히 넓혀, 메뉴를 눌러 한 번에 지나쳐도 알아챕니다.
    const reading = new IntersectionObserver(
      ([entry]) => {
        isReading = entry.isIntersecting;
        redraw();
      },
      { rootMargin: "100000px 0px -50% 0px" },
    );
    const next = document.querySelector("#about")?.nextElementSibling;
    if (next) reading.observe(next);

    return () => {
      sizing.disconnect();
      reading.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [makeScene]);

  return ref;
}

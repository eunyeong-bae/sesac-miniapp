"use client";

import { between, isInside, useParticleCanvas, weatherPhoto, type Frame } from "./particle-canvas";

/** 먼 눈은 잘고 느리고, 가까운 눈은 크고 흐릿하고 빠릅니다. 크기는 px, 빠르기는 1초에 움직이는 px입니다. */
const DEPTHS = [
  { share: 0.6, size: [2.2, 3.8], speed: [14, 24], sway: [5, 12], alpha: [0.6, 0.9], isSoft: false },
  { share: 0.32, size: [4, 6.5], speed: [24, 38], sway: [10, 20], alpha: [0.8, 1], isSoft: false },
  { share: 0.08, size: [10, 17], speed: [40, 56], sway: [16, 30], alpha: [0.5, 0.75], isSoft: true },
] as const;

const AREA_PER_FLAKE = 2100; // 화면 넓이(px²)마다 눈송이 하나
const MAX_FLAKES = 320;

function makeFlake(index: number, width: number, height: number) {
  const at = (index * 0.618) % 1; // 눈송이 수가 바뀌어도 먼 눈과 가까운 눈의 비율이 같습니다
  const depth = at < DEPTHS[0].share ? 0 : at < DEPTHS[0].share + DEPTHS[1].share ? 1 : 2;
  const { size, speed, sway, alpha } = DEPTHS[depth];
  return {
    depth,
    x: Math.random() * width,
    y: Math.random() * height,
    size: between(size),
    speed: between(speed),
    sway: between(sway),
    alpha: between(alpha),
    pace: between([0.3, 0.8]), // 흔들리는 빠르기
    phase: Math.random() * Math.PI * 2,
  };
}

/** 가장자리가 부드러운 눈송이 그림입니다. 한 번만 그려 두고 크기를 바꿔 찍습니다. */
function makeSprite(color: string, isSoft: boolean) {
  const sprite = document.createElement("canvas");
  sprite.width = sprite.height = 32;
  const context = sprite.getContext("2d");
  if (!context) return sprite;
  const edge = context.createRadialGradient(16, 16, isSoft ? 0 : 9, 16, 16, 16);
  edge.addColorStop(0, "#000");
  edge.addColorStop(1, "transparent");
  context.fillStyle = edge;
  context.fillRect(0, 0, 32, 32);
  context.globalCompositeOperation = "source-in";
  context.fillStyle = color;
  context.fillRect(0, 0, 32, 32);
  return sprite;
}

function makeScene(canvas: HTMLCanvasElement) {
  const sprites = [getComputedStyle(canvas).color, "#fff"].map((color) => DEPTHS.map(({ isSoft }) => makeSprite(color, isSoft)));
  const photo = weatherPhoto();
  const flakes: ReturnType<typeof makeFlake>[] = [];

  return {
    resize(width: number, height: number) {
      const count = Math.min(Math.round((width * height) / AREA_PER_FLAKE), MAX_FLAKES);
      while (flakes.length < count) flakes.push(makeFlake(flakes.length, width, height));
      flakes.length = count;
    },

    draw({ context, width, height, now, step, shown }: Frame) {
      const wind = 5 * Math.sin(now / 9) + 3 * Math.sin(now / 4);
      const area = photo?.getBoundingClientRect();
      for (const flake of flakes) {
        flake.y += flake.speed * step * (1 + 0.2 * Math.sin(now * flake.pace * 1.7 + flake.phase));
        flake.x += wind * (flake.depth + 1) * 0.6 * step;
        if (flake.y > height + 16) {
          flake.y = -16;
          flake.x = Math.random() * width;
        }
        if (flake.x > width + 32) flake.x = -32;
        else if (flake.x < -32) flake.x = width + 32;

        const x = flake.x + Math.sin(now * flake.pace + flake.phase) * flake.sway;
        context.globalAlpha = flake.alpha * shown;
        context.drawImage(sprites[isInside(area, x, flake.y) ? 1 : 0][flake.depth], x - flake.size / 2, flake.y - flake.size / 2, flake.size, flake.size);
      }
    },
  };
}

/** 화면 전체에 내리는 눈입니다. 흰 바탕에서는 옅은 하늘색, 사진 위에서는 흰색으로 그립니다. */
export function Snowfall() {
  const ref = useParticleCanvas(makeScene);
  return <canvas ref={ref} className="size-full text-snow-flake" />;
}

const TOP = "M0 24C0 18 6 15 15 14C32 12 42 5 68 3C96 1 112 7 134 9C156 11 172 12 190 9C212 5 230 6 250 10C270 14 290 13 308 8C328 3 348 4 364 9C378 13 393 13 397 18C399 20 400 22 400 24";
const FLAT = {
  box: "0 0 400 24",
  edge: TOP,
  snow: `${TOP}C396 20 384 18 366 17C344 15 330 18 306 18C282 18 268 21 246 20C222 19 206 16 182 18C156 20 138 20 112 17C84 14 62 16 40 18C22 20 6 20 0 24Z`,
};
/** 지름 60px인 둥근 버튼의 위쪽을 감쌉니다. */
const DOME = {
  box: "0 0 60 22",
  edge: "M7 17C7 8 17 1 30 1C44 1 53 9 53 17C53 21 48 21 46 18C43 14 40 17 37 15C33 13 29 16 25 14C21 13 18 16 15 18C12 21 7 21 7 17Z",
  snow: "M7 16C7 8 17 1 30 1C44 1 53 9 53 16C52 18 49 17 46 14C43 11 40 14 37 12C33 10 29 13 25 11C21 10 18 13 15 15C12 17 8 18 7 16Z",
};

/** 위에 소복이 쌓인 눈입니다. 화면에 눈이 내리고 있을 때(data-snow)만 globals.css가 보여 줍니다. */
export function SnowCap({ isRound = false, className }: { isRound?: boolean; className: string }) {
  const { box, edge, snow } = isRound ? DOME : FLAT;
  return (
    <svg aria-hidden="true" viewBox={box} preserveAspectRatio="none" className={`snow-cap pointer-events-none absolute ${className}`}>
      {/* 바닥 쪽의 그늘과, 흰 바탕에서도 보이게 하는 위쪽 테두리입니다. */}
      <path d={edge} vectorEffect="non-scaling-stroke" className="fill-snow-shade stroke-snow-edge" />
      <path d={snow} className="fill-snow" />
    </svg>
  );
}

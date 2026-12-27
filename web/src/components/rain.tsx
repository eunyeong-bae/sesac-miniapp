"use client";

import { between, isInside, useParticleCanvas, weatherPhoto, weatherSurfaces, type Frame } from "./particle-canvas";

/** 먼 비는 가늘고 옅고 느립니다. 가까운 비는 사진, 카드, 버튼의 위쪽에 닿아 튑니다. 단위는 px이고 빠르기는 1초 기준입니다. */
const DEPTHS = [
  { width: 1.5, length: [14, 22], speed: [170, 220], alpha: [0.4, 0.6], lands: false },
  { width: 2.4, length: [24, 36], speed: [250, 320], alpha: [0.65, 0.9], lands: true },
] as const;

const AREA_PER_DROP = 10000; // 화면 넓이(px²)마다 빗줄기 하나
const MAX_DROPS = 100;
const GRAVITY = 260;

type Drop = { depth: number; x: number; y: number; length: number; speed: number; alpha: number; floor: number | null };
type Bead = { x: number; y: number; speedX: number; speedY: number; size: number; age: number; life: number };

function makeDrop(index: number): Drop {
  const depth = index % 5 < 3 ? 0 : 1;
  const { length, speed, alpha } = DEPTHS[depth];
  return { depth, x: 0, y: 0, length: between(length), speed: between(speed), alpha: between(alpha), floor: null };
}

/** 꼬리는 옅고 머리로 갈수록 진한 빗줄기 그림입니다. */
function makeSprite(color: string) {
  const sprite = document.createElement("canvas");
  sprite.width = 8;
  sprite.height = 64;
  const context = sprite.getContext("2d");
  if (!context) return sprite;
  const fade = context.createLinearGradient(0, 0, 0, 64);
  fade.addColorStop(0, "transparent");
  fade.addColorStop(1, "#000");
  context.fillStyle = fade;
  context.beginPath();
  context.moveTo(4, 0);
  context.lineTo(8, 60);
  context.arc(4, 60, 4, 0, Math.PI);
  context.fill();
  context.globalCompositeOperation = "source-in";
  context.fillStyle = color;
  context.fillRect(0, 0, 8, 64);
  return sprite;
}

/** 모서리가 둥근 요소에서 x 자리의 윗면 높이입니다. 요소 밖이면 null입니다. */
function topAt(area: DOMRect, radius: number, x: number) {
  if (x <= area.left || x >= area.right) return null;
  const round = Math.min(radius, area.height / 2, area.width / 2);
  const inset = round - Math.min(x - area.left, area.right - x, round); // 모서리 안쪽으로 들어온 만큼
  return area.top + round - Math.sqrt(round * round - inset * inset);
}

function makeScene(canvas: HTMLCanvasElement) {
  const color = getComputedStyle(canvas).color;
  const sprites = [makeSprite(color), makeSprite("#fff")];
  const photo = weatherPhoto();
  const surfaces = weatherSurfaces().map((element) => ({ element, radius: parseFloat(getComputedStyle(element).borderTopLeftRadius) || 0 }));
  const drops: Drop[] = [];
  let beads: Bead[] = [];

  const splash = (x: number, y: number) => {
    for (const side of [-1, 1]) {
      beads.push({ x, y, speedX: side * between([8, 26]), speedY: -between([38, 68]), size: between([0.8, 1.4]), age: 0, life: between([0.35, 0.5]) });
    }
  };

  return {
    resize(width: number, height: number) {
      const count = Math.min(Math.round((width * height) / AREA_PER_DROP), MAX_DROPS);
      while (drops.length < count) {
        const drop = makeDrop(drops.length);
        drops.push({ ...drop, x: Math.random() * width * 1.15, y: Math.random() * height });
      }
      drops.length = count;
    },

    draw({ context, width, height, now, step, shown }: Frame) {
      const slant = 0.09 + 0.025 * Math.sin(now / 7); // 바람에 기울어진 정도입니다. 천천히 바뀝니다
      const area = photo?.getBoundingClientRect();
      const tops = surfaces.map(({ element, radius }) => ({ area: element.getBoundingClientRect(), radius }));

      context.save();
      context.transform(1, 0, -slant, 1, 0, 0); // 모두 같은 방향으로 기울입니다. 화면의 x는 drop.x - slant * y입니다
      for (const drop of drops) {
        const before = drop.y;
        drop.y += drop.speed * step;
        const x = drop.x - slant * drop.y;

        if (DEPTHS[drop.depth].lands && drop.floor === null) {
          for (const surface of tops) {
            const top = topAt(surface.area, surface.radius, x);
            if (top !== null && before < top && drop.y >= top) {
              drop.floor = top;
              splash(x, top);
              break;
            }
          }
        }

        const tail = drop.y - drop.length;
        const head = Math.min(drop.y, drop.floor ?? Infinity); // 닿은 빗줄기는 머리부터 사라집니다
        if (tail > height || tail >= head) {
          // 중간에 닿은 비는 끝까지 떨어졌을 만큼 쉬었다 옵니다. 바로 돌아오면 사진 위쪽에만 비가 몰립니다.
          drop.y = -Math.random() * 60 - (drop.floor === null ? 0 : height - drop.floor);
          drop.x = Math.random() * (width + slant * height);
          drop.floor = null;
          continue;
        }
        const size = DEPTHS[drop.depth].width;
        context.globalAlpha = drop.alpha * shown;
        context.drawImage(sprites[isInside(area, x, head - 1) ? 1 : 0], drop.x - size / 2, tail, size, head - tail);
      }
      context.restore();

      beads = beads.filter((bead) => (bead.age += step) < bead.life);
      context.fillStyle = color;
      for (const bead of beads) {
        bead.speedY += GRAVITY * step;
        bead.x += bead.speedX * step;
        bead.y += bead.speedY * step;
        context.globalAlpha = (1 - bead.age / bead.life) * shown;
        context.beginPath();
        context.arc(bead.x, bead.y, bead.size, 0, Math.PI * 2);
        context.fill();
      }
    },
  };
}

/** 화면 전체에 내리는 비입니다. 움직임을 줄이는 설정에서는 멈춘 빗줄기가 어색해 숨깁니다. */
export function Rainfall() {
  const ref = useParticleCanvas(makeScene);
  return <canvas ref={ref} className="size-full text-rain motion-reduce:hidden" />;
}

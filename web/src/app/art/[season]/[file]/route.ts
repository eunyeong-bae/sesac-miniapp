import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import { cacheLife } from "next/cache";
import { isSeason, paintSvg, PALETTES, type Season } from "@/lib/season";

const FOLDER = join(process.cwd(), "public/art");

/** 계절마다 삽화를 미리 만들어 둡니다. 원본은 public/art의 가을 그림 하나입니다. */
export async function generateStaticParams() {
  const files = (await readdir(FOLDER)).filter((file) => file.endsWith(".svg"));
  return Object.keys(PALETTES).flatMap((season) => files.map((file) => ({ season, file })));
}

async function paint(season: Season, file: string) {
  "use cache";
  cacheLife("max");
  try {
    return paintSvg(await readFile(join(FOLDER, file), "utf-8"), season);
  } catch {
    return null; // 없는 그림
  }
}

export async function GET(_request: Request, { params }: RouteContext<"/art/[season]/[file]">) {
  const { season, file } = await params;
  // 파일 이름 모양을 확인해 다른 폴더의 파일을 읽지 못하게 합니다.
  const svg = isSeason(season) && /^[a-z0-9-]+\.svg$/.test(file) ? await paint(season, file) : null;
  if (!svg) return new Response("그림을 찾을 수 없습니다.", { status: 404 });
  return new Response(svg, { headers: { "Content-Type": "image/svg+xml", "Cache-Control": "public, max-age=86400" } });
}

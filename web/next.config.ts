import { existsSync, readFileSync } from "node:fs";
import { parseEnv } from "node:util";
import type { NextConfig } from "next";

/** 내 컴퓨터에서는 저장소 맨 위 .env에서 지도 키 하나만 읽습니다. 다른 키는 읽지 않습니다. 배포할 때는 Vercel 환경 변수를 씁니다. */
const ROOT_ENV = "../.env";
const mapKey =
  process.env.NEXT_PUBLIC_KAKAO_MAP_KEY ??
  (existsSync(ROOT_ENV) ? parseEnv(readFileSync(ROOT_ENV, "utf8")).NEXT_PUBLIC_KAKAO_MAP_KEY : undefined);

const nextConfig: NextConfig = {
  env: { NEXT_PUBLIC_KAKAO_MAP_KEY: mapKey },
  cacheComponents: true,
  partialPrefetching: true,
  images: {
    // 한국관광공사 장소 사진입니다. 화면 크기에 맞게 줄여서 보여 주고, 줄인 사진은 한 달 동안 다시 씁니다.
    remotePatterns: [
      { protocol: "https", hostname: "tong.visitkorea.or.kr", pathname: "/cms/**", search: "" },
      { protocol: "https", hostname: "tong.visitkorea.or.kr", pathname: "/cms2/website/**", search: "" },
    ],
    minimumCacheTTL: 60 * 60 * 24 * 31,
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;

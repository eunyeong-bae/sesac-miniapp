import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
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

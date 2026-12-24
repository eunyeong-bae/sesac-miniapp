import type { Metadata } from "next";
import { cacheLife } from "next/cache";
import localFont from "next/font/local";
import { Suspense } from "react";
import { ChatWidget } from "@/components/chat-widget";
import { SeasonProvider } from "@/components/season";
import { SiteFooter } from "@/components/site-footer";
import { seasonColors, seasonOf } from "@/lib/season";
import "./globals.css";

const spoqa = localFont({
  src: [
    { path: "../fonts/SpoqaHanSansNeo-Regular.woff2", weight: "400" },
    { path: "../fonts/SpoqaHanSansNeo-Medium.woff2", weight: "500" },
    { path: "../fonts/SpoqaHanSansNeo-Bold.woff2", weight: "700" },
  ],
  variable: "--font-spoqa",
});

export const metadata: Metadata = {
  title: { default: "서울 나들이 타이밍", template: "%s | 서울 나들이 타이밍" },
  description: "서울 121곳의 실시간 혼잡도와 날씨로 지금 가기 좋은 곳과 시간을 알려 드려요.",
};

/** 화면 틀은 미리 만들어 두므로, 계절은 한 시간마다 다시 확인합니다. */
async function getSeason() {
  "use cache";
  cacheLife("hours");
  return seasonOf(new Date());
}

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const season = await getSeason();
  return (
    <html lang="ko" data-scroll-behavior="smooth" className={spoqa.variable} style={seasonColors(season)}>
      <body className="flex min-h-dvh flex-col bg-white font-sans text-ink antialiased">
        <SeasonProvider season={season}>
          <div className="flex-1">{children}</div>
          <SiteFooter />
          <Suspense fallback={null}>
            <ChatWidget />
          </Suspense>
        </SeasonProvider>
      </body>
    </html>
  );
}

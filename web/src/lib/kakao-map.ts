import type { Point } from "./home";

/** 카카오맵 JavaScript API에서 쓰는 부분만 적은 타입입니다. https://apis.map.kakao.com/web/documentation/ */
type LatLng = { getLat(): number; getLng(): number };
type LatLngBounds = { extend(position: LatLng): void };
export type KakaoMap = {
  setCenter(position: LatLng): void;
  panTo(position: LatLng): void;
  setBounds(bounds: LatLngBounds, top: number, right: number, bottom: number, left: number): void;
  getLevel(): number;
  setLevel(level: number, options?: { animate: boolean }): void;
  relayout(): void;
};
type Overlay = { setMap(map: KakaoMap | null): void };
type MapOptions = { center: LatLng; level: number; scrollwheel: boolean };
type OverlayOptions = {
  map: KakaoMap;
  position: LatLng;
  content: HTMLElement;
  xAnchor: number;
  yAnchor: number;
  zIndex: number;
  clickable: boolean;
};
type KakaoMaps = {
  load(callback: () => void): void;
  LatLng: new (lat: number, lng: number) => LatLng;
  LatLngBounds: new () => LatLngBounds;
  Map: new (element: HTMLElement, options: MapOptions) => KakaoMap;
  CustomOverlay: new (options: OverlayOptions) => Overlay;
  event: {
    addListener(target: KakaoMap, type: string, handler: () => void): void;
    removeListener(target: KakaoMap, type: string, handler: () => void): void;
  };
};

declare global {
  interface Window {
    kakao?: { maps: KakaoMaps };
  }
}

const KEY = process.env.NEXT_PUBLIC_KAKAO_MAP_KEY;

let loading: Promise<KakaoMaps> | null = null;

/** 지도가 필요할 때 한 번만 불러옵니다. 실패하면 다음에 다시 시도합니다. */
export function loadKakaoMaps() {
  loading ??= new Promise<KakaoMaps>((resolve, reject) => {
    if (!KEY) return reject(new Error("NEXT_PUBLIC_KAKAO_MAP_KEY가 없습니다."));
    const script = document.createElement("script");
    script.src = `https://dapi.kakao.com/v2/maps/sdk.js?appkey=${KEY}&autoload=false`;
    script.onload = () => {
      const maps = window.kakao?.maps;
      if (maps) maps.load(() => resolve(maps));
      else reject(new Error("카카오맵을 시작하지 못했습니다."));
    };
    script.onerror = () => {
      script.remove();
      reject(new Error("카카오맵을 불러오지 못했습니다. 키와 등록한 도메인을 확인하세요."));
    };
    document.head.append(script);
  }).catch((error) => {
    loading = null;
    throw error;
  });
  return loading;
}

/** 지도를 만든 뒤에만 부릅니다. */
export function kakaoMaps() {
  if (!window.kakao) throw new Error("카카오맵을 아직 불러오지 않았습니다.");
  return window.kakao.maps;
}

export const toLatLng = ({ lat, lng }: Point) => new (kakaoMaps().LatLng)(lat, lng);

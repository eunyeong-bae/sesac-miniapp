import { placeArt, placePhotos } from "@/lib/place-art";
import type { Place } from "@/lib/types";
import { PhotoCredit } from "./photo-credit";
import { Art } from "./season";
import { SnowCap } from "./snow";

/** 그림이 다섯 장이면 격자로, 그보다 적으면 첫 장만 넓은 띠로 보여 줍니다. 사진이 없는 장소는 삽화를 씁니다. */
export function PlacePhotos({ place }: { place: Pick<Place, "code" | "name" | "category"> }) {
  const photos = placePhotos(place);
  const art = placeArt(place);
  const images = photos.length ? photos : art;
  const alt = photos.length ? `${place.name} 사진` : "";
  const fallback = (index: number) => art[index % art.length];

  return (
    <div className="mt-5">
      {/* 사진까지 감싸면 내리는 눈이 사진 뒤로 가므로, 쌓인 눈만 따로 둡니다. */}
      <div className="relative">
        <SnowCap className="-bottom-0.5 left-[18px] h-6 w-[calc(100%-36px)]" />
      </div>
      {images.length < 5 ? (
        <Art
          src={images[0]}
          fallback={fallback(0)}
          alt={alt}
          width={480}
          height={360}
          sizes="(min-width: 1200px) 1160px, 100vw"
          priority
          data-weather="photo"
          className="h-[230px] w-full rounded-[28px] bg-gold-100 object-cover sm:h-[340px]"
        />
      ) : (
        <div data-weather="photo" className="grid grid-cols-2 grid-rows-[230px_120px_120px] gap-2.5 overflow-hidden rounded-[28px] sm:grid-cols-[2fr_1fr_1fr] sm:grid-rows-[196px_196px]">
          {images.slice(0, 5).map((src, index) => (
            <Art
              key={src}
              src={src}
              fallback={fallback(index)}
              alt={index === 0 ? alt : ""}
              width={480}
              height={360}
              sizes={index === 0 ? "(min-width: 640px) 580px, 100vw" : "(min-width: 640px) 290px, 50vw"}
              priority={index === 0}
              className={`h-full w-full bg-gold-100 object-cover ${index === 0 ? "col-span-2 sm:col-span-1 sm:row-span-2" : ""}`}
            />
          ))}
        </div>
      )}
      {photos.length > 0 && <PhotoCredit className="relative z-1 mt-2.5" />}
    </div>
  );
}

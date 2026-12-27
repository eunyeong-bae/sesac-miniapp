"""서울시 데이터를 API 응답 모양으로 바꿉니다. 판정은 모두 core.py가 합니다."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import core
from schemas import (
    Bikes,
    BikeSpot,
    Congestion,
    Event,
    ForecastHour,
    Parking,
    ParkingLot,
    PlaceDetail,
    PlaceNow,
    Recommendation,
    Road,
    Station,
    Visit,
    Weather,
)

LEVELS = ("여유", "보통", "약간 붐빔", "붐빔")


def today():
    return datetime.now(ZoneInfo("Asia/Seoul")).date()


def _text(value):
    text = str(value or "").replace("，", ",").strip()
    return text if text not in ("", "-", "None") else None


def _https(value):
    """https 주소만 화면에 넘깁니다."""
    text = _text(value)
    return text if text and text.startswith("https://") else None


def build_events(citydata, on):
    """끝나지 않은 행사를 진행 중인 것부터, 그 안에서는 먼저 끝나는 순서로 돌려줍니다."""
    events = {}
    raw_events = citydata.get("EVENT_STTS")
    for item in raw_events if isinstance(raw_events, list) else []:
        title = _text(item.get("EVENT_NM"))
        try:
            start, end = (date.fromisoformat(day.strip()) for day in str(item.get("EVENT_PERIOD")).split("~"))
        except ValueError:
            continue
        if not title or end < on:
            continue
        events[title] = Event(
            title=title,
            venue=_text(item.get("EVENT_PLACE")) or "",
            start=start,
            end=end,
            image=_https(item.get("THUMBNAIL")),
            url=_https(item.get("URL")),
        )
    return sorted(events.values(), key=lambda event: (event.start > on, event.end))


def build_stations(stations):
    """같은 역이 호선마다 따로 와서 역 이름으로 합칩니다."""
    merged = {}
    for item in stations:
        station = merged.setdefault(item["역"], Station(name=item["역"], lines=[], elevators=[]))
        if item["호선"] and item["호선"] not in station.lines:
            station.lines.append(item["호선"])
            if "엘리베이터" in item:
                station.elevators.append(f"{item['호선']} {item['엘리베이터']}")
    return list(merged.values())


def build_access(access):
    """core.summarize_access의 결과를 Access 모양으로 바꿉니다. 묻지 않아 빠진 항목은 비워 둡니다."""
    road = access.get("도로")
    parking = access.get("주차") or {}
    bikes = access.get("따릉이") or {}
    return {
        "road": Road(state=road["상태"], speed=road["평균 속도"], message=road["안내"]) if road else None,
        "subway": build_stations(access.get("지하철") or []),
        "parking": Parking(
            count=parking["주차장 수"],
            lots=[
                ParkingLot(name=lot["이름"], address=lot["주소"], fee=lot["요금"], capacity=lot["전체 면수"])
                for lot in parking["목록"]
            ],
        ) if parking.get("목록") else None,
        "bikes": Bikes(
            count=bikes["대여소 수"],
            total=bikes["자전거 합계"],
            spots=[BikeSpot(name=spot["이름"], bikes=spot["자전거"]) for spot in bikes["목록"]],
        ) if bikes.get("목록") else None,
    }


def build_now(place, citydata, on=None):
    """홈 카드 하나에 쓸 지금 상황입니다. citydata가 None이면 불러오지 못한 장소입니다."""
    base = {key: place[key] for key in ("code", "name", "category")}
    if place["name"] == core.BUKCHON:
        base["zone_notice"] = core.ZONE_NOTICE
    if citydata is None:
        return PlaceNow(**base, level=None, good_now=False, best_hour=None, visit_state=None, event_count=0)
    on = on or today()
    summary, forecasts, visit = core.place_status(place["name"], citydata)
    if place["name"] == core.MUSEUM_SITE:
        base["zone_notice"] = visit["안내"]
    level = summary.get("혼잡도 단계")
    best = next((item for item in forecasts if item["추천"]), None)
    return PlaceNow(
        **base,
        level=level if level in LEVELS else None,
        good_now=(
            (core.in_red_zone_hours(core._current_hour()) if place["name"] == core.BUKCHON else core.is_outing_time())
            and level == "여유" and summary.get("강수 형태") == "없음"
            and not (visit and visit["지금 입장 불가"])
        ),
        best_hour=best["시각"].hour if best else None,
        visit_state=(visit["지금 입장 불가"] or summary["관람 상태"]) if visit else None,
        event_count=sum(event.start <= on for event in build_events(citydata, on)),
    )


def build_detail(place, citydata, on=None):
    on = on or today()
    summary, forecasts, visit = core.place_status(place["name"], citydata)
    access = core.summarize_access(place["name"], citydata)
    population = core.first_record(citydata.get("LIVE_PPLTN_STTS"))
    level = summary.get("혼잡도 단계")
    best = next((item for item in forecasts if item["추천"]), None)
    has_weather = any(key in summary for key in ("기온", "강수 형태", "미세먼지 등급", "오늘 비·눈 예보"))

    return PlaceDetail(
        **{key: place[key] for key in ("code", "name", "category")},
        zone_notice=summary.get("구역 안내"),
        congestion=Congestion(
            level=level if level in LEVELS else None,
            message=summary.get("혼잡도 설명"),
            population_max=core._to_int(population.get("AREA_PPLTN_MAX")),
            updated_at=summary.get("인구 정보 기준 시각"),
        ),
        weather=Weather(
            temperature=summary.get("기온"),
            precipitation=summary.get("강수 형태"),
            falling=core.falling_now(summary),
            rain_forecast=summary.get("오늘 비·눈 예보"),
            fine_dust=summary.get("미세먼지 등급"),
            updated_at=summary.get("날씨 정보 기준 시각"),
        ) if has_weather else None,
        recommendation=Recommendation(
            hour=best["시각"].hour, level=best["예측 혼잡도"], reason=summary["추천 이유"]
        ) if best else None,
        visit=Visit(
            state=visit["지금 입장 불가"] or summary["관람 상태"],
            is_open=visit["상태"] is None,
            notice=visit["안내"],
        ) if visit else None,
        forecast=[
            ForecastHour(
                hour=item["시각"].hour,
                is_tomorrow=item["시각"].date() > on,
                level=item["예측 혼잡도"],
                population_max=item["예측 인구 최대"],
                is_recommended=item["추천"],
            )
            for item in forecasts
            if item["예측 혼잡도"] in LEVELS
        ],
        **build_access(access),
        events=build_events(citydata, on),
    )

"""API 응답 모양과 오류 처리를 서울시 API 없이 확인합니다."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import main
from places import build_events, build_stations

client = TestClient(main.app)
PALACE = "POI008"  # 경복궁


def make_citydata():
    hour = datetime.now(main.core.ZoneInfo("Asia/Seoul")).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    hours = [hour + timedelta(hours=offset) for offset in range(1, 4)]
    return {
        "LIVE_PPLTN_STTS": [{
            "AREA_CONGEST_LVL": "보통",
            "AREA_PPLTN_MAX": "1200",
            "FCST_PPLTN": [
                {"FCST_TIME": f"{item:%Y-%m-%d %H:%M}", "FCST_CONGEST_LVL": "여유",
                 "FCST_PPLTN_MIN": "100", "FCST_PPLTN_MAX": "200"}
                for item in hours
            ],
        }],
    }


@pytest.fixture
def citydata(monkeypatch):
    data = make_citydata()
    monkeypatch.setattr(main.core, "get_citydata", lambda code: data)
    return data


def test_places_have_category():
    places = client.get("/places").json()
    assert len(places) == 121
    assert all(place["category"] for place in places)
    assert all(37.4 < place["lat"] < 37.7 and 126.7 < place["lng"] < 127.2 for place in places)


def test_unknown_place_is_404():
    assert client.get("/places/NOPE").status_code == 404


def test_seoul_api_failure_is_503(monkeypatch):
    def fail(code):
        raise main.core.SeoulAPIError("불러오지 못했습니다.")

    monkeypatch.setattr(main.core, "get_citydata", fail)
    response = client.get(f"/places/{PALACE}")
    assert response.status_code == 503
    assert response.json() == {"detail": "불러오지 못했습니다."}


def test_missing_sections_are_null(citydata):
    body = client.get("/places/POI085").json()
    assert body["congestion"] == {"level": "보통", "message": None, "populationMax": 1200, "updatedAt": None}
    assert [body[key] for key in ("weather", "road", "parking", "bikes", "visit")] == [None] * 5
    assert body["subway"] == body["events"] == []
    assert len(body["forecast"]) == 3


@pytest.mark.parametrize("kind, falling", [
    ("없음", None), ("비", "비"), ("빗방울", "비"), ("눈", "눈"), ("눈날림", "눈"), ("비/눈", "눈"), ("-", None),
])
def test_falling_now(citydata, kind, falling):
    citydata["WEATHER_STTS"] = [{"TEMP": "1.0", "PRECPT_TYPE": kind}]
    assert client.get("/places/POI085").json()["weather"]["falling"] == falling


def test_palace_has_visit_notice(citydata):
    visit = client.get(f"/places/{PALACE}").json()["visit"]
    assert visit["notice"]
    assert visit["isOpen"] is (visit["state"] not in ("쉬는 날", "입장 마감"))


def test_events_drop_finished_and_sort():
    def event(name, period, **extra):
        return {"EVENT_NM": name, "EVENT_PERIOD": period, "EVENT_PLACE": "1관， 2관", **extra}

    events = build_events({"EVENT_STTS": [
        event("예정", "2026-12-31~2027-01-01"),
        event("늦게 끝남", "2026-01-01~2027-12-31"),
        event("어제 끝남", "2026-01-01~2026-12-24"),
        event("오늘 끝남", "2026-01-01~2026-12-25", URL="javascript:alert(1)"),
        event("기간 없음", None),
    ]}, date(2026, 12, 25))
    assert [item.title for item in events] == ["오늘 끝남", "늦게 끝남", "예정"]
    assert events[0].venue == "1관, 2관"
    assert events[0].url is None


def test_stations_merge_lines():
    stations = build_stations([
        {"역": "동대문역", "호선": "1호선"},
        {"역": "동대문역", "호선": "4호선", "엘리베이터": "2대 중 1대 사용 가능"},
        {"역": "동대문역", "호선": "4호선"},
    ])
    assert len(stations) == 1
    assert stations[0].lines == ["1호선", "4호선"]
    assert stations[0].elevators == ["4호선 2대 중 1대 사용 가능"]

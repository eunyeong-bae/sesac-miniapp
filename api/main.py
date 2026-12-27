"""서울 나들이 타이밍 API 서버입니다. 화면(web/)이 이 서버에서 데이터를 받습니다."""
import hmac
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

ROOT_DIR = Path(__file__).resolve().parent.parent
# 내 컴퓨터에서는 맨 위 폴더의 core.py를 씁니다. 배포할 때는 build.py가 api/ 안에 복사한 파일을 씁니다.
if (ROOT_DIR / "core.py").exists():
    sys.path.insert(0, str(ROOT_DIR))
    load_dotenv(ROOT_DIR / ".env")

import core  # noqa: E402
from chat import answer_chat, list_events  # noqa: E402
from limits import LimitReached, is_deployed, use_chat  # noqa: E402
from places import build_detail, build_now  # noqa: E402
from schemas import ChatRequest, ChatResponse, CityEvent, PlaceDetail, PlaceNow, PlacePoint  # noqa: E402

NOW_SECONDS = 300  # 홈 카드의 혼잡도는 5분마다 새로 받습니다
KNOWN_SECONDS = 60  # 이어 묻는 질문에 쓰는 앞 장소의 데이터
# 45곳인 역 주변은 홈에 보여 주지 않아 조회하지 않습니다. 검색으로 찾으면 상세 화면에서 조회합니다.
HIDDEN_CATEGORY = "역 주변"

app = FastAPI(title="서울 나들이 타이밍 API")
PLACES = {place["code"]: place for place in core.load_places()}


@app.exception_handler(core.SeoulAPIError)
def seoul_api_error(request: Request, error: core.SeoulAPIError):
    return JSONResponse({"detail": str(error)}, status_code=503)


@app.exception_handler(LimitReached)
def limit_reached(request: Request, error: LimitReached):
    return JSONResponse({"detail": str(error), "canRetry": error.can_retry}, status_code=429)


def check_proxy(secret):
    """화면 서버를 거치지 않고 부르면 주소를 바꿔 가며 물을 수 있어 막습니다. 내 컴퓨터에서는 비밀값이 없어도 됩니다."""
    expected = os.getenv("CHAT_PROXY_SECRET", "").strip()
    if not expected and is_deployed():
        raise HTTPException(503, "CHAT_PROXY_SECRET 설정이 필요합니다.")
    if expected and not hmac.compare_digest(secret.encode(), expected.encode()):
        raise HTTPException(403, "화면에서만 물어볼 수 있습니다.")


def citydata_or_none(place):
    try:
        return core.get_citydata(place["code"])
    except core.SeoulAPIError:
        return None


def now_or_empty(place):
    try:
        return build_now(place, citydata_or_none(place))
    except core.SeoulAPIError:  # 응답에 혼잡도와 날씨가 모두 없는 장소
        return build_now(place, None)


@lru_cache(maxsize=1)
def places_now(period):
    """period가 바뀔 때마다, 곧 5분마다 새로 조회합니다. 모두 실패하면 기억하지 않도록 오류를 냅니다."""
    shown = [place for place in PLACES.values() if place["category"] != HIDDEN_CATEGORY]
    with ThreadPoolExecutor(max_workers=16) as pool:
        result = list(pool.map(now_or_empty, shown))
    if not any(place.level for place in result):
        raise core.SeoulAPIError("서울시 실시간 데이터를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.")
    return result


@lru_cache(maxsize=128)
def known_summary(code, period):
    place = PLACES[code]
    try:
        return core.place_status(place["name"], core.get_citydata(code))[0]
    except core.SeoulAPIError:
        return None


@app.get("/places")
def list_places() -> list[PlacePoint]:
    return [PlacePoint(**{key: place[key] for key in ("code", "name", "category", "lat", "lng")}) for place in PLACES.values()]


@app.get("/places/now")
def list_places_now() -> list[PlaceNow]:
    return places_now(int(time.time() // NOW_SECONDS))


@app.get("/places/{code}")
def get_place(code: str) -> PlaceDetail:
    place = PLACES.get(code)
    if place is None:
        raise HTTPException(404, "목록에 없는 장소입니다.")
    return build_detail(place, core.get_citydata(code))


@app.get("/events")
def get_events() -> list[CityEvent]:
    return list_events()


@app.post("/chat")
def post_chat(
    request: ChatRequest,
    x_chat_secret: Annotated[str, Header()] = "",
    x_client_address: Annotated[str, Header()] = "",
) -> ChatResponse:
    check_proxy(x_chat_secret)
    if request.messages[-1].role != "user" or not request.messages[-1].text.strip():
        raise HTTPException(422, "질문을 적어 주세요.")
    if len(request.messages[-1].text) > 200:
        raise HTTPException(422, "질문은 200자까지 적을 수 있어요.")
    use_chat(x_client_address)
    return answer_chat(request, PLACES, lambda place: known_summary(place["code"], int(time.time() // KNOWN_SECONDS)))

# CLAUDE.md — 서울 나들이 타이밍 (sesac-miniapp)

AI Innovator 과정(SeSAC) 미니 앱. 서울시 실시간 도시데이터로 "지금 나들이 가기 좋은지"와
"후보 장소 중 어디가 나은지"를 근거와 함께 알려 주는 Streamlit 앱이다.
포트폴리오로 계속 키우는 중이다.

- 배포: Streamlit Community Cloud (main 브랜치 자동 배포)
  https://sesac-miniapp-dinxtpslndzdwd8wegx7af.streamlit.app/
- 새 화면 배포: Vercel (main 브랜치 자동 배포, 2026-12-27부터) https://seoul-nadeuri.vercel.app
  API 서버는 https://sesac-miniapp-api.vercel.app
- 발표 자료: presentation/index.html (Vercel 배포)
- Codex 규칙은 AGENTS.md 에 있다. 같은 규칙을 따른다: @AGENTS.md

## 스택
- Python, uv (pyproject.toml + uv.lock), Streamlit >= 1.67
- LLM: Upstage Solar Mini 4.5 (`solar-mini-4-5`) via LangChain `ChatUpstage` (langchain-upstage)
- 데이터: 서울 열린데이터광장 실시간 도시데이터 API (`citydata`)
- RAG: Supabase pgvector(`langchain-postgres`), 임베딩 `solar-embedding-2`
- requests, python-dotenv, pydantic
- LangGraph(`chat_graph.py`): 챗봇 흐름
- `pydantic`(core.py)과 `openai`(chat_graph.py의 `APIError`)는 직접 import 하지만 pyproject.toml에는 없고
  langchain-upstage를 통해 설치된다
- 새 화면(만드는 중): Next.js 16(`web/`, TypeScript, Tailwind CSS 4) + FastAPI(`api/`). Streamlit 앱은 새 화면이 완성될 때까지 그대로 배포한다

## 새 화면(web/, api/)
- 켜기: `cd api && uv run uvicorn main:app --reload` 다음 `cd web && npm run dev` (http://localhost:3000). 키는 맨 위 `.env`를 쓴다
- 진행 상황: 장소 상세, 홈, 대화, 장소 사진과 소개 글, 지도, Vercel 배포까지 완료. 색 이름은 `gold-*`이고 계절마다 값이 바뀐다
- `api/`는 패키지 목록(`api/pyproject.toml`)을 따로 둔다. Vercel의 Python 한도가 500MB인데 streamlit을 넣으면 552MB다(2026-12-25 측정).
  맨 위 `pyproject.toml`과 같이 쓰는 패키지는 버전을 맞춘다
- 판정은 `core.py`의 `place_status`가 하고 `api/places.py`는 응답 모양만 바꾼다. 화면에서 다시 판정하지 않는다
- `core.py`를 불러 쓰는 파일이 늘면 `api/build.py`의 `SHARED_FILES`에도 더한다. Vercel은 `api/`만 올리므로 배포할 때 복사한다(2026-12-27에 배포된 API에서 확인)
- 응답 모양은 `api/schemas.py`와 `web/src/lib/types.ts` 두 곳에 있다. 함께 고친다
- Next.js 16은 `cacheComponents`를 쓴다. 실시간 데이터는 `"use cache"`와 `cacheLife`로 1분마다 새로 받고, `params`를 읽는 부분은 `<Suspense>`로 감싼다.
  코드를 쓰기 전에 `web/node_modules/next/dist/docs/`에서 확인한다
- API: `GET /places`, `/places/now`(홈 카드, 5분 캐시. "역 주변"을 뺀 76곳), `/places/{code}`, `/events`(끝나지 않은 문화행사), `POST /chat`.
  `/chat`은 `api/chat.py`가 `chat_graph`를 불러 카드, 출처, 이어서 물어볼 말로 바꾼다. 서버에 대화를 저장하지 않으므로 화면이 앞 대화와 `known`(조회한 장소 코드), `task`(고르던 일)를 함께 보낸다
- 홈의 구역 구성과 문장은 `web/src/lib/home.ts`에 있다. 인기 명소 10곳은 직접 고른 목록이고, 배너는 14일 안에 시작하는 축제부터 5개다.
  `내 주변`의 거리는 브라우저에서만 계산하고 위치를 서버로 보내지 않는다
  위치 버튼에는 2km 안에서 가장 가까운 장소 이름을 쓰고(`nearbyName`, 없으면 "내 위치"), 체크 표시와 진한 색, 안내 문구로 적용된 것을 알린다. 이름을 찾는 좌표는 `/places`에만 있다
- 대화 상태는 `web/src/lib/chat-store.ts`가 갖고 `sessionStorage`에 저장한다. 브라우저는 `web/src/app/api/chat/route.ts`를 거쳐 API를 부른다. 질문은 주소에 넣지 않는다
- 입력칸이 든 flex 칸에는 입력칸뿐 아니라 감싸는 `form`에도 `min-w-0`을 준다. Safari는 입력칸의 기본 너비보다 칸을 줄이지 않아 검색창이 화면 끝까지 닿았다(2026-12-27 발생, 크롬에서는 안 보임)
- 분류 메뉴(`category-nav.tsx`)는 768px 미만에서 글자를 아이콘 아래에 두어 여섯 개를 한 줄에 모두 보여 준다. 분류를 더하면 320px에서도 넘치지 않는지 확인한다
- 홈 검색창은 대화가 아니라 검색 결과(`/?q=`, `searchSections`)로 간다. 이름, 분류, 행사 장소에 낱말이 모두 들어 있는 장소와 행사를 보여 주고, 결과가 없을 때만 대화를 권한다
- 플로팅 대화창(`chat-widget.tsx`)은 `layout.tsx`에 있어 화면을 옮겨도 열려 있고, `/chat`에서는 숨는다. 대화 화면과 `conversation.tsx`, 대화 상태를 함께 쓴다.
  640px 미만에서는 화면 전체를 덮는 modal로 열고, 그 안에서 장소로 이동하면 닫는다. 대화창 안에도 들어가는 카드는 화면 너비(`sm:`)가 아니라 칸 너비(`@container`, `@xl:`)로 열 수를 정한다
  아이폰에서 키보드를 열면 대화창 아래로 뒤 화면의 글자가 비쳐서(2026-12-27 발생), 대화창이 다 올라온 뒤 뒤 화면을 `visibility: hidden`으로 숨긴다(`globals.css`)
- Vercel 배포: 프로젝트를 둘로 나눈다. Root Directory가 하나는 `api`, 하나는 `web`이다. 서버 위치는 두 폴더의 `vercel.json`에서 서울(`icn1`)로 정했다(Supabase도 서울).
  환경 변수는 API에 `UPSTAGE_API_KEY`, `SEOUL_API_KEY`, `SUPABASE_DB_URL`, `CHAT_PROXY_SECRET`, 화면에 `API_URL`, `NEXT_PUBLIC_KAKAO_MAP_KEY`, `CHAT_PROXY_SECRET`이다.
  `NEXT_PUBLIC_`으로 시작하는 값은 빌드할 때 들어가므로 바꾸면 다시 배포한다. API가 꺼져 있어도 화면은 빌드된다.
  API는 `build.py`가 `api/` 밖의 파일을 복사하므로 Root Directory 설정의 "Include files outside the root directory"를 끄지 않는다. 배포한 뒤 비밀값 없이 `/chat`을 불러 403이 나오는지 확인한다
- 대화 횟수 제한(`api/limits.py`): `/chat`은 부를 때마다 Solar 요금이 들어 답을 만들기 전에 센다. 한 사람이 1분 6번, 하루 40번, 모두 합쳐 하루 300번이고 넘으면 429를 돌려준다.
  막힌 질문은 세지 않는다(한 사람이 전체 횟수를 다 쓰지 못하게). 사람은 IP로 구분하므로 같은 와이파이는 함께 센다. IP는 저장하지 않고 날마다 바뀌는 해시로 바꾼다
  - Vercel(`VERCEL` 환경 변수)에서는 Supabase의 `outing_chat_usage` 테이블에 세고, 내 컴퓨터나 DB가 안 될 때는 서버 메모리에 센다. 테이블은 `cd api && uv run python prepare_limit.py`로 만들었다(2026-12-27)
  - `CHAT_PROXY_SECRET`을 화면과 API 서버의 Vercel 환경 변수에 같은 값으로 넣는다. API 주소를 직접 불러 IP를 꾸미는 것을 막는다. 없으면 배포한 API는 대화를 받지 않는다(503). 내 컴퓨터에서는 비워 둔다
- 계절 색: 서울 날짜로 3~5월 봄(분홍), 6~8월 여름(초록), 9~11월 가을(노랑, 갈색), 12~2월 겨울(하늘색). 색 표는 `web/src/lib/season.ts`의 `PALETTES` 하나다.
  `layout.tsx`가 `<html>`에 색을 넣고(한 시간마다 다시 확인), 삽화는 `/art/계절/이름.svg`가 `public/art`의 가을 그림을 계절 색으로 바꿔 준다.
  화면에는 색 값을 직접 적지 않고 `gold-*`를 쓰고, 삽화는 `next/image` 대신 `season.tsx`의 `Art`로 보여 준다. 새 삽화는 가을 색 표에 있는 색으로만 그린다.
  색을 고치면 글자 대비 4.5:1과 혼잡도 색(300, 500, 700, 800)의 밝기 순서를 확인한다. 가을 값은 `globals.css`에도 있어 함께 고친다.
  다른 계절은 주소에 `?season=spring`(summer, autumn, winter)을 붙여 미리 본다
- 움직임과 그림자는 `globals.css`의 값(`ease-out`, `ease-in-out`, `ease-drawer`, `shadow-field`, `shadow-pop`)만 쓴다. 버튼은 누르면 저절로 살짝 줄어들고,
  버튼처럼 생긴 링크에는 `data-press`를 붙인다. 줄 전체가 버튼인 목록은 `active:scale-100`으로 끄고 색만 바꾼다.
  구역마다 떠오르는 효과는 넣지 않고, 움직임을 줄이는 설정에서는 이동과 크기 변화를 뺀다
- 장소 상세는 지금 비나 눈이 오면 화면 전체에 내리는 효과를 보여 준다(`weather-effect.tsx`). 비인지 눈인지는 `core.falling_now`가 정한다(섞여 오면 눈).
  입자 층은 `z-0`이고 글자가 있는 부분은 `relative z-1`이라 글자를 가리지 않는다. 비(`rain.tsx`)와 눈(`snow.tsx`)은 저마다 캔버스 하나에 그리고,
  크기 맞추기와 반복, 사라지기는 `particle-canvas.ts`가 함께 맡는다. 색(`rain`, `snow-*`)은 계절 색을 따르지 않고, 사진(`data-weather="photo"`) 위에서는 흰색이다
  - 소개 다음 구역(보통 시간대별 혼잡도)의 위쪽이 화면 가운데를 넘으면 읽기 편하게 서서히 사라지고 그리기도 멈춘다. 위로 돌아오면 다시 내린다. 쌓인 눈은 그대로 둔다
  - 비는 가까운 빗줄기만 사진, 카드, 대화 버튼(`data-weather`)의 윗면에 닿아 튄다. 빗줄기는 느리고 적게 둔다(빠르고 많다는 의견으로 여러 번 줄였다)
  - 쌓인 눈(`SnowCap`)도 같은 세 곳에만 두고, 화면에 `data-snow`가 있을 때만 `globals.css`가 보여 준다
  - CSS `animation`은 이름, 시간, 반복을 한 줄에 적는다. `animation-name`을 따로 적으면 빌드할 때 `infinite`가 빠져 한 번만 움직인다(2026-12-25 발생).
    개발 서버에서는 드러나지 않을 수 있으니 `npm run build` 결과로 확인한다
- 장소 사진: `web/src/lib/place-photos.json`에 장소 코드마다 한국관광공사 사진 주소를 많게는 5개 적어 둔다(121곳 중 68곳, 맨 앞이 대표 사진). 화면은 API를 부르지 않으므로 배포할 때 `TOUR_API_KEY`가 필요 없다.
  사진은 관광사진 정보(`PhotoGalleryService1`)와 국문 관광정보(`KorService2`)에서 찾아 눈으로 보고 골랐다. 이름만으로 고르면 주차장이나 다른 장소가 섞인다.
  고쳐 써도 되는 공공누리 1유형(`cpyrhtDivCd`가 Type1)만 쓴다. 3유형은 변경이 금지라 카드에 맞게 자르지 못한다(암사동 유적, 아차산, 청계산, 송현녹지광장, 청담동, 송리단길).
  장소 그림은 `placeCover`나 `PlacePhotos`로 보여 준다. 사진이 없거나 열리지 않으면 삽화가 나온다. 사진이 나오는 화면에는 `PhotoCredit`으로 출처를 적는다(촬영자 실명은 적지 않는다)
- 장소 소개 글: `web/src/lib/place-intro.json`에 장소 코드마다 두 문장쯤 적어 둔다(121곳 중 69곳). 국문 관광정보(`detailCommon2`의 `overview`)에 있는 사실만 `~요` 말투로 직접 정리했다.
  원문을 그대로 쓰지 않는다. 길이와 말투가 제각각이고 배우 이름이나 오래된 시설 이야기가 섞여 있다. 운영 시간과 요금은 적지 않는다(바뀌면 틀린 안내가 된다). 글이 없는 장소는 `PlaceIntro`가 아무것도 보여 주지 않는다
- 지도: 카카오맵 JavaScript API. 키는 `NEXT_PUBLIC_KAKAO_MAP_KEY`이고 `next.config.ts`가 맨 위 `.env`에서 이 키 하나만 읽는다(배포할 때는 Vercel 환경 변수).
  브라우저에 보이는 키라서 카카오디벨로퍼스에 등록한 도메인에서만 작동한다. `http://localhost:3000`과 `https://seoul-nadeuri.vercel.app`을 등록했으므로 다른 포트나 미리보기 주소에서는 401이 난다.
  웹 지도는 하루 30만 건까지 무료이고, 개발자 계정에서 카카오맵을 처음 켠 앱에만 적용된다(2026-12-27 확인)
  - `kakao-map.tsx`의 `useKakaoMap`이 지도가 화면에 가까워졌을 때만 불러온다. 뒤에 열린 탭에서는 화면이 그려질 때까지 기다린다. 핀은 `MapPin`에 React 요소를 넣어 그려서 계절 색을 그대로 쓴다
  - 장소 상세의 작은 지도(`place-map.tsx`)는 휴대폰에서 터치를 받지 않는다(`pointer-coarse:pointer-events-none`). 카카오맵이 터치를 가로채 페이지가 내려가지 않기 때문이고, `draggable: false`로는 막히지 않는다
  - 홈 지도(`home-map.tsx`)는 주소의 `view=map`으로 켜고, 고른 장소는 `place=코드`로 적어 장소를 보고 돌아와도 그 자리가 나온다. 장소가 있는 분류(전체, 공원, 고궁, 박물관)에서만 쓴다
  - 좌표는 입구가 아니라 주변의 가운데 값이라 상세 지도에 "대략적인 위치"라고 적는다
- 행사 포스터는 서울시 서버의 주소를 그대로 쓴다(`unoptimized`). 그림이 없으면 삽화로 바꾼다
- 확인: `cd api && uv run pytest`, `cd web && npm run lint && npm run build`

## 폴더 구조
- `app.py`: 엔트리. `st.navigation`(position="hidden") + 사이드바 커스텀 메뉴 버튼, `inject_styles()` 호출,
  메뉴 전환 시 `clear_page_state()`로 두 페이지 상태 초기화(`PAGE_STATE_KEYS` 목록)
- `core.py`: 화면 없는 로직 전부
  - 서울 API: `get_citydata`, `summarize_citydata`, `first_record`, `SeoulAPIError`
  - 기능 1 `feature_1`: 장소 하나 판단. 반환값이 3개 이상이라 테스트에서는 `answer, summary, *_ = feature_1(...)`
  - 기능 2 `feature_2`: 후보 비교. `classify_condition`(Solar)이 조건의 종류(기본, 자동차, 대중교통, 교통 전체)만 고르고 `rank_places`로 순위를 Python이 계산하고,
    `with_structured_output(CompareResult)`로 장소별 comment / conclusion / out_of_scope 를 받음.
    반환값은 `(result, rank_info, summaries)`. 0곳 성공 시 result가 None, 실패 장소 수 안내 유지
  - 챗봇: `route_question`이 tool calling(`CheckPlace`, `CheckAccess`, `ComparePlaces`, `SearchGuide`, `GiveAdvice`, `AskPlace`, `MissingInfo`, `OutOfScope`, 거리를 물을 때만 `CheckDistance`)으로 쓸 기능과 장소 이름만 고르고,
    `find_places`가 이름을 121곳 목록과 맞춘다. 실제 판정은 `feature_1`, `feature_2`가 한다
  - 가는 방법: `summarize_access`가 도로, 지하철, 주차, 따릉이를 요약하고 `feature_access`가 물은 항목만 Solar로 설명한다.
    `feature_1`의 네 번째 반환값도 같은 요약이다. 챗봇에서 여러 곳을 물으면
    도로·지하철은 `feature_2` 비교로 넘기고, 주차·따릉이만 물으면 한 곳씩 묻도록 안내한다
  - 도구 호출: `feature_access`는 `answer_with_tools`로 답을 쓴다. 모델이 부른 도구를 코드가 실행해 `ToolMessage`로 돌려주고, 최대 `MAX_TOOL_ROUNDS`번 반복한다.
    `route_question`의 도구는 기능을 고르기만 하고 결과를 돌려주지 않으므로 서로 다르다. 도구의 반환값은 `조건`, `결과`(`이름`, `값`, `풀이`), `참고`이고 실패하면 `오류`다.
    같은 모양으로 만들면 두 화면(`render_tool_results`, `ToolResult`)이 그대로 보여 준다. 도구 이름과 계산 과정(`풀이`)은 Streamlit에만 보여 주고 `api/`는 넘기지 않는다. 새 도구는 `TOOL_TITLES`에 제목을 넣는다
  - `calculate_parking_fee`: 요금은 모델이 넘기지 않고 데이터에서 읽는다. 기본 시간이나 추가 요금이 없으면 계산하지 않는다. 하루 최대 요금은 데이터에 없다.
    주차 시간을 말하지 않은 질문에는 부르지 않아야 한다(2026-12-27, 여덟 질문을 여섯 번씩 돌려 모두 맞음)
    모델이 장소 이름을 `parking_lot`에 넣기도 해서("DDP"), 장소 이름이면 비운 것으로 본다
  - `measure_distance`(`feature_distance`): 장소 좌표 사이의 직선거리. 걷는 시간은 알 수 없어 "15분"이 든 문장은 코드가 뺀다. 걸을 만한지는 `WALK_LEVELS`(1.5km, 3km)로 정한다.
    묶인 장소의 좌표는 두 곳의 가운데라 700m까지 어긋나서, 궁 이름을 말하면 `SPOTS`의 입구 좌표를 쓴다(국문 관광정보, 2026-12-27 확인).
    `CheckDistance`는 질문에 `DISTANCE_PATTERN`이 있을 때만 준다. 혼잡도나 날씨도 함께 물으면 `condition`을 채워 비교를 같이 실행한다
  - 상수: MODEL, TEMPERATURE=0.3, MAX_TOKENS=1200, SYSTEM_PROMPT, COMPARISON_SYSTEM_PROMPT,
    OUT_OF_SCOPE_MESSAGE="나들이와 관계없는 조건입니다."
- 기존 질문 분류 함수 `core.route_question`은 `tool_choice="required"`로 도구를 꼭 고른다. 고르지 않아도 되게 두면 이용 안내 답이 쌓인 대화에서 앞의 답을 흉내 내어
  문서를 찾지 않고 규칙을 지어낸다(2026-12-19 발생). 새 대화만 시험하면 드러나지 않으므로 이어진 대화로도 확인한다
- `chat_graph.py`: 챗봇 흐름(LangGraph). `route`(질문 분류) → `resolve`(장소 확정) → `guide`와 `live` 동시 실행 → `finish`. 화면 코드는 넣지 않는다.
  - `route_question`의 `guide` 반환값은 `live`에 실시간 쪽 할 일을 함께 담는다(없으면 None). 모델이 문서 검색을 빠뜨리면 `GUIDE_WORD_PATTERN`이 보충한다
  - Solar는 "오늘 주말인데 경복궁 가도돼?"에도 검색 문장에 "운영 시간 입장료"를 끼워 넣는다(2026-12-20, 열 번에 두세 번). `asked_guide_query`가 사용자가 묻지 않은
    주제(`GUIDE_TOPICS`)를 빼고, 남은 주제가 없으면 문서를 찾지 않는다
  - 묻지 않은 내용은 프롬프트가 아니라 코드로 막는다. `is_live_question`은 실시간 조회만으로 답하는 질문에 붙은 문서 검색을 버리고,
    `focus_summary`는 물은 값(혼잡도, 비, 기온, 미세먼지, 추천 시간)만 Solar에 넘긴다. 새 질문 유형을 넣으면 여러 질문을 실제로 돌려 군더더기가 없는지 읽어 본다
  - 쉬는 날이거나 입장이 마감된 고궁에 가도 되는지 물으면 Solar를 부르지 않고 `closed_answer`가 까닭만 답한다. 혼잡도와 날씨는 카드로만 보여 준다.
    비교에서도 들어갈 수 없는 곳의 설명은 `관람 안내`로 바꾼다
  - 한 곳 판단은 `live`에서 조회만 하고 설명은 `finish`에서 이용 안내 답을 넘겨 쓴다. 따로 쓰면 문 닫은 궁을 가기 좋다고 말할 수 있다
  - 이용 안내 답에 시각이나 쉬는 날이 있으면, 관람 시간을 반영하지 못하는 장소(`palace_visit`이 None이거나 입장 마감이 없음)는 추천 방문 시간을 Solar에 넘기지 않는다
  - `guide_graph`: 요금 계산 → 검색 → 답변 → 못 찾으면 `rewrite_query`로 한 번만 다시 찾기. `evaluate_guide.py`도 이 그래프를 쓴다
  - 고궁의 도구는 `rag.py`에 있고 `guide_graph`의 첫 단계(`rag.tool_answer`)가 쓴다. `guide_tools`가 질문을 보고 필요한 도구만 준다. 다른 질문은 전과 같이 문서를 찾는다
    - `palace_time_left`: 입장 마감과 문 닫는 시각(입장 마감 1시간 뒤, `CLOSE_AFTER_ENTRY`)까지 남은 시간. 지금 시각은 코드가 넣고 모델은 궁과 도착 시각만 넘긴다. "지금 가면 얼마나 볼 수 있어?"는 `time_left_query`가 문서 쪽으로 보낸다
    - `calculate_palace_fee`: 사람 수나 나이를 말했을 때의 총 입장료. 궁과 후원은 코드가 질문에서 읽고 모델은 사람만 넘긴다. Solar는 나이를 말한 사람을 어른에 또 세거나 없는 아이를 세기도 해서,
      질문과 맞지 않으면 `오류`로 돌려보내 다시 부르게 한다. 답에 총액이 빠지면 `check_total`이 붙인다. 한복, 할인처럼 나이만으로 정해지지 않는 질문은 문서에서 찾는다
  - 입장료와 주차를 함께 물으면 이용 안내 답이 "주차 요금은 없다"고 덧붙여 `drop_parking_apology`가 그 문장을 뺀다
  - 노드는 오류를 던지지 않고 답의 `error`에 담는다. 한쪽이 실패해도 다른 쪽을 보여 주기 위해서다. 화면에서 `explain_error`가 안내 문구로 바꾼다
  - 121곳에 없는 궁(창경궁 등)은 문서에서 한 번 찾아보고, 없으면 장소가 없다고 안내한다
- `rag.py`: 이용 안내 문서 RAG. `search_guides`(가까운 문단 4개) → `answer_from_chunks`(Solar가 답과 근거 번호를 구조화 출력) → `evidence_cards`(화면용 근거 목록).
  근거 번호가 없으면 찾지 못한 것으로 처리한다. 고궁의 쉬는 날(`closed_day_facts`), 나이별 무료 여부(`free_entry_answer`), 후원이나 여러 궁의 요금 합계(`total_fee_answer`)는 코드가 계산한다.
  Solar에 맡기면 맞는 문단을 찾고도 요일과 나이를 거꾸로 비교한다(2026-12-19 발생)
- 고궁 공통 규칙 문단은 벡터를 만들 때만 `search_text`로 궁 이름을 붙인다. "고궁"이라고만 적힌 문단이 "경복궁 돗자리" 검색에서 밀리기 때문이다.
  테이블과 화면에는 원래 문단을 둔다
- 요금 합계: "4대궁", "다섯 곳"은 `asked_palaces`가 궁 이름으로 푼다. 코드가 계산하지 못한 질문은 `remove_unknown_amounts`가 문서에 없는 금액이 든
  문장을 뺀다. Solar가 3,000+3,000+1,000×3을 10,000원이라고 답했다(2026-12-19 발생)
- `events.py`: 서울시 문화행사(`culturalEventInfo`, 약 2만 건). 전체를 받아 끝나지 않은 것만 6시간 기억하고, 새로 받지 못하면 앞의 목록을 쓴다.
  종류, 기간, 장소, 무료 여부는 `find_events`가 코드로 거르고 Solar(`pick_events`)는 그중 셋까지 골라 설명만 한다. 운영 시간은 넘기지 않는다(쉬는 날을 지어낸다).
  교육·체험은 물었을 때만 보여 주고, 날짜 없이 축제를 물으면 14일 안의 것을 찾는다. 화면에는 `SHOW_LIMIT`개까지 보여 준다
- 챗봇의 행사 질문: `FindEvents` 도구는 최근 두 질문에 행사 낱말(`EVENT_PATTERN`)이 있을 때만 준다. 다른 질문에 보내는 도구 목록은 전과 같다.
  종류와 기간은 Solar가 고른 값이 아니라 `asked_kind`, `asked_period`가 질문에서 읽는다
- `load_guides.py`: `data/guide_*.txt`를 Supabase `outing_chunks` 테이블에 적재. 문서를 고친 뒤 다시 실행한다.
  수업용 `chunks` 테이블과 같은 프로젝트를 쓰므로 다른 테이블은 건드리지 않는다
- `views/chat.py`: "대화로 물어보기" (기본 페이지). `chat_graph` 실행 → 답 목록(1~2개)을 카드로 표시.
  이름에 맞는 장소가 여럿이면 버튼으로 고르게 하고, 대화는 `chat_messages`에 저장해 메뉴를 옮겨도 유지한다
- `views/place_detail.py`: "한 곳 자세히 보기". 대시보드 카드, 시간대별 혼잡 예측 차트, AI 판단, 날씨 테마
- `views/compare.py`: "후보 비교 추천". 결과는 "N위 · 장소명" glass 카드 + conclusion 강조
- `views/common.py`: 공통 헬퍼. `call_feature`(키 확인, spinner, 예외 처리 후 (결과, 오류 안내) 반환), `run_feature`(오류를 화면에 표시),
  `render_metric_cards`·`render_rank_cards`·`render_access_cards`(챗봇과 기존 페이지가 함께 쓰는 카드),
  `error_text`(Solar/LangChain 예외 → 사용자 안내 문구), `weather_theme`(날씨 테마 판정)
- `styles.py`: 모든 CSS와 공통 HTML (`inject_styles()`), 날씨 배경·비/눈 애니메이션
- `.streamlit/config.toml`: 하늘색 테마
- `data/seoul_places.csv`: AREA_CD, AREA_NM, CATEGORY, LAT, LNG (121곳). 좌표는 근처 정류장·주차장 위치의 가운데 값이고, 서울대공원과 홍제폭포는 직접 적었다. CATEGORY는 직접 나눈 분류(명소, 고궁·역사, 공원, 박물관, 거리·시장, 역 주변)
- `data/guide_palace.txt`, `data/guide_hangang.txt`: 공식 누리집의 사실을 직접 정리한 글. 빈 줄로 나뉜 문단 하나가 청크 하나다.
  고궁의 쉬는 날, 무료 나이, 요금이나 그 문단의 위치가 바뀌면 `core.py`의 `CLOSED_WEEKDAY`, `PALACE_LAST_ENTRY`와 `rag.py`의 `FREE_*`, `*_FEE*`, `*_PARAGRAPH` 상수도 고친다. 확인한 날은 `GUIDES`의 `checked`에 적고,
  나중에 더하거나 다시 확인한 문단만 `checked_paragraphs`에 따로 적는다. 문단 번호가 바뀌면 함께 고친다.
  한강공원 그늘막 기간은 해마다 공지가 바뀌므로 2027년 3월 전에 다시 확인한다
- `test_app.py`: 기능 함수를 직접 호출해 requirements.md 테스트 입력 1, 2, 4를 판정하고 결과를 test_log.md 끝에 추가한다.
  Solar는 답변이 말한 값만 뽑고(`extract_answer_values`, 요약 데이터는 보여 주지 않음) 데이터와의 비교는 코드가 한다(`find_mismatches`).
  Solar에 예/아니요를 맡기면 근거와 결론이 어긋난다(2026-12-16 비 오는 날 발생). 판정을 고치면 일부러 틀린 답변도 넣어 "아니요"가 나오는지 확인한다.
  검사용 Solar는 "17~23시 눈 예보"를 지금 오는 눈으로, "관람은 09:00에 시작"을 추천 시각으로 잘못 뽑기도 해서(2026-12-27 발생) `fix_misread_values`가 바로잡는다. 예보는 시각까지 데이터와 같을 때만 인정한다
  rank_places·find_places·summarize_access·추천 방문 시간 단위 테스트와 그래프가 길을 고르는 테스트(`test_chat_graph`, Solar 없이 실행), 챗봇 질문 분류 41개, 도구 호출 11개, 이용 안내 답변 10개, 비교 조건 분류 6개(코드로 판정) 포함. 입력 3(빈 입력)은 다루지 않는다
- `eval/golden_guide.json`: 이용 안내 골든셋 28문항(문서에 있음 23, 없음 5). `has`는 답에 있어야 할 말이고 안쪽 목록은 그중 하나면 된다.
  날짜에 따라 답이 바뀌므로 `now`로 시각을 고정한다. 문단 번호가 바뀌면 `doc_ids`도 고친다
- `evaluate_guide.py`: 골든셋을 챗봇과 같은 순서로 돌려 코드로 채점한다(`uv run python evaluate_guide.py 이름`, 약 25초).
  같은 설정도 실행마다 한 문항쯤 달라지므로 비교할 때는 두 번 이상 돌린다. 점수가 깎이면 답을 직접 읽어 채점어가 좁은 탓인지 먼저 본다.
  검색은 Supabase 대신 메모리(`MemoryStore`)에서 하므로 공개된 앱에 영향이 없다. `--plain`을 붙이면 개선 전 방식으로 검색한다
- `eval/compare_search.py`: 검색 방법 비교(몇 초). `eval/ragas_scores.py`: RAGAS 지표 6개 채점(약 90초). DeepEval은 배포 패키지에 넣지 않고
  9일차 실습 환경으로 실행한다. 판사 점수는 같은 뜻의 답에도 크게 달라질 수 있어(1.0 → 0.3) 좋아졌는지는 코드 채점으로 판단한다
- `requirements.md`: 기획, 체크리스트 10개, 테스트 입력 4개
- `solar.py`: `chat` 함수. 앱은 STEP 2부터 쓰지 않지만(ChatUpstage로 대체) `test_app.py`의 값 추출이 쓰므로 지우지 않는다
- `reference/`: 디자인 레퍼런스 이미지. .gitignore 대상, 커밋하지 않음

## 설계 원칙 (가장 중요)
- **판정은 코드, 설명은 LLM.** 기준이 정해진 판정(순위, 추천 방문 시간, 비 여부, 미세먼지 등급)은 Python이 계산하고
  Solar는 그 결과를 자연스럽게 설명만 한다. 프롬프트 규칙을 늘려 순위/형식을 맞추려 하면 소형 모델이 규칙을 놓친다
  (STEP 1에서 순위 불일치로 테스트 2 실패 → STEP 2에서 rank_places로 해결).
- Solar에는 필요한 필드만 요약해서 넘긴다. API 응답 전체를 넘기지 않는다.
- 화면 형식(순위 번호, 장소명, 카드)은 코드가 그리고, 모델 출력은 설명 문장에만 쓴다. 필요하면 구조화 출력(Pydantic).
- 프롬프트는 [역할]/[배경]/[할 일]/[출력 형식]/[예시]로 나눈다. 데이터에 대한 사실은 배경, 모델이 할 일은 할 일,
  예시 칸에는 답 모양만 둔다.

## LLM Wiki

- `wiki_tool.py`의 `wiki_question`이 새 질문과 최근 사용자 발화에서 대상 장소를 확인한다. 장소를 생략한 후속 질문은 앞서 물은 장소를 이어받되 새 장소나 새 대화에 이전 장소를 섞지 않는다.
- `chat_graph.py`에서 국립중앙박물관·어린이박물관·서울대공원(동물원·테마가든)·북촌한옥마을의 이용 안내와 여러 장소의 음식·반려동물·돗자리와 텐트·촬영·흡연·자전거 규칙 비교만 위키로 보낸다. 고궁·한강공원 한 곳의 안내는 기존 RAG와 계산을 쓴다. 혼잡도·날씨·주차·거리·행사·실시간 추천과 휴무일 비교에는 위키 도구를 주지 않는다.
- `read_wiki`는 `wiki/index.md`의 제목과 설명을 모델에 제공한다. 모델이 고른 제목만 한 호출에 1~6개 읽고 이름은 NFC로 맞춰 비교한다. `core.answer_with_tools`가 호출과 결과 전달을 맡는다. 도구가 호출되지 않았거나 근거가 없으면 찾지 못했다고 알린다. “확인된 내용 없음”을 허용 또는 금지로 추론하지 않는다.
- 금액·시각을 문장별로 대조한다. 시각은 오전·오후와 분을 정규화하고 질문 속 시각도 인정한다. 답변 근거에는 읽은 문서의 파일 이름과 각주의 공식 링크, 확인한 날만 보낸다. 문서 본문과 저장소의 raw 경로는 화면에 노출하지 않는다.
- 웹의 `ChatReply.wiki`는 선택 필드다. 대화 화면과 플로팅 창이 `chat-answer.tsx`를 공유한다. 위키 답에만 `read_wiki` 이름을 표시한다. `api/build.py`는 배포 때 `wiki_tool.py`와 `wiki/`도 복사한다.
- 북촌로11길 일대 레드존의 관광 시간만 제한한다. `core.place_status`에서 당일 10:00 이상 17:00 미만의 예측만 추천 후보로 남긴다. 후보가 없으면 챗봇·홈·상세·Streamlit은 구역과 방문 시간을 안내한다. 늦은 시각의 실제 기상 예보는 유지한다.
- `test_app.py`의 `wiki_chat_rows`는 새 대화와 이어진 대화를 실제 그래프에서 검사한다. `evaluate_guide.py`와 기존 RAG 평가 정답은 위키와 분리해 유지한다.

## 도메인 규칙
- 고궁의 휴궁 여부는 core.palace_day에서 계산한다. 정기휴일이 공휴일이면 열고 연휴가 끝나는 첫 비공휴일에 쉰다. 실시간 관람 판정, RAG 날짜 안내, 남은 시간 도구가 같은 함수를 쓴다.
- data/holidays.json은 한국천문연구원 월력요항과 인사혁신처의 추가 지정에 따른 2026~2027년 표다. 출처와 확인일을 함께 관리한다. 임시공휴일은 발표 때마다 표에 직접 더해야 한다. 일요일은 요일로 계산한다.
- 추천 방문 시간: 지금부터 같은 날 9시~22시 전까지(`OUTING_START`, `OUTING_END`) 중 비·눈 예보가 없는 시각 → 혼잡도 낮은 시각 → 이른 시각 순 (Python 계산).
  예보를 모르는 시각은 비·눈 없는 시각보다 뒤, 비·눈 오는 시각보다 앞이다. 모든 시각에 비·눈이면 가장 한산한 시각을 고르고 화면에 알린다.
  고른 까닭은 코드가 "추천 이유" 문장으로 넘긴다. 프롬프트로 설명하게 하면 비 오는 시각을 "비 예보 없는 시간"이라고 잘못 말한다
- 새벽은 늘 한산해 시간을 막지 않으면 "새벽 1시"를 추천한다(2026-12-25 수정). 홈 카드도 이 시간 밖에서는 "지금 가도 여유로워요"를 쓰지 않는다(`is_outing_time`)
- 밤 행사: 추천 시간과 따로 다룬다. `events.night_hours`가 17시 이후에 시작해 21시 이후에 끝나는 시간 범위를 행사 시간 글에서 읽고, 홈의 "밤에 열려요"에 보여 준다.
  시간 글은 기관마다 달라, 시작과 끝이 분명하지 않으면 뺀다. 요일마다 시간이 다르면 처음 맞는 범위만 보여 준다
- 날씨와 혼잡도는 오늘 것만 안내한다. 내일·주말을 물으면 `FUTURE_DAY_PATTERN`이 막고, "오늘", "지금"이 함께 있으면 조회한다
- 같은 장소의 규칙과 혼잡도·날씨·주차·따릉이·지하철·도로 상황을 각각 물으면 wiki_tool.split_live_question이 문장을 나눈다. 위키와 실시간 조회를 함께 실행하고 주차 시간은 요금 계산에 그대로 넘긴다.
- 국립중앙박물관·용산가족공원은 core.visit_for에서 wiki/장소/국립중앙박물관.md를 기준으로 실내 관람을 판정한다. 용산가족공원만 물으면 박물관 제한을 건너뛴다.
  매일 09:30 개관, 수·토요일 20:30 입장 마감 및 21:00 종료, 그 외 17:00 입장 마감 및 17:30 종료다. 남은 예측 중 마감 전만 추천한다.
  1월 1일과 설·추석 당일은 전체 휴관한다. 3·6·9·12월 첫 월요일은 상설전시관과 특별전시실 1·2 휴실이며 야외전시장은 연다.
- 고궁의 추천 방문 시간: `경복궁`과 `창덕궁·종묘`는 `palace_visit`이 쉬는 날과 입장 마감을 계산해, 여는 시각부터 마감 전까지에서만 고른다.
  마감 시각은 추천하지 않는다(16:00 마감이면 15:00까지). 고를 시각이 없으면 카드에 "쉬는 날", "입장 마감", "곧 입장 마감"을 보여 준다.
  창덕궁과 종묘는 쉬는 요일이 달라 한쪽이 쉬어도 추천한다
- 묶인 장소(`광화문·덕수궁`, `창덕궁·종묘`)는 챗봇이 사용자가 말한 이름을 `asked`로 넘긴다. "덕수궁"이라고 물으면 덕수궁의 관람 시간으로 판단하고(순위도 뒤로),
  "광화문"이라고 묻거나 메뉴 목록에서 고르면 어디에 가려는지 알 수 없어 순위는 두고 "일부 안내"로 알리기만 한다
- 순위: 비 안 오는 곳 먼저 → 혼잡도 낮은 순(여유 < 보통 < 약간 붐빔 < 붐빔). 둘 다 같으면 공동 순위(1, 1, 3). 1곳이면 순위 없음.
  비 여부나 혼잡도를 알 수 없는 곳은 뒤로 보낸다
- 지금 들어갈 수 없는 고궁(쉬는 날, 개장 전, 입장 마감)은 다른 모든 기준보다 먼저 뒤로 보낸다(`palace_visit`의 "지금 입장 불가"). 모두 들어갈 수 없으면
  순위 숫자를 보이지 않고 총평도 코드가 쓴다(`blocked_conclusion`). "순위 기준" 문구는 화면에만 쓰고 Solar에 넘기지 않는다
- 교통 조건의 순위: 비 여부와 혼잡도 사이에 교통 항목을 넣는다(`RANK_FACTORS`). 자동차는 도로 상황(원활 < 서행 < 정체),
  대중교통은 지하철역 정보 유무, 교통 전체는 지하철역 → 도로 상황. 출발지를 모르므로 거리와 소요 시간은 판단하지 않는다.
  순위에 쓴 기준은 카드 위에 표시한다. 비교 카드에는 역 이름을 나열하지 않고 역 정보가 없는 곳만 표시한다
- 범위 밖 조건이면 정확히 OUT_OF_SCOPE_MESSAGE 만 표시

## 서울 citydata API 메모
- URL: `http://openapi.seoul.go.kr:8088/{KEY}/json/citydata/1/5/{장소코드}`
- 오류는 JSON을 요청해도 XML로 온다 (예: INFO-100 인증키 오류)
- `LIVE_PPLTN_STTS[0]`: 혼잡도, `FCST_PPLTN`(FCST_TIME, FCST_CONGEST_LVL, FCST_PPLTN_MIN/MAX). 값이 문자열이라 int 변환 필요
- `WEATHER_STTS`는 리스트, `[0]`: TEMP, PRECPT_TYPE, PCP_MSG, PM10, PM10_INDEX, PM25, PM25_INDEX, FCST24HOURS.
  미세먼지 등급은 `*_INDEX` 값("좋음" 등)을 그대로 쓴다
- 체감 온도(`SENSIBLE_TEMP`)는 121곳 모두 응답에 없다. `MAX_TEMP`는 현재 기온보다 낮게 오는 경우가 많아 화면에 쓰지 않는다
- 가는 방법에 쓰는 필드: `ROAD_TRAFFIC_STTS.AVG_ROAD_DATA` 121곳, `PRK_STTS` 113곳, `SBIKE_STTS` 106곳, `SUB_STTS` 96곳.
  값이 없는 것은 시설이 없다는 뜻이 아니라 제공 정보가 없다는 뜻이다(경복궁은 따릉이 정보가 비어 있다)
- 주차장은 같은 곳이 두 번 오기도 해서 이름으로 합친다. `CUR_PRK_CNT`는 빈자리 안내에 쓰지 않는다. citydata 설명은
  "주차 가능 면수"인데, 값이 같은 시영주차장 API(`GetParkingInfo`)의 필드는 "현재 주차 차량수"라서 뜻이 엇갈린다.
  실시간 값(`CUR_PRK_YN`=Y)도 41곳, 주차장 1,836개 중 97개뿐이다
- 필드별로 값이 있던 장소 수. `FCST24HOURS` 외에는 아직 쓰지 않는다(2026-12-15 15시대, 121곳 조회)
  - `FCST24HOURS` 120곳: 시간별 TEMP, PRECPT_TYPE, RAIN_CHANCE, SKY_STTS. 추천 방문 시간과 비·눈 예보에 쓴다(SKY_STTS는 첫 시간 것만 배경에 사용). 시각 필드는 `FCST_DT`(예: 202612151600)
  - `BUS_STN_STTS` 115곳: 정류장 이름만 있고 도착 정보는 없음. `CHARGER_STTS` 106곳: 전기차 충전소
  - `EVENT_STTS` 29곳: 행사 이름, 기간, 장소, 링크. `LIVE_CMRCL_STTS` 82곳: 상권 혼잡, 업종별 결제
  - `ACDNT_CNTRL_STTS` 6곳, `LIVE_DST_MESSAGE` 14곳: 사고·통제, 재난문자. 평소에는 비어 있는 것이 정상

## Streamlit / CSS 함정 (이미 겪은 것)
- 메뉴 파일 폴더 이름을 `pages`로 하지 않는다. Streamlit이 `pages/`를 자동 메뉴로 인식해, 앱이 막 켜졌을 때
  `/place_detail`로 바로 들어오면 `app.py`를 건너뛰고(디자인·키 없음) 그 파일만 실행한다. 그래서 `views/`를 쓴다.
- 배경은 `[data-testid="stApp"]`에 background 속성만 준다. position, height, display를 건드리면
  stAppViewContainer 높이가 0이 되어 화면이 사라진다.
- glass 카드는 `st.container(key="glass-...")` → `[class*="st-key-glass-"]` 선택자 하나로 스타일링.
- 반응형 열 배치는 `st.container(key="row-...")`로 감싸고 styles.py의 `@container`(760px, 600px)로 바꾼다.
  사이드바를 여닫으면 본문 너비가 달라지므로 창 너비(`@media`)를 기준으로 하지 않는다.
- 본문 최대 너비는 `stMainBlockContainer`의 `max-width: 1120px`(좌우 여백 포함, 실제 내용 960px)로 정한다.
- 사이드바 초기 상태는 `auto`. `expanded`로 두면 모바일 첫 화면에서 사이드바가 본문을 덮는다.
- 메뉴를 고르면 `close_sidebar_on_mobile()`이 768px 이하에서 사이드바를 닫는다. Python API가 없어 `st.html` 스크립트로
  기본 닫기 버튼(`stSidebarCollapseButton`)을 누르므로, Streamlit을 올린 뒤에는 동작을 다시 확인한다.
  `st.html` 스크립트는 내용이 같으면 다시 실행되지 않아 호출마다 다른 값을 넣는다.
- 차트 막대에 고정 `size`를 주지 않는다. 좁은 화면에서 막대가 겹친다.
- 화면 확인은 375, 768, 1280px에서 한다. styles.py 변경이 안 보이면 앱을 다시 켠다.
- 비/눈 애니메이션 레이어는 `pointer-events: none`, 고정 시드, 음수 animation-delay, `prefers-reduced-motion` 대응.
  비 테마 배경이 밝으므로 빗줄기는 진한 색(밝은 색으로 두면 움직여도 보이지 않는다).
  챗봇은 가장 최근 조회가 장소 한 곳이고 비나 눈이 올 때만 보여 준다(`render_chat_weather`). 비교 답변에는 보여 주지 않는다.
- 모바일 rerun으로 결과가 사라지는 문제는 `st.form` + `st.session_state`로 해결.
- `st.markdown`은 줄바꿈 한 번을 공백으로 합친다.
- `st.markdown`, `st.write`는 `1~2월과 11~12월`처럼 물결표가 두 번 나오면 취소선을 긋는다. 모델이 쓴 글과 문서 글은 `plain_tilde`로 감싼다.
- 차트 x축 시각은 문자열 정렬되지 않게 datetime 기준 순서 → 범주형 한국어 라벨.
- `st.metric` delta에 문자열을 주면 화살표가 어색하게 붙는다. `delta_arrow="off"`로 끈다.

## 알려진 문제 / 다음 할 일
- 한강공원 음주는 조례의 금지행위 목록에 없어 "금지되어 있지 않다"고 답한다(2026-12-20 확인). 금주구역으로 지정되거나 배달존이 바뀌면
  `data/guide_hangang.txt`의 15~17번 문단을 고친다
- 박물관의 설·추석 당일 휴관은 공휴일 표가 있는 연도만 판정한다. 새해 표를 추가할 때 명절 당일과 연휴를 구분한다.
- 공휴일 표에 없는 해는 정기휴일과 공휴일 예외만 안내한다. 2026년 설·추석은 공식 개방 공지를 확인했다. 2027년 명절별 특별 운영 공지는 아직 확인하지 못했으므로 발표 후 재확인한다.
- PAGE_STATE_KEYS 목록 관리 → 키에 페이지 접두사를 붙이고 접두사로 일괄 초기화
- 결과 제목 `anchor=False`
- 챗봇: 장소 없이 묻는 추천("어디 가면 좋을까?")은 되묻기만 함 → 고궁·한강공원 같은 묶음별 추천
- "한복 빌려 입고 가면 공짜야?"(챗봇 23)는 열 번에 한 번에서 세 번쯤 문서를 찾지 않고 되묻는다. 행사 기능을 넣기 전에도 같았다(2026-12-25 확인)
- 로드맵: 안전 알림

## 작업 규칙
- 답변은 한국어. 기술 용어는 영어 그대로.
- 커밋 메시지는 conventional commits 영어 접두사 + 한국어 설명(예: `feat: 미세먼지 등급 추가`), 코드 주석은 한국어.
- feature 브랜치에서 작업 → main 머지 → push (main push = 배포). 관심사가 다른 변경은 커밋을 나눈다.
- push는 커밋 단위로 한다. GitHub Actions AI 리뷰가 마지막 커밋만 보기 때문.
- 파일을 바꾸면 README.md "프롬프트와 수정 이력" 표에 한 줄 추가 (AGENTS.md 규칙). 표를 `<details>`로 접어 두었으므로 새 줄은 `</details>` 앞, 마지막 줄 바로 아래에 넣는다.
- 완료 전 `uv run python test_app.py`를 실행해 출력 표의 판단이 모두 "예"인지 확인한다.
  "아니요"가 있어도 정상 종료하므로 종료 코드로 판단하지 않는다.
- 화면 변경과 테스트 입력 3(빈 입력)은 `uv run streamlit run app.py`로 직접 확인.
- 테스트/미리보기용 버튼은 배포 전에 반드시 제거한다.
- push한 뒤에는 배포된 앱을 열어 확인한다. `styles.py`, `core.py`처럼 import하는 파일을 바꾸면 서버가 예전 내용을
  기억해 `ImportError`가 날 수 있다(2026-12-15 발생). 새로 켠 로컬 앱이 정상이면 사용자에게 Streamlit Cloud의
  앱 메뉴(⋮)에서 Reboot을 요청한다. Reboot은 앱 주인 계정으로만 할 수 있다.
- 요청받지 않은 리팩토링은 실행하지 말고 제안만 한다(현업 표준 근거와 함께).
- 비가역 작업(force push, 배포 설정 변경, 파일 삭제)은 명령어만 보여 주고 직접 실행하지 않는다.

## 보안
- 키는 `.env`(로컬), Streamlit Secrets(배포), GitHub Secrets(AI 리뷰)에만 둔다. 이름: UPSTAGE_API_KEY, SEOUL_API_KEY, SUPABASE_DB_URL
- `.env.example`에는 키 이름만. `.env`는 커밋 금지, `git add` 전에 `git status` 확인
- 키 값을 출력, 로그, 채팅에 남기지 않는다

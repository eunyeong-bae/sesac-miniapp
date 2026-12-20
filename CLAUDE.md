# CLAUDE.md — 서울 나들이 타이밍 (sesac-miniapp)

AI Innovator 과정(SeSAC) 미니 앱. 서울시 실시간 도시데이터로 "지금 나들이 가기 좋은지"와
"후보 장소 중 어디가 나은지"를 근거와 함께 알려 주는 Streamlit 앱이다.
포트폴리오로 계속 키우는 중이다.

- 배포: Streamlit Community Cloud (main 브랜치 자동 배포)
  https://sesac-miniapp-dinxtpslndzdwd8wegx7af.streamlit.app/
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

## 폴더 구조
- `app.py`: 엔트리. `st.navigation`(position="hidden") + 사이드바 커스텀 메뉴 버튼, `inject_styles()` 호출,
  메뉴 전환 시 `clear_page_state()`로 두 페이지 상태 초기화(`PAGE_STATE_KEYS` 목록)
- `core.py`: 화면 없는 로직 전부
  - 서울 API: `get_citydata`, `summarize_citydata`, `first_record`, `SeoulAPIError`
  - 기능 1 `feature_1`: 장소 하나 판단. 반환값이 3개 이상이라 테스트에서는 `answer, summary, *_ = feature_1(...)`
  - 기능 2 `feature_2`: 후보 비교. `classify_condition`(Solar)이 조건의 종류(기본, 자동차, 대중교통, 교통 전체)만 고르고 `rank_places`로 순위를 Python이 계산하고,
    `with_structured_output(CompareResult)`로 장소별 comment / conclusion / out_of_scope 를 받음.
    반환값은 `(result, rank_info, summaries)`. 0곳 성공 시 result가 None, 실패 장소 수 안내 유지
  - 챗봇: `route_question`이 tool calling(`CheckPlace`, `CheckAccess`, `ComparePlaces`, `SearchGuide`, `GiveAdvice`, `AskPlace`, `MissingInfo`, `OutOfScope`)으로 쓸 기능과 장소 이름만 고르고,
    `find_places`가 이름을 121곳 목록과 맞춘다. 실제 판정은 `feature_1`, `feature_2`가 한다
  - 가는 방법: `summarize_access`가 도로, 지하철, 주차, 따릉이를 요약하고 `feature_access`가 물은 항목만 Solar로 설명한다.
    `feature_1`의 네 번째 반환값도 같은 요약이다. 챗봇에서 여러 곳을 물으면
    도로·지하철은 `feature_2` 비교로 넘기고, 주차·따릉이만 물으면 한 곳씩 묻도록 안내한다
  - 상수: MODEL, TEMPERATURE=0.3, MAX_TOKENS=1200, SYSTEM_PROMPT, COMPARISON_SYSTEM_PROMPT,
    OUT_OF_SCOPE_MESSAGE="나들이와 관계없는 조건입니다."
- 챗봇은 `tool_choice="required"`로 도구를 꼭 고른다. 고르지 않아도 되게 두면 이용 안내 답이 쌓인 대화에서 앞의 답을 흉내 내어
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
  - 노드는 오류를 던지지 않고 답의 `error`에 담는다. 한쪽이 실패해도 다른 쪽을 보여 주기 위해서다. 화면에서 `explain_error`가 안내 문구로 바꾼다
  - 121곳에 없는 궁(창경궁 등)은 문서에서 한 번 찾아보고, 없으면 장소가 없다고 안내한다
- `rag.py`: 이용 안내 문서 RAG. `search_guides`(가까운 문단 4개) → `answer_from_chunks`(Solar가 답과 근거 번호를 구조화 출력) → `evidence_cards`(화면용 근거 목록).
  근거 번호가 없으면 찾지 못한 것으로 처리한다. 고궁의 쉬는 날(`closed_day_facts`), 나이별 무료 여부(`free_entry_answer`), 후원이나 여러 궁의 요금 합계(`total_fee_answer`)는 코드가 계산한다.
  Solar에 맡기면 맞는 문단을 찾고도 요일과 나이를 거꾸로 비교한다(2026-12-19 발생)
- 고궁 공통 규칙 문단은 벡터를 만들 때만 `search_text`로 궁 이름을 붙인다. "고궁"이라고만 적힌 문단이 "경복궁 돗자리" 검색에서 밀리기 때문이다.
  테이블과 화면에는 원래 문단을 둔다
- 요금 합계: "4대궁", "다섯 곳"은 `asked_palaces`가 궁 이름으로 푼다. 코드가 계산하지 못한 질문은 `remove_unknown_amounts`가 문서에 없는 금액이 든
  문장을 뺀다. Solar가 3,000+3,000+1,000×3을 10,000원이라고 답했다(2026-12-19 발생)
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
- `data/seoul_places.csv`: AREA_CD, AREA_NM (121곳)
- `data/guide_palace.txt`, `data/guide_hangang.txt`: 공식 누리집의 사실을 직접 정리한 글. 빈 줄로 나뉜 문단 하나가 청크 하나다.
  고궁의 쉬는 날, 무료 나이, 요금이나 그 문단의 위치가 바뀌면 `core.py`의 `CLOSED_WEEKDAY`, `PALACE_LAST_ENTRY`와 `rag.py`의 `FREE_*`, `*_FEE*`, `*_PARAGRAPH` 상수도 고친다. 확인한 날은 `GUIDES`의 `checked`에 적고,
  나중에 더하거나 다시 확인한 문단만 `checked_paragraphs`에 따로 적는다. 문단 번호가 바뀌면 함께 고친다.
  한강공원 그늘막 기간은 해마다 공지가 바뀌므로 2027년 3월 전에 다시 확인한다
- `test_app.py`: 기능 함수를 직접 호출해 requirements.md 테스트 입력 1, 2, 4를 판정하고 결과를 test_log.md 끝에 추가한다.
  Solar는 답변이 말한 값만 뽑고(`extract_answer_values`, 요약 데이터는 보여 주지 않음) 데이터와의 비교는 코드가 한다(`find_mismatches`).
  Solar에 예/아니요를 맡기면 근거와 결론이 어긋난다(2026-12-16 비 오는 날 발생). 판정을 고치면 일부러 틀린 답변도 넣어 "아니요"가 나오는지 확인한다.
  rank_places·find_places·summarize_access·추천 방문 시간 단위 테스트와 그래프가 길을 고르는 테스트(`test_chat_graph`, Solar 없이 실행), 챗봇 질문 분류 28개, 이용 안내 답변 10개, 비교 조건 분류 6개(코드로 판정) 포함. 입력 3(빈 입력)은 다루지 않는다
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

## 도메인 규칙
- 추천 방문 시간: 지금부터 같은 날 22시 전까지 중 비·눈 예보가 없는 시각 → 혼잡도 낮은 시각 → 이른 시각 순 (Python 계산).
  예보를 모르는 시각은 비·눈 없는 시각보다 뒤, 비·눈 오는 시각보다 앞이다. 모든 시각에 비·눈이면 가장 한산한 시각을 고르고 화면에 알린다.
  고른 까닭은 코드가 "추천 이유" 문장으로 넘긴다. 프롬프트로 설명하게 하면 비 오는 시각을 "비 예보 없는 시간"이라고 잘못 말한다
- 날씨와 혼잡도는 오늘 것만 안내한다. 내일·주말을 물으면 `FUTURE_DAY_PATTERN`이 막고, "오늘", "지금"이 함께 있으면 조회한다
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
- 고궁의 쉬는 날이 공휴일과 겹치는지는 확인하지 못한다
- PAGE_STATE_KEYS 목록 관리 → 키에 페이지 접두사를 붙이고 접두사로 일괄 초기화
- 결과 제목 `anchor=False`
- 챗봇: 장소 없이 묻는 추천("어디 가면 좋을까?")은 되묻기만 함 → 고궁·한강공원 같은 묶음별 추천
- 로드맵: 안전 알림·오늘의 행사

## 작업 규칙
- 답변은 한국어. 기술 용어는 영어 그대로.
- 커밋 메시지는 conventional commits 영어 접두사 + 한국어 설명(예: `feat: 미세먼지 등급 추가`), 코드 주석은 한국어.
- feature 브랜치에서 작업 → main 머지 → push (main push = 배포). 관심사가 다른 변경은 커밋을 나눈다.
- push는 커밋 단위로 한다. GitHub Actions AI 리뷰가 마지막 커밋만 보기 때문.
- 파일을 바꾸면 README.md "프롬프트와 수정 이력" 표에 한 줄 추가 (AGENTS.md 규칙).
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

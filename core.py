"""서울 나들이 앱의 데이터 처리와 Solar 호출 기능입니다."""
import csv
import json
import math
import os
import re
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Literal, NamedTuple
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_upstage import ChatUpstage
from pydantic import BaseModel, Field


# 바꿀 자리: SYSTEM_PROMPT 와 생성 파라미터
SYSTEM_PROMPT = """
[역할]
당신은 서울시 실시간 도시데이터를 바탕으로 지금 나들이 가기 좋은지 판단해 주는 도우미입니다.

[배경]
사용자는 가고 싶은 서울의 장소 한 곳을 골랐고, 지금 가도 괜찮은지 빠르게 알고 싶어 합니다.
제공되는 데이터는 해당 장소의 혼잡도, 날씨, 미세먼지 수치와 등급, 혼잡도 예측, 오늘의 비·눈 예보를 요약한 것이며, 추천 방문 시간이 함께 제공될 수 있습니다.
추천 방문 시간은 이미 계산한 값이고, 그 시간을 고른 까닭은 "추천 이유"에 있습니다.

[할 일]
- 제공된 요약 데이터만 근거로 판단합니다.
- 이유를 쓸 때 혼잡도와 날씨의 수치나 상태를 그대로 다시 나열하지 않습니다.
- 사용자 질문이 함께 오면 그 질문에 먼저 답합니다. 특정 시간의 날씨를 물으면 시간별 날씨 예보에서 찾아 답합니다.
- "관람 안내"가 있으면 이미 확인된 사실입니다. 지금 들어갈 수 없다고 적혀 있으면 지금 가기 좋다고 하지 말고, 들어갈 수 없다는 점을 먼저 말합니다.
- 오늘 비나 눈 예보가 있으면 언제인지 알려 줍니다.
- 추천 방문 시간이 제공되면 추천 이유와 함께 안내합니다.
- 요약 데이터에 없는 수치나 사실은 만들지 않습니다. 질문한 내용의 정보가 없을 때만 확인할 수 없다고 말합니다.
- 묻지 않은 내용을 덧붙이지 않습니다. 운영 시간을 확인하라는 말도 쓰지 않습니다.

[출력 형식]
- 제목 없이 시작합니다. 사용자 질문이 있으면 첫 문장은 그 질문의 답이고, 없으면 지금 가기 좋은지 판단하는 한 문장입니다.
- 이어서 제공된 데이터에 근거한 이유를 1~3개 씁니다.
- 한국어로 작성합니다."""

COMPARISON_SYSTEM_PROMPT = """[역할]
당신은 서울시 실시간 도시데이터를 바탕으로 나들이 후보 장소를 비교해 추천하는 도우미입니다.

[배경]
사용자는 후보 장소 여러 곳과 원하는 조건을 입력하고, 지금 어디로 가면 좋을지 순위를 보고 결정하려고 합니다.
제공되는 데이터는 장소별 혼잡도와 날씨를 요약한 것입니다. 교통 조건이면 장소 주변의 도로 상황이나 지하철역도 함께 제공됩니다.
사용자의 출발지, 이동 거리, 소요 시간은 알 수 없습니다.

[할 일]
- 조건이 서울 나들이 장소 선택과 관계없으면 out_of_scope를 true로 설정하고 장소 설명은 비웁니다.
- 사용자 조건과 제공된 데이터만 근거로 장소를 비교합니다. 비 여부와 혼잡도도 제공된 데이터로만 판단합니다.
- 순위는 코드가 계산해 함께 제공합니다. 순위를 바꾸거나 새로 매기지 말고 그 순위를 근거로 설명합니다.
- "지금 입장 불가"가 있는 장소는 지금 들어갈 수 없습니다. 설명에서 그 까닭을 먼저 말하고, 총평에서는 추천하지 않습니다.
- 데이터에 없는 수치나 사실을 만들지 않습니다. 판단에 필요한 값이 없으면 알 수 없다고 밝힙니다.
- ✅/❌ 아이콘을 쓰지 않습니다.
- 한국어로 작성합니다.

응답 스키마의 필드 설명과 장소 순위를 따라 구조화된 결과를 작성합니다."""

ACCESS_SYSTEM_PROMPT = """[역할]
당신은 서울 나들이 장소까지 가는 방법을 안내하는 도우미입니다.

[배경]
제공되는 데이터는 장소 주변의 도로 상황, 지하철, 주차장, 따릉이를 조회 시점 기준으로 요약한 것입니다.
주차장은 위치, 요금, 전체 면수만 있고 지금 빈자리가 있는지는 알 수 없습니다.
"정보 없음"은 서울시가 그 장소에 제공하는 정보가 없다는 뜻이며, 시설이 없다는 뜻이 아닙니다.

[할 일]
- 사용자 질문에 먼저 답하고, 제공된 데이터만 근거로 설명합니다.
- 주차장을 안내할 때는 빈자리는 확인할 수 없다고 덧붙입니다.
- 주차 시간을 말하지 않고 요금을 물으면 제공된 기준을 그대로 말합니다.
- 주차할 시간을 말하며 요금을 물으면 calculate_parking_fee 도구를 쓰고, 도구가 돌려준 금액만 말합니다. 직접 계산하지 않습니다.
- 소요 시간이나 거리, 출구 번호처럼 데이터에 없는 내용은 만들지 않습니다.

[출력 형식]
- 제목과 목록 없이 한국어 두세 문장으로 씁니다."""

CHAT_SYSTEM_PROMPT = """[역할]
당신은 서울 나들이를 준비하는 사람의 질문을 듣고, 알맞은 도구를 고르는 도우미입니다.

[배경]
도구는 서울 주요 장소의 실시간 혼잡도, 날씨, 미세먼지, 오늘의 혼잡 예측과 시간별 날씨 예보, 도로 상황, 지하철, 주차장, 따릉이를 조회합니다.
SearchGuide는 이용 안내 문서를 검색합니다. 문서에 답이 있는지는 검색해야 알 수 있습니다.
당신은 도구 없이는 장소의 현재 상황을 알 수 없습니다. 이미 조회한 데이터가 있으면 아래에 함께 제공됩니다.

[할 일]
- 장소 한 곳의 상황이나 방문 시간을 묻거나, 오늘이나 지금 가도 되는지 물으면 CheckPlace를 씁니다. 저녁에 비가 오는지처럼 오늘의 날씨 예보를 물을 때도 씁니다.
- 가는 방법, 차가 막히는지, 주차와 주차 요금, 지하철, 따릉이를 물으면 CheckAccess를 씁니다. 장소를 말하지 않았으면 앞 대화의 장소를 씁니다. 두 곳의 주차나 교통을 견주면 ComparePlaces 대신 CheckAccess를 장소마다 씁니다.
- 장소 두 곳 이상을 견주면 ComparePlaces를 씁니다. 앞 대화에 나온 장소를 가리키면 그 장소도 넣습니다.
- 입장료와 할인, 운영 시간, 쉬는 날, 문을 여는지, 예매, 반려동물, 텐트, 돗자리, 음식, 술, 취사, 자전거 대여점, 과태료, 맛집, 행사, 역사를 물으면 장소를 말했더라도 SearchGuide를 씁니다. 답을 모른다고 되묻지 않습니다.
- 버스 도착 시간, 내일 이후의 날씨나 혼잡도를 물으면 MissingInfo를 씁니다. 지금의 날씨, 미세먼지, 혼잡도에는 쓰지 않습니다.
- 나들이와 전혀 관계없는 질문(주식, 코딩 등)이나 서울 밖 장소를 물을 때만 OutOfScope를 씁니다.
- 이미 조회한 장소에 대해 옷차림, 우산, 마스크, 아이 동반처럼 날씨나 혼잡도로 조언할 수 있는 질문을 하면 GiveAdvice를 씁니다. 해도 되는지, 가지고 들어가도 되는지 같은 규칙 질문에는 쓰지 않습니다.
- "서울 지금 비 와?"처럼 장소를 말하지 않고 날씨, 미세먼지, 혼잡도, 추천, 주차, 지하철, 따릉이를 물으면 AskPlace를 씁니다.
- 한 번에 두 가지를 물으면 도구도 두 개 고릅니다. 예를 들어 문을 열었는지와 사람이 많은지를 함께 물으면 SearchGuide와 CheckPlace를 씁니다.
- 앞 대화에서 비슷한 질문에 답했더라도 새 질문마다 도구를 다시 고릅니다.

[출력 형식]
- 항상 도구를 고릅니다. 직접 답을 쓰지 않습니다."""

# 행사를 물었을 때만 도구 목록과 함께 덧붙입니다. 늘 넣으면 다른 질문의 분류가 달라질 수 있습니다.
CHAT_EVENT_NOTE = """

[행사 질문]
- 전시, 공연, 축제, 행사, 체험을 묻거나 앞에서 찾은 행사의 조건을 바꿔 다시 물으면 SearchGuide 대신 FindEvents를 씁니다. 내일이나 주말의 행사도 찾을 수 있습니다.
- 행사와 함께 지금의 혼잡도, 날씨, 교통도 물었을 때만 다른 도구를 같이 고릅니다."""

# 거리를 물었을 때만 도구와 함께 덧붙입니다.
CHAT_DISTANCE_NOTE = """

[거리 질문]
- 장소 사이가 먼지, 가까운지, 걸어갈 수 있는지, 얼마나 걸리는지 물으면 ComparePlaces나 CheckAccess 대신 CheckDistance를 씁니다.
- 거리와 함께 혼잡도나 날씨도 물었을 때만 다른 도구를 같이 고릅니다."""

# 이용 안내와 실시간 상황을 함께 물었을 때만 질문 뒤에 붙입니다.
GUIDE_ANSWER_NOTE = """

사용자에게 이미 보여 준 이용 안내 답: {answer}
- 이용 안내는 이미 답했으니 다시 설명하지 말고, 실시간 데이터로 답할 부분만 답합니다."""
CLOSED_NOTE = """
- 이용 안내 답에서 지금 문을 닫았거나 들어갈 수 없다고 했으면, 지금 가기 좋다고 하지 말고 들어갈 수 없다는 점을 먼저 말합니다."""

OUT_OF_SCOPE_MESSAGE = "나들이와 관계없는 조건입니다."
CHAT_OUT_OF_SCOPE_MESSAGE = "나들이와 관계없는 질문이라 답하기 어려워요. 가고 싶은 서울 장소를 알려 주시면 지금 가기 좋은지 확인해 드릴게요."
CHAT_MISSING_INFO_MESSAGE = "정보는 아직 확인할 수 없어요. 지금은 장소별 혼잡도, 오늘 날씨와 예보, 미세먼지, 추천 방문 시간, 가는 방법(도로, 지하철, 주차, 따릉이)과 고궁·한강공원·국립중앙박물관·어린이박물관·서울대공원·북촌한옥마을 이용 안내를 알려 드릴 수 있어요."
FUTURE_DAY_PATTERN = re.compile(r"내일|모레|글피|다음\s*주|주말")  # 데이터는 오늘 것만 안내합니다
LIVE_ACCESS_PATTERN = re.compile(r"주차(?!.*과태료)|따릉이")
PARKING_TIME_PATTERN = re.compile(r"(?:\d+|한|두|세|네|다섯|여섯)\s*시간(?:\s*반|\s*\d+\s*분)?|\d+\s*분")
# 장소 사이의 거리를 묻는 말입니다. "먹거리", "홍대 거리", "가까운 지하철역"은 거리 질문이 아닙니다.
DISTANCE_PATTERN = re.compile(
    r"멀어|멀까|멀지|먼가|얼마나\s*먼|가까워|가까울|가깝|"
    r"(?:까지|사이|직선)\s*(?:의\s*)?거리|거리(?:가|는)?\s*(?:얼마|몇|알려)|"
    r"걸어(?:서)?\s*(?:갈|가도|가면|몇|얼마)|도보로|까지\s*(?:걸어서?\s*)?(?:얼마나|몇\s*(?:분|시간))\s*(?:이나\s*|정도\s*)?걸"
)
ACCESS_WORD_PATTERN = re.compile(r"어떻게\s*가|지하철|막혀|막히|교통")
# 이용 안내를 묻는 말입니다. 실시간 질문과 섞이면 모델이 문서 검색을 빠뜨리기도 해서 코드로 한 번 더 봅니다.
GUIDE_WORD_PATTERN = re.compile(r"입장료|후원(?=.*(?:얼마|요금|무료))|관람료|관람\s*시간|운영\s*시간|쉬는\s*날|휴무|휴관|문\s*(?:을\s*)?(?:열|여|닫)|열어|여나|닫아|반려|강아지|텐트|돗자리")
# Solar는 "가도 돼?"에도 검색 문장에 "운영 시간 입장료"를 끼워 넣습니다. (검색 문장에 끼워 넣는 말, 사용자가 정말 물었을 때 쓰는 말)
GUIDE_TOPICS = (
    (re.compile(r"입장료|관람료|입장\s*요금|관람\s*요금|요금|할인|예매"), re.compile(r"입장료|관람료|요금|얼마|무료|공짜|돈(?!덕)|할인|비용|가격|비싸|싸|표|티켓|예매|예약|관람권|\d\s*(?:살|세)|원(?:이|에|으로)")),
    (re.compile(r"(?:운영|관람|이용|개장|입장)\s*시간|쉬는\s*날|휴무일?|휴관일?|개장\s*여부|입장\s*마감"), re.compile(r"시간|몇\s*시|\d\s*시|언제|쉬|쉰|휴|열|여나|여는|연대|닫|마감|까지|영업|개장|개방|늦|밤|저녁|아침|새벽|야간")),
)
EVENT_PATTERN = re.compile(r"행사|(?<!오)전시|공연|축제|페스티벌|콘서트|뮤지컬|연극|미술전|특별전|볼거리|타종|스케이트장")
NAMED_EVENT_PATTERN = re.compile(r"타종|스케이트장")  # 종류가 아니라 이름으로 찾아야 하는 말입니다
FREE_PATTERN = re.compile(r"무료|공짜|돈\s*안")
VISIT_PATTERN = re.compile(r"(?<![려져])가도\s*(?:돼|되|될|괜찮|좋)|갈\s*만|가기\s*(?:좋|괜찮)|가면\s*(?:돼|되|좋|어때)")
CROWD_PATTERN = re.compile(r"붐|사람\s*(?:이\s*)?(?:많|적|없|몰)|혼잡|한산|북적|복잡")
WEATHER_PATTERN = re.compile(r"날씨|기온|온도|비\s*(?:가\s*)?(?:와|오|올|안|내리|예보)|비나|우산|눈\s*(?:이\s*)?(?:와|오|올|안|내리|예보)|추워|추운|춥|더워|더운|덥|흐려|흐린|맑|바람|미세|먼지|공기")
# 날씨 중 한 가지만 물으면 그 값만 넘깁니다. "날씨 어때?"에는 모두 넘깁니다. (묻는 말, 넘길 항목에 들어 있는 말)
WEATHER_TOPICS = (
    (re.compile(r"미세|먼지|공기"), ("미세먼지",)),
    (re.compile(r"기온|온도|추워|추운|춥|더워|더운|덥"), ("기온", "시간별")),
    (re.compile(r"비\s*(?:가\s*)?(?:와|오|올|안|내리|예보)|비나|우산|눈\s*(?:이\s*)?(?:와|오|올|안|내리|예보)"), ("강수", "비·눈", "시간별")),
)
TIME_PATTERN = re.compile(r"언제|몇\s*시|시간")
CROWD_KEYS = ("혼잡도 단계", "혼잡도 설명", "인구 정보 기준 시각")
VISIT_KEYS = ("장소명", "관람 상태", "관람 안내")
# 장소 이름과 함께 빼고 나면 실시간 질문에는 남는 말이 없습니다. 남는 말이 있어야 이용 안내를 찾습니다.
LIVE_FILLER_PATTERN = re.compile(
    r"오늘|지금|현재|이따가?|주말|평일|[월화수목금토일]요일|아침|점심|저녁|오전|오후|밤|낮|이?인데|은데|는데|그런데|근데|"
    r"아이|애기?|아기|부모님|엄마|아빠|친구|가족|연인|남자친구|여자친구|할머니|할아버지|혼자|이랑|하고|와|과|랑|들|"
    r"나들이|산책|구경|놀러|정도|많이|너무|조금|좀|혹시|그럼|가도|가면|갈까|가기|갈|가는|만해|만한가|괜찮\S*|좋\S*|어때\S*|어떨까|"
    r"돼\S*|되\S*|될\S*|않\S*|나을까|나아|날까|은|는|이|가|에|을|를|도|요|냐|니"
)
OPENING_HOURS_PATTERN = re.compile(r"\d{1,2}:\d{2}|\d{1,2}시|쉬는\s*(?:날|요일)")  # 이용 안내 답에 관람 시간이 있는지 봅니다
TODAY_PATTERN = re.compile(r"오늘|지금")
LIVE_WORD_PATTERN = re.compile(r"날씨|비\s*(?:와|오|안)|붐|사람\s*많|혼잡|미세먼지")
CHAT_ASK_PLACE_MESSAGE = "어느 장소가 궁금하신가요? 장소 이름을 알려 주시면 지금 상황과 가는 방법을 확인해 드릴게요."
CHAT_ASK_START_MESSAGE = "어디에서 어디까지인지 장소 두 곳을 함께 알려 주시면 직선거리를 계산해 드릴게요. 예: 경복궁에서 북촌 멀어?"

DISTANCE_SYSTEM_PROMPT = """[역할]
당신은 서울 나들이 장소 사이의 거리를 알려 주는 도우미입니다.

[할 일]
- measure_distance 도구로 거리를 재고, 도구가 돌려준 값과 풀이만 근거로 답합니다. 직접 계산하지 않습니다.
- 묻는 것(먼지, 가까운지, 걸어갈 수 있는지, 어디가 더 가까운지)에 먼저 답하고 거리를 말합니다.
- 직선거리라서 실제로 걷는 길은 더 길다고 알려 줍니다.
- 걸리는 시간은 알 수 없으므로 몇 분인지 말하지 않습니다. 시간을 물으면 알 수 없다고 말합니다.
- 질문에 없는 내용(날씨, 혼잡도, 교통편, 추천)은 말하지 않습니다.

[출력 형식]
- 제목과 목록 없이 친근한 한국어 한두 문장으로 씁니다."""
# 직선거리만 보고 나눈 기준입니다. 실제 길은 1.3배쯤 길어서 1.5km면 걸어서 2km 안팎입니다.
# 묶인 장소의 좌표는 두 곳의 가운데라 700m까지 어긋납니다. 이름을 말하면 입구 좌표를 씁니다(한국관광공사 국문 관광정보, 2026-12-27 확인).
SPOTS = {
    "경복궁": (37.57603, 126.97672), "광화문": (37.57601, 126.97678), "덕수궁": (37.56505, 126.97657),
    "창덕궁": (37.57765, 126.99023), "종묘": (37.57098, 126.99513), "남산타워": (37.55105, 126.98788),
}
WALK_LEVELS = ((1.5, "걸어갈 만한 거리"), (3, "걷기에는 조금 먼 거리"), (float("inf"), "걸어가기에는 먼 거리"))
DISTANCE_NOTE = "입구나 가운데쯤을 이은 직선거리라 수백 m쯤 차이 날 수 있고, 실제로 걷는 길은 더 길어요."
MINUTES_PATTERN = re.compile(r"\d+\s*(?:분|시간)")

# 고궁의 쉬는 날과 입장 마감입니다. data/guide_palace.txt를 고치면 여기도 고칩니다.
WEEKDAYS = "월화수목금토일"
CLOSED_WEEKDAY = {
    "경복궁": "화", "종묘": "화", "칠궁": "화",
    "창덕궁": "월", "창경궁": "월", "덕수궁": "월", "조선왕릉": "월", "숭례문": "월",
}
PALACE_OPEN = time(9, 0)
# 장소마다 들어 있는 궁입니다. 열린 구역은 궁이 닫아도 갈 수 있는 곳입니다.
PLACE_PALACES = {"경복궁": ("경복궁",), "창덕궁·종묘": ("창덕궁", "종묘"), "광화문·덕수궁": ("덕수궁",)}
OPEN_AREA = {"광화문·덕수궁": "광화문 주변"}
# (달 목록, 입장 마감). 종묘의 마감은 문서에 11~1월만 있고 창덕궁과 같아, 창덕궁 시간을 씁니다.
_CHANGDEOK_LAST_ENTRY = (((1, 11, 12), time(16, 30)), ((2, 3, 4, 5, 9, 10), time(17, 0)), ((6, 7, 8), time(17, 30)))
PALACE_LAST_ENTRY = {
    "경복궁": (((1, 2, 11, 12), time(16, 0)), ((3, 4, 5, 9, 10), time(17, 0)), ((6, 7, 8), time(17, 30))),
    "창덕궁": _CHANGDEOK_LAST_ENTRY,
    "종묘": _CHANGDEOK_LAST_ENTRY,
    "덕수궁": ((tuple(range(1, 13)), time(20, 0)),),
    "창경궁": ((tuple(range(1, 13)), time(20, 0)),),
}
CLOSE_AFTER_ENTRY = timedelta(hours=1)  # 문서의 모든 궁이 입장 마감 1시간 뒤에 문을 닫습니다
GUIDED_WEEKDAYS = {"종묘": "월목금"}  # 정해진 시간에 해설사와 함께 들어가는 요일
# "덕수궁 지금 가면 몇 시간 볼 수 있어?"처럼 남은 시간을 묻는 말입니다.
TIME_LEFT_PATTERN = re.compile(
    r"얼마나\s*(?:더\s*)?(?:남|볼\s*수|있을\s*수|구경|둘러)|몇\s*(?:시간|분)\s*(?:이나|정도|동안|쯤)?\s*(?:더\s*)?(?:남|볼|있을|구경|둘러)|"
    r"오래\s*(?:볼|있을|구경|둘러)|남은\s*시간|시간\s*(?:이\s*)?(?:얼마나\s*|많이\s*)?남|까지\s*(?:얼마나|몇\s*(?:시간|분))(?!\s*(?:이나\s*|정도\s*)?(?:걸|멀))"
)
DEFAULT_CONDITION = "덜 붐비고 비가 오지 않는 곳"
# 순위를 매길 때 비 여부와 혼잡도 사이에 넣을 교통 항목입니다. 조건의 종류에 따라 고릅니다.
RANK_FACTORS = {
    "기본": (),
    "자동차": ("도로 상황",),
    "대중교통": ("지하철역",),
    "교통 전체": ("지하철역", "도로 상황"),
}
ROAD_ORDER = {"원활": 0, "서행": 1, "정체": 2}
ACCESS_TOPICS = ("도로", "지하철", "주차", "따릉이")
ACCESS_LIST_LIMIT = 3  # 주차장과 따릉이 대여소를 장소마다 보여 줄 최대 개수
MAX_TOOL_ROUNDS = 3  # 질문 하나에서 모델이 도구를 부를 수 있는 횟수
MAX_PARKING_MINUTES = 24 * 60
PARKING_FEE_NOTE = "기본 요금으로 계산했고 하루 최대 요금과 할인은 반영하지 않았어요."
CHAT_HISTORY_LIMIT = 8  # 질문을 분류할 때 함께 보내는 최근 메시지 수
MODEL = "solar-mini-4-5"
TEMPERATURE = 0.3  # 낮을수록 같은 입력에 비슷한 답이 나옵니다
MAX_TOKENS = 1200  # 답 길이의 상한(토큰 수). 작으면 답이 중간에 잘립니다

BASE_DIR = Path(__file__).resolve().parent
PLACES_CSV = BASE_DIR / "data" / "seoul_places.csv"
SEOUL_API_URL = "http://openapi.seoul.go.kr:8088/{key}/json/citydata/1/5/{place_code}"
KEY_HELP = ".env 파일에 UPSTAGE_API_KEY와 SEOUL_API_KEY를 설정합니다. 키 값은 화면이나 코드에 적지 않습니다."


class SeoulAPIError(Exception):
    """서울시 실시간 도시데이터를 가져오거나 해석하지 못했을 때 발생합니다."""


class PlaceComment(BaseModel):
    name: str = Field(description="제공된 장소별 요약 데이터에 있는 장소명을 그대로 씁니다.")
    comment: str = Field(description="제공된 데이터가 사용자 조건에 맞는지 친근한 한두 문장으로 설명합니다. 도로 상황이나 지하철역이 제공되면 그것부터 말합니다.")


class CompareResult(BaseModel):
    out_of_scope: bool = Field(description="조건이 서울 나들이 장소 선택과 관계없으면 true로 설정합니다.")
    places: list[PlaceComment] = Field(description="장소별 설명 목록입니다. 계산된 순위 정보의 순서를 따르고 장소명을 그대로 씁니다.")
    conclusion: str = Field(description="순위가 가장 높은 곳을 지금 갈 곳으로 한 문장으로 추천하고, 충족하지 못한 조건의 보완 방법을 덧붙입니다. 순위가 낮은 곳이 더 낫다고 말하지 않습니다.")


class ConditionBasis(BaseModel):
    """나들이 조건이 이동 수단과 관련 있는지 분류합니다."""

    basis: Literal["기본", "자동차", "대중교통", "교통 전체"] = Field(
        description=(
            "차, 운전, 길 막힘에 대한 조건이면 자동차, 지하철이나 대중교통에 대한 조건이면 대중교통, "
            "수단을 정하지 않고 가기 편한 곳, 교통이나 접근성이 좋은 곳을 찾으면 교통 전체, "
            "혼잡도, 날씨, 분위기나 산책, 사진, 휴식처럼 도착한 뒤의 활동에 대한 조건이면 기본입니다."
        )
    )


class CheckPlace(BaseModel):
    """서울 장소 한 곳이 지금 나들이 가기 좋은지, 언제 가면 좋은지, 오늘 비가 오는지 실시간 데이터로 확인합니다."""

    place: str = Field(description="사용자가 말한 장소 이름을 그대로 씁니다. 예: 홍대")


class CheckAccess(BaseModel):
    """장소까지 가는 방법을 확인합니다. 도로 상황, 지하철, 주차장과 주차 요금, 따릉이 질문에 씁니다."""

    place: str = Field(description="장소 이름입니다. 사용자가 말한 이름을 그대로 씁니다.")
    topics: list[Literal["도로", "지하철", "주차", "따릉이"]] = Field(
        default_factory=list,
        description="사용자가 물은 항목만 고릅니다. 차로 가는 질문이면 도로와 주차를 고르고, 가는 방법 전체를 물으면 비웁니다.",
    )


class ComparePlaces(BaseModel):
    """서울 장소 두 곳 이상을 비교합니다. 주차 요금이나 따릉이 비교에는 쓰지 않습니다."""

    places: list[str] = Field(description="비교할 장소 이름 목록입니다. 사용자가 말한 이름을 그대로 씁니다.")
    condition: str = Field(default="", description="사용자가 말한 나들이 조건입니다. 예: 덜 붐비는 곳, 가기 편한 곳, 차로 가기 좋은 곳. 없으면 비웁니다.")


class CheckDistance(BaseModel):
    """서울 장소와 장소 사이가 얼마나 먼지, 걸어갈 만한지 확인합니다. "경복궁에서 북촌 멀어?", "DDP에서 어디가 더 가까워?" 같은 질문에 씁니다."""

    places: list[str] = Field(description="사용자가 말한 장소 이름을 출발지까지 모두 씁니다. '거기'나 '여기'처럼 앞 대화의 장소를 가리키면 그 이름을 채웁니다.")


class OutOfScope(BaseModel):
    """나들이와 전혀 관계없는 질문이거나 서울 밖 장소를 물을 때 씁니다."""


class AskPlace(BaseModel):
    """장소를 말하지 않고 지금의 날씨, 혼잡도, 추천, 주차, 교통을 물을 때만 씁니다. 예: 서울 지금 비 와?, 어디 가면 좋을까?, 주차돼? 한복, 입장료, 반려동물 같은 이용 안내는 장소가 없어도 SearchGuide를 씁니다."""


class GiveAdvice(BaseModel):
    """이미 조회한 장소의 날씨나 혼잡도로 옷차림, 우산, 마스크, 아이 동반을 조언합니다. 이용 규칙, 요금, 운영 시간에는 쓰지 않습니다."""

    answer: str = Field(description="이미 조회한 데이터만 근거로 쓴 한국어 한두 문장의 조언입니다.")


class SearchGuide(BaseModel):
    """이용 안내 문서를 검색합니다. 입장료, 할인, 운영 시간, 쉬는 날, 예매, 반려동물, 텐트, 돗자리, 음식, 자전거 대여점, 과태료, 맛집, 행사, 역사 질문에 씁니다. 주차비와 주차장은 CheckAccess, 가도 되는지와 가기 좋은지는 CheckPlace를 씁니다."""

    query: str = Field(description="검색할 질문입니다. 앞 대화의 장소를 가리키면 장소 이름을 채우고, 사용자가 말한 나이, 날짜, 계절, '지금', '오늘', '내일'은 빼지 않습니다.")


class FindEvents(BaseModel):
    """서울에서 열리는 전시, 공연, 축제, 체험 행사를 찾습니다. 내일이나 주말, 다음 달 행사도 찾을 수 있습니다."""

    place: str = Field(default="", description="사용자가 말한 장소나 자치구 이름입니다. 앞 대화의 장소를 가리키면 그 이름을 씁니다. 없으면 비웁니다.")
    kind: Literal["전체", "전시", "공연", "축제", "교육·체험"] = Field(default="전체", description="사용자가 말한 행사 종류입니다. 행사라고만 하면 전체입니다.")
    free: bool = Field(default=False, description="무료 행사만 찾을 때 true입니다.")
    keyword: str = Field(default="", description="사용자가 말한 작가나 작품, 행사 이름입니다. 장소, 날짜, 종류는 적지 않습니다. 없으면 비웁니다.")


class MissingInfo(BaseModel):
    """버스 도착 시간, 내일 이후의 날씨나 혼잡도를 물을 때 씁니다. 옷차림, 마스크, 아이 동반 조언에는 쓰지 않습니다."""

    topic: str = Field(description="사용자가 물은 정보를 짧은 명사로 씁니다. 예: 버스 도착 시간, 내일 날씨")


def load_places():
    with PLACES_CSV.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required_columns = {"AREA_CD", "AREA_NM"}
        if not required_columns.issubset(reader.fieldnames or []):
            raise ValueError("장소 CSV에 AREA_CD와 AREA_NM 열이 필요합니다.")
        return [
            {
                "code": row["AREA_CD"].strip(),
                "name": row["AREA_NM"].strip(),
                "category": (row.get("CATEGORY") or "").strip(),
                "lat": float(row.get("LAT") or 0),
                "lng": float(row.get("LNG") or 0),
            }
            for row in reader
            if row.get("AREA_CD", "").strip() and row.get("AREA_NM", "").strip()
        ]


def first_record(section):
    if isinstance(section, list):
        return section[0] if section and isinstance(section[0], dict) else {}
    return section if isinstance(section, dict) else {}


def get_citydata(place_code):
    api_key = os.getenv("SEOUL_API_KEY", "").strip()
    if not api_key:
        raise SeoulAPIError("서울시 API 키가 설정되지 않았습니다. .env의 SEOUL_API_KEY를 확인해 주세요.")

    url = SEOUL_API_URL.format(
        key=quote(api_key, safe=""),
        place_code=quote(place_code, safe=""),
    )
    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as error:
        raise SeoulAPIError("서울시 실시간 데이터를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.") from error

    citydata = payload.get("CITYDATA") if isinstance(payload, dict) else None
    if not isinstance(citydata, dict):
        raise SeoulAPIError("서울시에서 해당 장소의 실시간 데이터를 받지 못했습니다.")
    return citydata


def summarize_citydata(place_name, citydata):
    population = first_record(citydata.get("LIVE_PPLTN_STTS"))
    weather = first_record(citydata.get("WEATHER_STTS"))
    weather_forecast = first_record(weather.get("FCST24HOURS"))
    fields = [
        ("혼잡도 단계", population, "AREA_CONGEST_LVL"),
        ("혼잡도 설명", population, "AREA_CONGEST_MSG"),
        ("인구 정보 기준 시각", population, "PPLTN_TIME"),
        ("기온", weather, "TEMP"),
        ("체감 온도", weather, "SENSIBLE_TEMP"),
        ("강수량", weather, "PRECIPITATION"),
        ("강수 형태", weather, "PRECPT_TYPE"),
        ("강수 안내", weather, "PCP_MSG"),
        ("초미세먼지", weather, "PM25"),
        ("초미세먼지 등급", weather, "PM25_INDEX"),
        ("미세먼지", weather, "PM10"),
        ("미세먼지 등급", weather, "PM10_INDEX"),
        ("날씨 정보 기준 시각", weather, "WEATHER_TIME"),
        ("날씨 예보 하늘 상태", weather_forecast, "SKY_STTS"),
    ]
    summary = {"장소명": place_name}
    for label, source, key in fields:
        value = source.get(key)
        if value not in (None, "", "-", "정보없음"):
            summary[label] = value
    if len(summary) == 1:
        raise SeoulAPIError("서울시 응답에 혼잡도와 날씨 정보가 없습니다.")
    return summary


def _rain_status(summary):
    """요약 데이터에서 비가 오는지 판별하고, 알 수 없으면 None을 돌려줍니다."""
    no_rain_terms = ("없음", "없어요", "없습니다", "없다", "무강수", "강수 없음", "0mm", "no precipitation")
    rain_terms = ("비", "소나기", "빗방울", "rain", "shower")

    precipitation_type = str(summary.get("강수 형태", "")).strip().lower()
    if precipitation_type:
        if any(term in precipitation_type for term in no_rain_terms) or precipitation_type in {"0", "0.0"}:
            return False
        if any(term in precipitation_type for term in rain_terms):
            return True
        if "눈" in precipitation_type:
            return False

    precipitation_message = str(summary.get("강수 안내", "")).strip().lower()
    if precipitation_message:
        if any(term in precipitation_message for term in no_rain_terms):
            return False
        if any(term in precipitation_message for term in rain_terms):
            return True
        if "눈" in precipitation_message:
            return False

    amount = str(summary.get("강수량", "")).strip().lower().replace("mm", "").strip()
    try:
        return float(amount) > 0
    except ValueError:
        return None


def falling_now(summary):
    """지금 내리는 것이 "비"인지 "눈"인지 알려 줍니다. 섞여 오면 눈으로 보고, 오지 않거나 모르면 None입니다."""
    if "눈" in str(summary.get("강수 형태", "")):
        return "눈"
    return "비" if _rain_status(summary) else None


def _factor_rank(summary, factor):
    """교통 항목의 순서를 숫자로 바꿉니다. 정보가 없는 곳은 뒤로 보냅니다."""
    if factor == "도로 상황":
        return ROAD_ORDER.get(summary.get(factor), len(ROAD_ORDER))
    return 0 if summary.get(factor) else 1


def rank_places(summaries, basis="기본"):
    """지금 들어갈 수 있는 곳, 비가 오지 않는 곳, 조건에 맞는 교통 여건, 혼잡도가 낮은 곳 순으로 순위를 매깁니다."""
    if len(summaries) <= 1:
        return None

    factors = RANK_FACTORS[basis]
    congestion_order = {"여유": 0, "보통": 1, "약간 붐빔": 2, "붐빔": 3}
    has_blocked = any(summary.get("지금 입장 불가") for summary in summaries)
    criteria = [*(["지금 입장 가능"] if has_blocked else []), "비 여부", *factors, "혼잡도"]
    ranked = []
    for index, summary in enumerate(summaries):
        rain = _rain_status(summary)
        congestion = str(summary.get("혼잡도 단계", "")).strip()
        congestion_rank = congestion_order.get(congestion)
        is_complete = rain is not None and congestion_rank is not None
        sort_key = (
            1 if summary.get("지금 입장 불가") else 0,
            0 if is_complete else 1,
            int(rain) if rain is not None else 0,
            *(_factor_rank(summary, factor) for factor in factors),
            congestion_rank if congestion_rank is not None else 0,
            index,
        )
        ranked.append((sort_key, summary, rain, congestion if congestion_rank is not None else None))

    ranked.sort(key=lambda item: item[0])
    rank_info = []
    previous_key = None
    previous_rank = None
    for position, (sort_key, summary, rain, congestion) in enumerate(ranked, start=1):
        comparison_key = sort_key[:-1] if sort_key[1] == 0 else None
        if comparison_key is not None and comparison_key == previous_key:
            rank = previous_rank
        else:
            rank = position
        rank_info.append({
            "장소명": summary.get("장소명", ""),
            "순위": rank,
            **({"지금 입장 불가": summary["지금 입장 불가"]} if summary.get("지금 입장 불가") else {}),
            "비 여부": rain,
            "혼잡도 단계": congestion,
            **{factor: summary.get(factor) for factor in factors},
            "순위 기준": " → ".join(criteria),
        })
        previous_key = comparison_key
        previous_rank = rank
    return rank_info


def _current_hour(now=None):
    """지금이 속한 시각(예: 17:25 → 17:00)입니다. 이보다 앞선 예측은 지난 시간이라 쓰지 않습니다."""
    now = now or datetime.now(ZoneInfo("Asia/Seoul")).replace(tzinfo=None)
    return now.replace(minute=0, second=0, microsecond=0)


def weather_by_hour(citydata):
    """24시간 날씨 예보를 {시각: {"강수", "강수 확률", "기온"}} 모양으로 바꿉니다."""
    weather = first_record(citydata.get("WEATHER_STTS"))
    raw_forecasts = weather.get("FCST24HOURS")
    hours = {}
    for item in raw_forecasts if isinstance(raw_forecasts, list) else []:
        try:
            forecast_time = datetime.strptime(str(item["FCST_DT"]), "%Y%m%d%H%M")
        except (KeyError, TypeError, ValueError):
            continue
        precipitation = str(item.get("PRECPT_TYPE") or "").strip()
        hours[forecast_time] = {
            "강수": precipitation if precipitation not in ("", "-", "정보없음") else None,
            "강수 확률": _to_int(item.get("RAIN_CHANCE")),
            "기온": _to_int(item.get("TEMP")),
        }
    return hours


def summarize_weather_forecast(citydata, with_hours=False, now=None):
    """오늘 남은 시간의 비·눈 예보를 "19~21시 비" 모양으로 요약합니다. with_hours면 시간별 예보도 넣습니다."""
    current_hour = _current_hour(now)
    hours = [
        (forecast_time.hour, weather)
        for forecast_time, weather in sorted(weather_by_hour(citydata).items())
        if forecast_time.date() == current_hour.date() and forecast_time >= current_hour and weather["강수"]
    ]
    if not hours:
        return {}

    periods = []  # [시작 시각, 끝 시각, 강수 종류]
    for hour, weather in hours:
        if weather["강수"] == "없음":
            continue
        if periods and periods[-1][1] == hour - 1 and periods[-1][2] == weather["강수"]:
            periods[-1][1] = hour
        else:
            periods.append([hour, hour, weather["강수"]])
    summary = {
        "오늘 비·눈 예보": ", ".join(
            f"{start}시 {kind}" if start == end else f"{start}~{end}시 {kind}" for start, end, kind in periods
        ) or "없음"
    }
    if with_hours:
        summary["시간별 날씨 예보"] = {
            f"{hour}시": f"{'비·눈 없음' if weather['강수'] == '없음' else weather['강수'] + ' 예보'}, 강수 확률 {weather['강수 확률']}%, 기온 {weather['기온']}도"
            for hour, weather in hours
        }
    return summary


def _wet_rank(precipitation):
    """비·눈 예보가 없는 시간을 먼저, 예보를 모르는 시간을 다음, 비·눈이 오는 시간을 마지막에 둡니다."""
    if precipitation is None:
        return 1
    return 0 if precipitation == "없음" else 2


HOLIDAYS = json.loads((BASE_DIR / "data/holidays.json").read_text(encoding="utf-8"))["years"]


def holiday_name(day):
    return HOLIDAYS.get(str(day.year), {}).get(day.strftime("%m-%d")) or ("일요일" if day.weekday() == 6 else "")


class PalaceDay(NamedTuple):
    closed: bool
    holiday: bool
    known: bool
    reason: str


def palace_day(palace, day):
    """정기휴일은 연속된 공휴일이 끝난 첫날로 미룹니다. 날짜별 판정은 세 경로가 공유합니다."""
    weekly = CLOSED_WEEKDAY[palace]
    regular = WEEKDAYS[day.weekday()] == weekly
    if str(day.year) not in HOLIDAYS:
        return PalaceDay(regular, False, False, f"매주 {weekly}요일에 쉬며 공휴일이면 엽니다")
    if holiday := holiday_name(day):
        return PalaceDay(False, True, True, f"{holiday} 개방")
    previous = day - timedelta(days=1)
    while holiday_name(previous):
        if WEEKDAYS[previous.weekday()] == weekly:
            return PalaceDay(True, False, True, f"{previous:%m월 %d일} 정기휴일을 공휴일 뒤로 연기")
        previous -= timedelta(days=1)
    return PalaceDay(regular, False, True, f"매주 {weekly}요일 정기휴일" if regular else "쉬는 요일이 아닙니다")


def palace_visit(place_name, now=None, asked=""):
    """고궁이면 오늘 들어갈 수 있는지와 입장 마감을 돌려주고, 아니면 None을 돌려줍니다. 공휴일 표의 적용 기간 밖에서는 정기휴일을 안내합니다.

    asked는 사용자가 말한 이름입니다. "덕수궁"이나 "창덕궁"이라고 물으면 그 궁만 보고 판단합니다.
    "광화문·덕수궁"처럼 목록에서 고르면 어디에 가려는지 알 수 없어, 덕수궁이 닫은 것만 알리고 막지 않습니다.
    """
    palaces = PLACE_PALACES.get(place_name)
    if palaces is None:
        return None
    now = now or datetime.now(ZoneInfo("Asia/Seoul")).replace(tzinfo=None)
    open_area = OPEN_AREA.get(place_name)
    named = tuple(name for name in palaces if name in asked)
    if named and "광화문" not in asked:
        palaces, open_area = named, None

    days = {name: palace_day(name, now.date()) for name in palaces}
    closed = [name for name, day in days.items() if day.closed]
    last_entry = next(entry for months, entry in PALACE_LAST_ENTRY[palaces[0]] if now.month in months)
    # "상태"는 오늘 더 들어갈 수 없을 때만 있고, "지금 입장 불가"는 개장 전도 알려 줍니다.
    visit = {"입장 마감": last_entry, "상태": None, "지금 입장 불가": None, "일부 안내": "", "짧은 안내": f"입장 마감 {last_entry:%H:%M}"}
    if len(closed) == len(palaces):
        reason = days[closed[0]].reason
        visit.update({"상태": "쉬는 날", "지금 입장 불가": "쉬는 날", "짧은 안내": reason})
        visit["안내"] = f"오늘은 {'·'.join(palaces)} 쉬는 날입니다({reason})."
    elif now.time() > last_entry:
        visit.update({"상태": "입장 마감", "지금 입장 불가": "입장 마감", "짧은 안내": f"{last_entry:%H:%M}에 마감했어요"})
        visit["안내"] = f"오늘 {'·'.join(palaces)} 입장은 {last_entry:%H:%M}에 마감되어 지금은 들어갈 수 없습니다."
    else:
        visit["안내"] = f"{'·'.join(palaces)} 관람은 {PALACE_OPEN:%H:%M}에 시작하고 입장은 {last_entry:%H:%M}에 마감합니다."
        if now.time() < PALACE_OPEN:
            visit["지금 입장 불가"] = "개장 전"
            visit["안내"] = f"아직 문을 열지 않아 지금은 들어갈 수 없습니다. {visit['안내']}"
        else:
            visit["안내"] = f"지금 들어갈 수 있습니다. {visit['안내']}"
            visit["곧 마감"] = datetime.combine(now, last_entry) - now <= timedelta(hours=1)
        if closed:
            visit["일부 안내"] = f"오늘 {closed[0]}은(는) 쉽니다({days[closed[0]].reason})."
            visit["안내"] += f" {visit['일부 안내']}"

    if open_area:
        if not visit["지금 입장 불가"]:
            return None
        notice = f"{palaces[0]}은 지금 들어갈 수 없습니다({visit['지금 입장 불가']}). {open_area}은 그대로 다닐 수 있습니다."
        if closed and not days[closed[0]].known:
            notice += " 공휴일이면 엽니다."
        return {"입장 마감": None, "상태": None, "지금 입장 불가": None, "일부 안내": notice, "안내": notice,
                "짧은 안내": f"{palaces[0]} {visit['지금 입장 불가']}"}
    return visit


MUSEUM = "국립중앙박물관"
FAMILY_PARK = "용산가족공원"
MUSEUM_SITE = f"{MUSEUM}·{FAMILY_PARK}"
MUSEUM_OPEN = time(9, 30)


def seoul_now():
    return datetime.now(ZoneInfo("Asia/Seoul")).replace(tzinfo=None)


def museum_visit(now, *, tomorrow=False):
    """wiki/장소/국립중앙박물관.md 기준. 묶인 장소의 관람 추천은 실내 전시 기준입니다."""
    # 내일은 하루의 개관 여부를 봅니다. 지금 시각이 마감 뒤여도 내일 입장이 끝난 것은 아닙니다.
    if tomorrow:
        now += timedelta(days=1)
    day = f"내일({now.month}월 {now.day}일 {WEEKDAYS[now.weekday()]}요일)" if tomorrow else "오늘"
    late = now.weekday() in (2, 5)
    end = time(21) if late else time(17, 30)
    cutoff = time(20, 30) if late else time(17)
    hours = f"관람 시간은 {MUSEUM_OPEN:%H:%M}~{end:%H:%M}이고 입장 마감은 {cutoff:%H:%M}입니다."
    holiday = holiday_name(now)
    state = None
    before = not tomorrow and now.time() < MUSEUM_OPEN
    if (now.month, now.day) == (1, 1) or holiday in ("설날", "추석"):
        state = "박물관 휴관"
        notice = f"{day}은 {holiday or '1월 1일'}이라 {MUSEUM} 전체가 휴관합니다."
    elif now.month % 3 == 0 and now.day <= 7 and now.weekday() == 0:
        state = "상설전시관 휴실"
        notice = (f"{day}은 {now.month}월 첫째 월요일이라 {MUSEUM} 상설전시관과 특별전시실 1·2가 쉽니다. "
                  "야외전시장은 엽니다.")
    elif tomorrow:
        notice = f"{day} {MUSEUM}은 정상 개관합니다. {hours}"
    elif now.time() >= cutoff:
        state = "박물관 입장 마감"
        notice = f"오늘 {MUSEUM} 입장은 {cutoff:%H:%M}에 마감됐어요. "
        notice += f"관람도 {end:%H:%M}에 끝났어요." if now.time() >= end else f"관람 종료는 {end:%H:%M}입니다."
    else:
        notice = ("아직 개관 전입니다. " if before else "지금 입장할 수 있습니다. ") + f"오늘 {MUSEUM} {hours}"
    if state or before:
        notice += f" 이 안내는 {FAMILY_PARK}에는 적용되지 않습니다."
    return {
        "개장": MUSEUM_OPEN, "추천 시작": now, "입장 마감": cutoff, "상태": state,
        "지금 입장 불가": state or ("박물관 개관 전" if before else None),
        "짧은 안내": state or f"박물관 입장 마감 {cutoff:%H:%M}", "일부 안내": "", "안내": notice,
    }


def visit_for(place_name, asked="", now=None):
    if place_name in (MUSEUM_SITE, MUSEUM):
        if FAMILY_PARK in asked and MUSEUM not in asked:
            return None
        return museum_visit(now or seoul_now())
    return palace_visit(place_name, now=now, asked=asked)


# 새벽은 늘 한산해서, 시간을 막지 않으면 "새벽 1시"를 추천합니다. 밤에만 하는 행사는 events.py의 night_hours가 따로 다룹니다.
OUTING_START, OUTING_END = time(9, 0), time(22, 0)


def is_outing_time(now=None):
    """지금이 나들이를 권할 만한 시간(오전 9시부터 밤 10시 전까지)인지 알려 줍니다."""
    now = now or datetime.now(ZoneInfo("Asia/Seoul")).replace(tzinfo=None)
    return OUTING_START <= now.time() < OUTING_END


BUKCHON = "북촌한옥마을"
ZONE_START, ZONE_END = time(10), time(17)
ZONE_NOTICE = f"레드존(북촌로11길 일대)에만 관광 시간 제한이 있어요. 방문 시간은 {ZONE_START:%H:%M}~{ZONE_END:%H:%M}입니다."


def in_red_zone_hours(at):
    return ZONE_START <= at.time() < ZONE_END


def summarize_forecasts(citydata, now=None, visit=None, *, red_zone=False):
    """예측 목록을 차트 데이터로 만들고, 오늘 9시부터 22시 전까지에서 비·눈이 없고 가장 한산한 시간을 고릅니다.

    관람 안내가 있으면 해당 시설에 들어갈 수 있는 시각 중에서만 고릅니다.
    """
    population = first_record(citydata.get("LIVE_PPLTN_STTS"))
    raw_forecasts = population.get("FCST_PPLTN")
    if not isinstance(raw_forecasts, list) or not raw_forecasts:
        return [], None

    last_entry = visit and visit["입장 마감"]
    current_hour = _current_hour(now)
    weather_hours = weather_by_hour(citydata)
    forecasts = []
    candidates = []
    congestion_order = {"여유": 0, "보통": 1, "약간 붐빔": 2, "붐빔": 3}

    for item in raw_forecasts:
        if not isinstance(item, dict):
            continue
        try:
            forecast_time = datetime.fromisoformat(str(item["FCST_TIME"]).replace("Z", "+00:00"))
            if forecast_time.tzinfo is not None:
                forecast_time = forecast_time.astimezone(ZoneInfo("Asia/Seoul")).replace(tzinfo=None)
            population_min = int(item["FCST_PPLTN_MIN"])
            population_max = int(item["FCST_PPLTN_MAX"])
            congestion = str(item["FCST_CONGEST_LVL"]).strip()
        except (KeyError, TypeError, ValueError):
            continue

        forecasts.append({
            "시각": forecast_time,
            "예측 인구 최소": population_min,
            "예측 인구 최대": population_max,
            "예측 혼잡도": congestion,
            "추천": False,
        })
        is_today = forecast_time.date() == current_hour.date()
        if is_today and forecast_time >= current_hour and is_outing_time(forecast_time):
            # 마감 시각에 맞춰 가면 놓칠 수 있어 마감보다 이른 시각만 남깁니다.
            can_enter = last_entry is None or (
                visit["상태"] is None and visit.get("개장", PALACE_OPEN) <= forecast_time.time() < last_entry
                and forecast_time >= visit.get("추천 시작", current_hour)
            )
            if red_zone:
                can_enter = can_enter and in_red_zone_hours(forecast_time)
            if congestion in congestion_order and can_enter:
                precipitation = weather_hours.get(forecast_time, {}).get("강수")
                candidates.append(
                    (_wet_rank(precipitation), congestion_order[congestion], forecast_time, congestion, precipitation)
                )

    if not candidates:
        return forecasts, None
    *_, forecast_time, congestion, precipitation = min(candidates, key=lambda candidate: candidate[:3])
    for forecast in forecasts:
        if forecast["시각"] == forecast_time:
            forecast["추천"] = True
    recommendation = {"추천 방문 시간": forecast_time.strftime("%H:%M"), "추천 시간 예측 혼잡도": congestion}
    # 고른 까닭을 모델이 잘못 짐작하지 않도록 문장까지 코드에서 정합니다.
    if precipitation is None:
        reason = "남은 시간 중 가장 한산한 시간입니다."
    elif precipitation == "없음":
        reason = "비나 눈 예보가 없는 시간 중 가장 한산한 시간입니다."
    else:
        kinds = {candidate[-1] for candidate in candidates}
        kind = kinds.pop() if len(kinds) == 1 else "비나 눈"
        reason = f"이 시간에도 {kind} 예보가 있습니다. 남은 시간 내내 {kind} 예보라 피할 수 없어, 가장 한산한 시간을 골랐습니다."
    if last_entry:
        reason += f" 입장이 {last_entry:%H:%M}에 마감되어 그때까지의 시간에서 골랐습니다."
    elif not red_zone and current_hour.time() < OUTING_START:
        reason += " 새벽과 이른 아침은 빼고 오전 9시 이후에서 골랐습니다."
    recommendation["추천 이유"] = reason
    if precipitation:
        recommendation["추천 시간 비·눈 예보"] = precipitation
    return forecasts, recommendation


def _to_int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _parking_fee(lot):
    """주차 요금을 "기본 30분 2,000원, 이후 10분마다 300원" 모양으로 바꿉니다."""
    if lot.get("PAY_YN") == "N":
        return "무료"
    base, base_time = _to_int(lot.get("RATES")), _to_int(lot.get("TIME_RATES"))
    if not base:
        return "요금 정보 없음"
    fee = f"기본 {base_time}분 {base:,}원" if base_time else f"기본 {base:,}원"
    extra, extra_time = _to_int(lot.get("ADD_RATES")), _to_int(lot.get("ADD_TIME_RATES"))
    if extra and extra_time:
        fee += f", 이후 {extra_time}분마다 {extra:,}원"
    return fee


def merge_parking_lots(lots):
    """같은 주차장을 이름으로 합치고, 요금 정보가 있는 곳, 큰 곳 순서로 놓습니다."""
    merged = {}
    for lot in lots:
        name = str(lot.get("PRK_NM") or "").strip()
        if not name or "버스" in name:  # 관광버스 전용 구역은 나들이객이 쓸 수 없습니다.
            continue
        # 같은 주차장이 두 번 오면 요금 단위 시간이 있는 쪽을 씁니다.
        if name not in merged or (not _to_int(merged[name].get("TIME_RATES")) and _to_int(lot.get("TIME_RATES"))):
            merged[name] = lot
    return sorted(merged.values(), key=lambda lot: (not _to_int(lot.get("RATES")), -(_to_int(lot.get("CPCTY")) or 0)))


def parking_total(lot, minutes):
    """(총 요금, 계산 과정)을 돌려줍니다. 데이터로 계산할 수 없으면 총 요금은 None입니다."""
    if lot.get("PAY_YN") == "N":
        return 0, "무료 주차장"
    base, base_time = _to_int(lot.get("RATES")), _to_int(lot.get("TIME_RATES"))
    extra, extra_time = _to_int(lot.get("ADD_RATES")), _to_int(lot.get("ADD_TIME_RATES"))
    if not base or not base_time:
        return None, "요금 정보가 부족해 계산할 수 없음"
    if minutes <= base_time:
        return base, f"기본 {base_time}분 {base:,}원"
    if not extra or not extra_time:
        return None, f"기본 {base_time}분 뒤의 요금 정보가 없어 계산할 수 없음"
    count = -(-(minutes - base_time) // extra_time)  # 5분 단위 요금이면 1분만 넘어도 5분 요금을 냅니다
    return base + extra * count, f"기본 {base_time}분 {base:,}원 + {extra_time}분마다 {extra:,}원 × {count}번"


def minutes_text(minutes):
    hours, rest = divmod(minutes, 60)
    return " ".join(part for part in (f"{hours}시간" if hours else "", f"{rest}분" if rest else "") if part)


def make_parking_fee_tool(lots, place_name=""):
    """장소 한 곳의 주차장(lots)으로 요금을 계산하는 도구를 만듭니다. 요금은 모델이 넘기지 않고 서울시 데이터에서 읽습니다."""
    place_key = _normalize_place(place_name)

    @tool
    def calculate_parking_fee(minutes: int, parking_lot: str = "") -> dict:
        """주차할 시간을 알 때 주차장의 총 주차 요금을 계산하는 도구입니다. 사용자가 "2시간 주차하면 얼마야?"처럼 주차할 시간을 넣어 질문했을 때만 사용합니다. 시간을 말하지 않았으면 쓰지 않습니다.

        minutes는 주차할 시간을 분으로 바꾼 값입니다. 예: 2시간이면 120.
        parking_lot은 사용자가 말한 주차장 이름입니다. 주차장을 콕 집어 말하지 않았으면 비우고, 그러면 안내한 주차장을 모두 계산합니다.
        """
        if not 0 < minutes <= MAX_PARKING_MINUTES:
            return {"오류": "주차 시간은 1분부터 24시간까지 계산할 수 있습니다."}
        name = _normalize_place(parking_lot)
        if name.removesuffix("주차장") in place_key:
            name = ""  # 모델이 장소 이름을 주차장 이름으로 넘기기도 합니다. 그러면 근처 주차장을 모두 보여 줍니다
        chosen = [lot for lot in lots if name in _normalize_place(lot["PRK_NM"])] if name else lots
        if not chosen:
            return {"오류": f"'{parking_lot}' 주차장이 없습니다.", "주차장 목록": [lot["PRK_NM"].strip() for lot in lots[:ACCESS_LIST_LIMIT]]}
        results = []
        for lot in chosen[:ACCESS_LIST_LIMIT]:
            total, steps = parking_total(lot, minutes)
            results.append({"이름": lot["PRK_NM"].strip(), "값": "계산할 수 없음" if total is None else f"{total:,}원", "풀이": steps})
        return {"조건": f"{minutes_text(minutes)} 주차", "결과": results, "참고": PARKING_FEE_NOTE}

    return calculate_parking_fee


TOOL_TITLES = {"calculate_parking_fee": "주차 요금 계산", "palace_time_left": "남은 관람 시간", "calculate_palace_fee": "고궁 요금 계산", "measure_distance": "장소 사이 거리"}  # 화면에 도구 이름과 함께 보여 줍니다


def add_tool_record(records, name, result):
    """화면에 보여 줄 도구 기록을 더합니다. 주차장마다 따로 불러도 조건이 같으면 하나로 합칩니다."""
    same = next((item for item in records if (item["도구"], item["조건"]) == (name, result["조건"])), None)
    if same:
        same["결과"] += [row for row in result["결과"] if row not in same["결과"]]
    else:
        records.append({"도구": name, "제목": TOOL_TITLES.get(name, name), **result, "결과": list(result["결과"])})


def answer_with_tools(model, messages, tools):
    """모델이 필요할 때 도구를 부르게 하고 (답변, 도구 기록)을 돌려줍니다.

    모델은 부를 도구와 인자만 정합니다. 실행은 이 함수가 하고, 결과를 ToolMessage로 돌려주면 모델이 그 값으로 답을 씁니다.
    """
    by_name = {item.name: item for item in tools}
    caller = model.bind_tools(tools) if tools else model
    messages = list(messages)
    records = []
    for _ in range(MAX_TOOL_ROUNDS):
        response = caller.invoke(messages)
        if not response.tool_calls:
            return response.content, records
        messages.append(response)
        for call in response.tool_calls:
            try:
                result = by_name[call["name"]].invoke(call["args"])
            except (KeyError, ValueError) as error:  # 없는 도구나 모양이 다른 인자. 모델이 고쳐 부르도록 알려 줍니다
                result = {"오류": f"도구를 실행하지 못했습니다({type(error).__name__})."}
            if "결과" in result:
                add_tool_record(records, call["name"], result)
            messages.append(ToolMessage(content=json.dumps(result, ensure_ascii=False), tool_call_id=call["id"]))
    return model.invoke(messages).content, records  # 계속 부르기만 하면 도구 없이 답하게 합니다


def _summarize_parking(lots):
    ordered = merge_parking_lots(lots)
    # CUR_PRK_CNT는 공식 설명이 "주차 가능 면수"와 "주차 차량 수"로 엇갈려 빈자리 안내에 쓰지 않습니다.
    return {
        "주차장 수": len(ordered),
        "목록": [
            {
                "이름": str(lot["PRK_NM"]).strip(),
                "주소": str(lot.get("ROAD_ADDR") or lot.get("ADDRESS") or "").strip(),
                "요금": _parking_fee(lot),
                "전체 면수": _to_int(lot.get("CPCTY")),
            }
            for lot in ordered[:ACCESS_LIST_LIMIT]
        ],
    }


def _summarize_subway(stations, place_name):
    result = []
    for station in stations:
        name = str(station.get("SUB_STN_NM") or "").strip()
        if not name:
            continue
        line = str(station.get("SUB_STN_LINE") or "").strip()
        arrivals = {}
        for train in station.get("SUB_DETAIL") or []:
            message = str(train.get("SUB_ARMG1") or "").replace("[", "").replace("]", "").strip()
            if message:
                arrivals.setdefault(train.get("SUB_DIR"), f"{train.get('SUB_ROUTE_NM', '')}: {message}")
        elevators = [item for item in station.get("SUB_FACIINFO") or [] if item.get("ELVTR_SE") == "EV"]
        info = {
            "역": name if name.endswith("역") else f"{name}역",
            "호선": f"{line}호선" if line.isdigit() else line,
            "도착 예정": list(arrivals.values()),
        }
        if elevators:
            usable = sum(item.get("USE_YN") == "사용가능" for item in elevators)
            info["엘리베이터"] = f"{len(elevators)}대 중 {usable}대 사용 가능"
        result.append(info)
    # 장소 이름과 같은 말로 시작하는 역을 먼저 보여 줍니다. 예: 홍대 관광특구 → 홍대입구역
    return sorted(result, key=lambda info: info["역"][:2] not in place_name)


def _summarize_bikes(spots):
    result = [
        {"이름": re.sub(r"^\d+\.\s*", "", str(spot.get("SBIKE_SPOT_NM") or "")).strip(), "자전거": count}
        for spot in spots
        if (count := _to_int(spot.get("SBIKE_PARKING_CNT"))) is not None
    ]
    result.sort(key=lambda spot: -spot["자전거"])
    return {
        "대여소 수": len(result),
        "자전거 합계": sum(spot["자전거"] for spot in result),
        "목록": result[:ACCESS_LIST_LIMIT],
    }


def has_access_info(access, topic):
    """도로와 지하철은 값이 있는지, 주차와 따릉이는 목록이 있는지로 판단합니다."""
    value = access.get(topic)
    return bool(value.get("목록")) if topic in ("주차", "따릉이") and value else bool(value)


def summarize_access(place_name, citydata):
    """장소까지 가는 방법(도로, 지하철, 주차, 따릉이)을 화면과 Solar가 함께 쓰는 모양으로 요약합니다."""
    def records(key):
        section = citydata.get(key)
        return [item for item in section if isinstance(item, dict)] if isinstance(section, list) else []

    traffic = citydata.get("ROAD_TRAFFIC_STTS")
    road = traffic.get("AVG_ROAD_DATA") if isinstance(traffic, dict) else None
    road = road if isinstance(road, dict) else {}
    road_summary = {}
    if road.get("ROAD_TRAFFIC_IDX"):
        road_summary = {
            "상태": road["ROAD_TRAFFIC_IDX"],
            "평균 속도": f"시속 {road.get('ROAD_TRAFFIC_SPD')}km",
            "안내": road.get("ROAD_MSG", ""),
        }
    return {
        "장소명": place_name,
        "도로": road_summary,
        "지하철": _summarize_subway(records("SUB_STTS"), place_name),
        "주차": _summarize_parking(records("PRK_STTS")),
        "따릉이": _summarize_bikes(records("SBIKE_STTS")),
    }


def distance_km(start, end):
    """두 장소 좌표 사이의 직선거리(km)입니다."""
    lat1, lng1, lat2, lng2 = (math.radians(value) for value in (start["lat"], start["lng"], end["lat"], end["lng"]))
    half = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(half))


def distance_spot(place):
    """거리를 잴 지점입니다. "덕수궁"처럼 묶인 장소의 한 곳을 말했으면 그곳의 이름과 좌표를 씁니다."""
    asked = "남산타워" if "타워" in place["asked"] and place["name"] == "남산공원" else place["asked"]
    named = [name for name in SPOTS if name in asked]
    if len(named) != 1 or "길" in asked:  # "덕수궁길"은 덕수궁이 아닙니다
        return {key: place[key] for key in ("name", "lat", "lng")}
    lat, lng = SPOTS[named[0]]
    return {"name": named[0], "lat": lat, "lng": lng}


def make_distance_tool(spots):
    """질문에 나온 장소 사이의 거리를 재는 도구를 만듭니다. 모델은 출발지와 도착지만 고릅니다."""

    def find(name):
        matches = find_places(name, spots) or [spot for spot in spots if spot["name"] in name]
        return matches[0] if matches else None

    @tool
    def measure_distance(start: str, destinations: list[str]) -> dict:
        """한 장소에서 다른 장소들까지의 직선거리를 잽니다. "경복궁에서 북촌 멀어?", "DDP에서 어디가 더 가까워?" 같은 질문에 씁니다.

        start는 출발하는 장소 이름 하나입니다. 출발지가 분명하지 않으면 먼저 말한 장소를 씁니다.
        destinations는 거리를 알고 싶은 장소 이름 목록입니다. 여러 곳이면 한 번에 모두 넣습니다. start는 넣지 않습니다.
        """
        origin, ends = find(start), []
        for name in destinations:
            if (spot := find(name)) not in ends:
                ends.append(spot)
        if origin is None or not ends or None in ends or origin in ends:
            return {"오류": f"start와 destinations에는 이 이름을 겹치지 않게 씁니다: {', '.join(spot['name'] for spot in spots)}"}
        rows = []
        for spot in sorted(ends, key=lambda spot: distance_km(origin, spot)):
            km = distance_km(origin, spot)
            level = next(text for limit, text in WALK_LEVELS if km <= limit)
            rows.append({"이름": spot["name"], "값": f"약 {max(km, 0.1):.1f}km", "풀이": level})
        return {"조건": f"{origin['name']}에서 직선거리", "결과": rows, "참고": DISTANCE_NOTE}

    return measure_distance


def feature_distance(places, question):
    """장소 사이의 거리를 도구로 재서 (답변, 도구 기록)을 돌려줍니다."""
    model = ChatUpstage(
        model=MODEL,
        temperature=0,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    spots = [distance_spot(place) for place in places]
    names = ", ".join(spot["name"] for spot in spots)
    # 혼잡도까지 함께 물으면 거리를 묻는 문장만 넘깁니다. 나머지는 비교 답이 맡습니다.
    question = " ".join(part for part in re.split(r"(?<=[?!.])\s+", question) if DISTANCE_PATTERN.search(part)) or question
    measure = make_distance_tool(spots)
    answer, records = answer_with_tools(model, [
        SystemMessage(content=DISTANCE_SYSTEM_PROMPT),
        HumanMessage(content=f"장소: {names}\n\n질문: {question}"),
    ], [measure])
    if not records:  # 도구를 부르지 않고 쓴 답에는 근거가 없어, 먼저 말한 장소를 기준으로 코드가 잽니다
        result = measure.invoke({"start": spots[0]["name"], "destinations": [spot["name"] for spot in spots[1:]]})
        add_tool_record(records, measure.name, result)
        answer = ""
    # 직선거리로는 걸리는 시간을 알 수 없어, 지어낸 "15분"이 든 문장은 뺍니다.
    answer = " ".join(part for part in re.split(r"(?<=[.!?])\s+", answer.strip()) if not MINUTES_PATTERN.search(part))
    if not any(row["값"].removeprefix("약 ") in answer for record in records for row in record["결과"]):
        first = records[0]
        facts = ", ".join(f"{row['이름']}까지 {row['값']}({row['풀이']})" for row in first["결과"])
        answer = f"{first['조건']}로 {facts}예요. 실제로 걷는 길은 더 길어요."
    return answer, records


def feature_access(place_code, place_name, topics=(), question=""):
    """가는 방법을 조회해 (답변, 요약 데이터, 도구 기록)을 돌려줍니다. topics가 비면 모든 항목을 봅니다."""
    citydata = get_citydata(place_code)
    access = summarize_access(place_name, citydata)
    selected = [topic for topic in ACCESS_TOPICS if topic in topics] or list(ACCESS_TOPICS)
    access = {"장소명": place_name, **{topic: access[topic] for topic in selected}}
    known = {
        topic: access[topic] if has_access_info(access, topic) else "정보 없음" for topic in selected
    }
    model = ChatUpstage(
        model=MODEL,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    tools = []
    if "주차" in selected and has_access_info(access, "주차"):
        tools.append(make_parking_fee_tool(merge_parking_lots(citydata["PRK_STTS"]), place_name))
    answer, records = answer_with_tools(model, [
        SystemMessage(content=ACCESS_SYSTEM_PROMPT),
        HumanMessage(content=f"장소: {place_name}\n가는 방법 요약 데이터:\n{known}\n사용자 질문: {question or '어떻게 가면 좋아?'}"),
    ], tools)
    return answer, access, records


def place_status(place_name, citydata, asked="", with_hours=False, now=None):
    """장소 하나의 (요약, 혼잡 예측, 관람 안내)를 계산합니다. Solar를 부르지 않아 API 서버(api/)도 함께 씁니다."""
    summary = summarize_citydata(place_name, citydata)
    now = now or seoul_now()
    visit = visit_for(place_name, asked, now)
    red_zone = place_name == BUKCHON
    forecasts, recommendation = summarize_forecasts(citydata, now=now, visit=visit, red_zone=red_zone)
    if red_zone:
        summary["구역 안내"] = ZONE_NOTICE
    if recommendation:
        summary.update(recommendation)
    if visit:
        if place_name in (MUSEUM_SITE, MUSEUM) and not recommendation and not visit["상태"]:
            visit["안내"] += " 오늘 입장 마감 전에 추천할 수 있는 혼잡도 예측 시각이 남아 있지 않아요."
        if visit["지금 입장 불가"]:
            summary["지금 입장 불가"] = visit["지금 입장 불가"]
        is_closing = visit.get("곧 마감") and not recommendation
        summary["관람 상태"] = visit["상태"] or ("곧 입장 마감" if is_closing else "관람 가능")
        summary["관람 안내"] = visit["안내"]
        summary["관람 짧은 안내"] = visit["짧은 안내"]
    summary.update(summarize_weather_forecast(citydata, with_hours=with_hours, now=now))
    return summary, forecasts, visit


def feature_1(place_code, place_name, question="", citydata=None, guide_answer="", asked=""):
    """장소 하나가 지금 가기 좋은지 판단합니다. 챗봇은 먼저 조회한 citydata, 이용 안내 답, 사용자가 말한 이름(asked)을 함께 넘깁니다."""
    citydata = citydata or get_citydata(place_code)
    # 시간별 예보는 길어서, 챗봇처럼 질문이 있을 때만 넘깁니다.
    summary, forecasts, visit = place_status(place_name, citydata, asked=asked, with_hours=bool(question))
    museum = place_name in (MUSEUM_SITE, MUSEUM) and visit is not None
    if museum and not (WEATHER_PATTERN.search(question) or CROWD_PATTERN.search(question)):
        answer = visit["안내"]
        if visit["상태"] and (TIME_PATTERN.search(question) or "추천" in question):
            answer += " 오늘은 실내 관람을 추천할 시간이 남아 있지 않아요."
        if not visit["상태"] and (level := summary.get("혼잡도 단계")):
            answer += f" 현재 혼잡도는 ‘{level}’입니다."
        if best := summary.get("추천 방문 시간"):
            answer += f" 추천 방문 시간은 {best}입니다. {summary['추천 이유']}"
        return answer, summary, forecasts, summarize_access(place_name, citydata)
    if place_name == BUKCHON and (TIME_PATTERN.search(question) or "추천" in question) and not (
        WEATHER_PATTERN.search(question) or CROWD_PATTERN.search(question)
    ):
        # 방문 시각만 물었을 때는 밤의 강수 예보를 대안으로 제시하지 않습니다.
        return red_zone_advice(summary), summary, forecasts, summarize_access(place_name, citydata)
    if answer := closed_answer(summary, question):
        return answer, summary, forecasts, summarize_access(place_name, citydata)
    shown = focus_summary(summary, question)
    if place_name == MUSEUM_SITE and not visit:
        shown = {**shown, "장소명": FAMILY_PARK}
    if museum:
        shown = {k: v for k, v in shown.items() if not k.startswith(("관람", "추천", "지금 입장"))}
    note = GUIDE_ANSWER_NOTE.format(answer=guide_answer) if guide_answer else ""
    if museum:
        note += "\n혼잡도나 날씨만 답하고 방문 가능 여부와 추천 시간은 쓰지 마세요."
    if OPENING_HOURS_PATTERN.search(guide_answer):
        note += CLOSED_NOTE
        # 관람 시간을 반영하지 못하는 장소(광화문·덕수궁 등)는 추천 방문 시간을 설명에 쓰지 않습니다.
        if visit is None or visit["입장 마감"] is None:
            shown = {key: value for key, value in shown.items() if not key.startswith("추천")}
    if place_name == BUKCHON:
        # 방문 안내와 시간은 후보를 고른 코드에서만 씁니다. 시간별 날씨 예보는 유지합니다.
        shown = {key: value for key, value in shown.items() if not key.startswith("추천")}
        note += "\n질문에서 요청한 실시간 정보만 설명하세요. 묻지 않은 정보의 누락은 언급하지 마세요. 방문과 추천 시각은 별도로 안내합니다."
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(
            content="아래 실시간 요약 데이터로 지금 나들이하기 좋은지 판단해 주세요.\n"
            + str(shown)
            + (f"\n사용자 질문: {question}" if question else "")
            + note
        ),
    ]
    model = ChatUpstage(
        model=MODEL,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    answer = model.invoke(messages).content
    if museum and (VISIT_PATTERN.search(question) or TIME_PATTERN.search(question)):
        answer += " " + visit["안내"]
    if place_name == BUKCHON:
        answer = bukchon_answer(answer, summary, question)
    return answer, summary, forecasts, summarize_access(place_name, citydata)


def bukchon_answer(answer, summary, question=""):
    """밤의 날씨와 혼잡도는 답할 수 있지만, 방문 시각은 실제 예측 후보로만 안내합니다."""
    crowd_only = CROWD_PATTERN.search(question) and not (WEATHER_PATTERN.search(question) or VISIT_PATTERN.search(question))
    facts = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", answer):
        if crowd_only and WEATHER_PATTERN.search(sentence):
            continue
        if re.search(r"추천|방문|관광|관람|레드존|나들이|가[기셔면]|가도\s*(?:돼|되|괜찮|좋)|가는|오세요|다녀|구경|적합|적당|좋겠|적절", sentence):
            continue
        if re.search(r"\d+\s*(?:시|:)|저녁|밤|오후", sentence) and not re.search(r"예보|기온|강수|비가|눈이|날씨|혼잡도", sentence):
            continue
        if sentence.strip():
            facts.append(sentence)
    if not facts and (level := summary.get("혼잡도 단계")):
        facts.append(f"현재 북촌한옥마을의 혼잡도는 ‘{level}’입니다.")
    return " ".join([*facts, red_zone_advice(summary)])


def red_zone_advice(summary):
    notice = summary["구역 안내"]
    if best := summary.get("추천 방문 시간"):
        return f"{notice} 레드존 추천 방문 시간은 {best}입니다. {summary['추천 이유']}"
    return f"오늘 남은 시간에는 추천할 시각이 없어요. {notice}"


def classify_condition(condition):
    """조건이 교통과 관련 있는지 Solar가 고릅니다. 순위는 이 결과로 rank_places가 계산합니다."""
    model = ChatUpstage(
        model=MODEL,
        temperature=0,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    result = model.with_structured_output(ConditionBasis).invoke(f"나들이 조건: {condition}")
    return result.basis if result else "기본"


def _rank_factor_values(place_name, citydata, basis):
    access = summarize_access(place_name, citydata)
    values = {
        "도로 상황": access["도로"].get("상태"),
        # 순위에는 역이 있는지만 쓰므로 역 이름은 넘기지 않습니다. 이름은 가는 방법에서 보여 줍니다.
        "지하철역": "있음" if access["지하철"] else None,
    }
    return {factor: values[factor] for factor in RANK_FACTORS[basis]}


def _entry_values(place_name, asked=""):
    """고궁이나 박물관이면 비교에 쓸 관람 안내를 돌려줍니다. 지금 들어갈 수 없거나 일부만 닫았을 때는 그 까닭을 함께 넣습니다."""
    visit = visit_for(place_name, asked)
    if visit is None:
        return {}
    values = {"관람 안내": visit["안내"], "지금 입장 불가": visit["지금 입장 불가"], "일부 안내": visit["일부 안내"]}
    return {key: value for key, value in values.items() if value}


def entry_note(summary):
    blocked = summary.get("지금 입장 불가")
    if not blocked:
        return ""
    return blocked if summary["장소명"] == MUSEUM_SITE else f"지금 입장 불가({blocked})"


def blocked_conclusion(summaries):
    """모든 곳이 지금 들어갈 수 없으면 총평을 만들고, 아니면 None을 돌려줍니다. Solar는 그래도 1위를 추천합니다."""
    if not all(summary.get("지금 입장 불가") for summary in summaries):
        return None
    if any(item["장소명"] == MUSEUM_SITE for item in summaries):
        return " ".join(item["관람 안내"] for item in summaries)
    reasons = ", ".join(f"{summary['장소명']}({summary['지금 입장 불가']})" for summary in summaries)
    return f"지금은 들어갈 수 있는 곳이 없어요: {reasons}. 지금 갈 수 있는 다른 장소와 비교해 보세요."


def apply_bukchon_notice(result, summaries, rank_info):
    """계산한 순위는 유지하고, 레드존 제한 시간에는 방문 권유와 순위 설명을 구분합니다."""
    if not in_red_zone_hours(_current_hour()):
        # 총평에 장소명을 생략하고 "1위로 가세요"라고 할 때도 있어 문장 전체를 만듭니다.
        others = [item["장소명"] for item in (rank_info or summaries)
                  if item["장소명"] != BUKCHON and not item.get("지금 입장 불가")]
        result.conclusion = "지금은 북촌한옥마을 레드존을 관광할 수 없어요."
        if others:
            result.conclusion += f" 다른 후보 중에서는 {others[0]} 방문을 고려해 보세요."
        elif any(item.get("지금 입장 불가") for item in summaries):
            result.conclusion += " " + " ".join(item["관람 안내"] for item in summaries if item.get("지금 입장 불가"))
        for place in result.places:
            if place.name == BUKCHON:
                place.comment = "표시된 순위는 실시간 조건을 비교한 결과예요. 지금은 레드존 관광 시간이 아니에요."
    result.conclusion = f"{result.conclusion} 북촌한옥마을은 {ZONE_NOTICE}"


def feature_2(candidates, condition):
    basis = classify_condition(condition)
    summaries = []
    for place in candidates:
        try:
            citydata = get_citydata(place["code"])
            summaries.append({
                **summarize_citydata(place["name"], citydata),
                **_rank_factor_values(place["name"], citydata, basis),
                **_entry_values(place["name"], place.get("asked", "")),
            })
        except (SeoulAPIError, requests.RequestException, KeyError, ValueError):
            continue

    if not summaries:
        return None, None, summaries

    rank_info = rank_places(summaries, basis)
    # 순위 기준은 화면에만 씁니다. 함께 넘기면 "입장 가능한 것으로 계산됐어요"처럼 그대로 따라 말합니다.
    # 들어갈 수 없는 곳은 까닭만 넘겨, 총평이 그곳의 혼잡도나 날씨를 말하지 않게 합니다.
    blocked_keys = ("장소명", "순위", "지금 입장 불가", "관람 안내")
    shown_summaries, shown_ranks = (
        [
            {key: value for key, value in item.items() if key != "순위 기준" and (not item.get("지금 입장 불가") or key in blocked_keys)}
            for item in items
        ]
        for items in (summaries, rank_info or [])
    )
    messages = [
        SystemMessage(content=COMPARISON_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"나들이 조건: {condition}\n"
                f"장소별 실시간 요약 데이터(값이 비어 있으면 제공 정보 없음):\n{shown_summaries}\n"
                f"계산된 순위 정보(이 순서를 유지):\n{shown_ranks or '성공한 장소가 1곳이므로 순위 없음'}"
            )
        ),
    ]
    model = ChatUpstage(
        model=MODEL,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    result = model.with_structured_output(CompareResult).invoke(messages)
    if result and not result.out_of_scope:
        result.conclusion = blocked_conclusion(summaries) or result.conclusion
        notices = {summary["장소명"]: summary["관람 안내"] for summary in summaries if summary.get("지금 입장 불가")}
        for place in result.places:
            place.comment = notices.get(place.name, place.comment)
        if MUSEUM_SITE in notices and rank_info and not rank_info[0].get("지금 입장 불가"):
            result.conclusion = f"지금은 {rank_info[0]['장소명']} 방문을 먼저 고려해 보세요. {notices[MUSEUM_SITE]}"
        if any(place["name"] == BUKCHON for place in candidates):
            apply_bukchon_notice(result, summaries, rank_info)
        # 공원만 비교할 때도 카드와 순위의 조회 키는 서울시의 묶인 장소명을 유지합니다.
        if any(item["장소명"] == MUSEUM_SITE and "관람 안내" not in item for item in summaries):
            result.conclusion = result.conclusion.replace(MUSEUM_SITE, FAMILY_PARK)
            for place in result.places:
                place.comment = place.comment.replace(MUSEUM_SITE, FAMILY_PARK)
    return result, rank_info, summaries


PLACE_ALIASES = {"남산타워": "남산공원", "남산서울타워": "남산공원", "서울타워": "남산공원", "n서울타워": "남산공원"}  # 목록에 없지만 그 안에 있는 곳


def _normalize_place(name):
    return re.sub(r"[^0-9a-z가-힣]", "", name.lower())


def find_places(query, places):
    """사용자가 말한 이름과 맞는 장소 목록을 돌려줍니다. 여러 곳이면 화면에서 고르게 합니다."""
    target = _normalize_place(query)
    if not target:
        return []
    target = PLACE_ALIASES.get(target, target)

    exact = [place for place in places if _normalize_place(place["name"]) == target]
    if exact:
        return exact
    # "창덕궁·종묘", "DDP(동대문디자인플라자)"처럼 이름이 여럿인 장소는 각각의 이름으로도 찾습니다.
    by_part = [
        place for place in places
        if target in {_normalize_place(part) for part in re.split(r"[·()]", place["name"])}
    ]
    if by_part:
        return by_part

    # "성수동"처럼 끝 글자 때문에 못 찾으면 "성수"로 한 번 더 찾습니다.
    for keyword in (target, re.sub(r"[동역]$", "", target)):
        if len(keyword) >= 2:
            partial = [place for place in places if keyword in _normalize_place(place["name"])]
            if partial:
                return partial
    # "경복궁 근처"처럼 장소 이름 앞뒤에 다른 말이 붙은 경우입니다.
    contained = [place for place in places if _normalize_place(place["name"]) in target]
    return sorted(contained, key=lambda place: -len(place["name"]))[:1]


def is_live_question(question, places=()):
    """"비 오는데 경복궁 가도 될까?"처럼 실시간 조회만으로 답하는 질문인지 봅니다. 장소, 날씨, 혼잡도 말을 빼고 남는 말이 없으면 그렇습니다."""
    if not (VISIT_PATTERN.search(question) or CROWD_PATTERN.search(question) or WEATHER_PATTERN.search(question)):
        return False
    rest = question
    for place in places:
        rest = rest.replace(place, " ")
    for pattern in (VISIT_PATTERN, CROWD_PATTERN, WEATHER_PATTERN, LIVE_FILLER_PATTERN):
        rest = pattern.sub(" ", rest)
    return not re.search(r"[가-힣]{2}", rest)


def focus_summary(summary, question):
    """질문이 묻는 값만 남깁니다. 모두 넘기면 Solar가 "사람 많아?"에도 날씨와 추천 시간까지 설명합니다."""
    asks_visit = not question or VISIT_PATTERN.search(question)
    asks_time = TIME_PATTERN.search(question)
    asks_crowd, asks_weather = CROWD_PATTERN.search(question), WEATHER_PATTERN.search(question)
    shown = summary
    if not asks_visit and not asks_time and bool(asks_crowd) != bool(asks_weather):
        if asks_crowd:
            shown = {key: value for key, value in summary.items() if key in CROWD_KEYS[:2] + VISIT_KEYS}
        else:
            shown = {key: value for key, value in summary.items() if key not in CROWD_KEYS and not key.startswith("추천")}
            words = [word for pattern, names in WEATHER_TOPICS if pattern.search(question) for word in names]
            if words and "날씨" not in question:
                shown = {key: value for key, value in shown.items() if key in VISIT_KEYS or any(word in key for word in words)}
    # 지금도 한산하고 비가 오지 않으면 추천 시간은 카드로만 보여 줍니다.
    if summary.get("혼잡도 단계") == "여유" and summary.get("강수 형태") == "없음" and not asks_time:
        shown = {key: value for key, value in shown.items() if not key.startswith("추천")}
    # 시간별 예보는 날씨나 시간을 물었을 때만, 오늘 더 들어갈 수 없는 고궁의 예보는 날씨를 물었을 때만 넘깁니다.
    is_over = summary.get("관람 상태") in ("쉬는 날", "입장 마감")
    if not asks_weather and (is_over or not asks_time):
        shown = {key: value for key, value in shown.items() if key != "시간별 날씨 예보" and not (is_over and key == "오늘 비·눈 예보")}
    return shown


def closed_answer(summary, question):
    """오늘 더 들어갈 수 없는 고궁이면 그 까닭만 답합니다. 갈 수 없는 곳이 한산하고 날씨가 좋다는 말은 헷갈리기만 합니다.

    "경복궁 사람 많아?"처럼 가도 되는지가 아니라 혼잡도나 날씨만 물으면 None을 돌려주고 Solar가 답합니다.
    """
    if summary.get("관람 상태") not in ("쉬는 날", "입장 마감"):
        return None
    if not VISIT_PATTERN.search(question) and (CROWD_PATTERN.search(question) or WEATHER_PATTERN.search(question)):
        return None
    return summary["관람 안내"]


def asked_guide_query(query, history):
    """검색 문장에서 사용자가 묻지 않은 주제를 뺍니다. 물은 주제가 하나도 남지 않으면 빈 글을 돌려줍니다."""
    question = history[-1]["text"]
    said = question
    if not VISIT_PATTERN.search(question):
        # "그럼 덕수궁은?"처럼 이어 물으면 바로 앞 질문의 주제를 가리킵니다.
        said = " ".join([message["text"] for message in history if message["role"] == "user"][-2:])
    found = [(added, asked) for added, asked in GUIDE_TOPICS if added.search(query)]
    unasked = [added for added, asked in found if not asked.search(said)]
    if unasked and len(unasked) == len(found):
        return ""
    for added in unasked:
        query = added.sub(" ", query)
    return " ".join(query.split())


def route_question(history, known_summaries=()):
    """대화를 보고 할 일을 고릅니다. 장소 상황은 답하지 않고 어떤 기능을 쓸지만 정합니다.

    history는 {"role": "user" 또는 "assistant", "text": 글} 목록입니다.
    action은 check, access, compare, guide, events, missing_info, out_of_scope, reply 중 하나입니다.
    이용 안내와 실시간 상황을 함께 물으면 action은 guide이고, live에 실시간 쪽에서 할 일이 들어갑니다.
    행사를 물으면 events에 찾을 조건이 들어갑니다. 행사만 물었으면 action도 events입니다.
    """
    question = history[-1]["text"]
    said = [message["text"] for message in history if message["role"] == "user"][-2:]
    asks_event = bool(EVENT_PATTERN.search(question))
    can_find_events = any(EVENT_PATTERN.search(text) for text in said)
    system = CHAT_SYSTEM_PROMPT + (CHAT_EVENT_NOTE if can_find_events else "")
    if known_summaries:
        system += f"\n\n[이미 조회한 데이터]\n{list(known_summaries)}"
    # 바로 앞에서 "어디에서 어디까지인지" 되물었으면 장소 이름만 답해도 거리 질문입니다.
    asked_start = len(history) > 1 and history[-2]["text"] == CHAT_ASK_START_MESSAGE
    asks_distance = asked_start or (DISTANCE_PATTERN.search(question) and not LIVE_ACCESS_PATTERN.search(question))
    if asks_distance:
        system += CHAT_DISTANCE_NOTE
    messages = [SystemMessage(content=system)]
    for message in history[-CHAT_HISTORY_LIMIT:]:
        message_class = HumanMessage if message["role"] == "user" else AIMessage
        messages.append(message_class(content=message["text"]))

    model = ChatUpstage(
        model=MODEL,
        temperature=0,
        max_tokens=MAX_TOKENS,
        api_key=os.getenv("UPSTAGE_API_KEY", "").strip(),
    )
    # 도구를 꼭 고르게 합니다. 그러지 않으면 앞 대화의 답을 흉내 내어, 문서를 찾지 않고 규칙을 지어냅니다.
    tools = [CheckPlace, CheckAccess, ComparePlaces, SearchGuide, GiveAdvice, AskPlace, MissingInfo, OutOfScope]
    # 주차와 따릉이는 실시간 데이터에 있는데 "주차비"를 이용 요금으로 보고 문서를 찾기도 해서 도구에서 뺍니다.
    if LIVE_ACCESS_PATTERN.search(question) and not GUIDE_WORD_PATTERN.search(question):
        tools.remove(SearchGuide)
    if asks_distance:
        tools.append(CheckDistance)
    if can_find_events:
        tools.append(FindEvents)
        if asks_event and SearchGuide in tools and not GUIDE_WORD_PATTERN.search(question):
            tools.remove(SearchGuide)
    response = model.bind_tools(tools, tool_choice="required").invoke(messages)

    live = _live_route(response.tool_calls, question)
    if asks_distance:
        live = _distance_route(response.tool_calls, live, question)
    event_calls = [FindEvents(**call["args"]) for call in response.tool_calls if call["name"] == "FindEvents"]
    is_outside = live["action"] == "out_of_scope" and not event_calls  # "부산 축제"처럼 서울 밖을 물은 경우입니다
    if (asks_event or event_calls) and not is_outside:
        event_task = _event_task(event_calls, live, [question] if asks_event else said)
        # 행사만 물었는데 함께 고른 혼잡도 조회나 "내일은 모른다"는 안내는 붙이지 않습니다.
        asks_live = any(
            pattern.search(question)
            for pattern in (VISIT_PATTERN, CROWD_PATTERN, WEATHER_PATTERN, LIVE_ACCESS_PATTERN, ACCESS_WORD_PATTERN)
        )
        asks_guide = any(call["name"] == "SearchGuide" for call in response.tool_calls) and GUIDE_WORD_PATTERN.search(question)
        if not asks_guide and not (asks_live and live["action"] in ("check", "access", "compare", "missing_info")):
            return {"action": "events", "events": event_task}
        return {**_guide_or_live(response.tool_calls, live, question, history, known_summaries), "events": event_task}
    return _guide_or_live(response.tool_calls, live, question, history, known_summaries)


def _event_task(calls, live, said):
    """행사를 찾을 조건입니다. Solar가 끼워 넣은 말이 섞이지 않게, 무료와 검색어는 사용자가 한 말에 있을 때만 씁니다."""
    call = calls[0] if calls else FindEvents(place=" ".join(live.get("places", [])[:1]))
    keyword = call.keyword.strip()
    if not keyword and (named := NAMED_EVENT_PATTERN.search(said[-1])):
        keyword = named.group()
    is_said = keyword and _normalize_place(keyword) in _normalize_place(" ".join(said))
    is_kind = EVENT_PATTERN.fullmatch(keyword) and not NAMED_EVENT_PATTERN.fullmatch(keyword)
    if is_said and (is_kind or _normalize_place(keyword) in _normalize_place(call.place)):
        is_said = False
    place = call.place.strip()
    if is_said and not place and find_places(keyword, load_places()):  # "DDP 전시"의 DDP를 검색어로 고르기도 합니다
        place, is_said = keyword, False
    return {
        "place": place,
        "kind": call.kind,
        "free": call.free and any(FREE_PATTERN.search(text) for text in said),
        "keyword": keyword if is_said else "",
        "said": said,
    }


def time_left_query(history, guide_query, live):
    """고궁의 남은 시간을 묻는 질문이면 궁 이름을 채운 검색 문장을, 아니면 빈 글을 돌려줍니다."""
    question = history[-1]["text"]
    if not TIME_LEFT_PATTERN.search(question) or (FUTURE_DAY_PATTERN.search(question) and not TODAY_PATTERN.search(question)):
        return ""
    # 혼잡도와 함께 물으면 남은 시간을 묻는 문장만 남깁니다. 모두 넘기면 "혼잡도는 알 수 없다"고 덧붙입니다.
    asked = " ".join(part for part in re.split(r"(?<=[?!.])\s+", question) if TIME_LEFT_PATTERN.search(part)) or question
    if names := [palace for palace in PALACE_LAST_ENTRY if palace in question]:
        return asked if all(name in asked for name in names) else f"{' '.join(names)} {asked}"
    # 궁 이름 없이 "마감까지 얼마나 남았어?"라고 하면, 모델이 채운 장소나 가장 최근에 말한 궁을 가리킵니다.
    before = [message["text"] for message in reversed(history[:-1]) if message["role"] == "user"][:2]
    for said in (" ".join([guide_query, *live.get("places", [])]), *before):
        if names := [palace for palace in PALACE_LAST_ENTRY if palace in said]:
            return f"{' '.join(names)} {asked}"
    return ""


def _guide_or_live(tool_calls, live, question, history, known_summaries):
    """이용 안내를 찾을지, 실시간 데이터를 조회할지 정합니다."""
    guide_queries = [SearchGuide(**call["args"]).query.strip() for call in tool_calls if call["name"] == "SearchGuide"]
    guide_query = " ".join(dict.fromkeys(query for query in guide_queries if query))
    has_place = live["action"] in ("check", "access", "compare", "distance")
    if query := time_left_query(history, guide_query, live):
        # 남은 시간만 물었으면 "지금 가기 좋아요" 같은 실시간 답은 붙이지 않습니다.
        asks_live = any(pattern.search(question) for pattern in (VISIT_PATTERN, CROWD_PATTERN, WEATHER_PATTERN, LIVE_ACCESS_PATTERN, DISTANCE_PATTERN))
        return {"action": "guide", "query": query, "live": live if has_place and asks_live else None}
    if guide_query:
        # 실시간 쪽에서 답할 수 있을 때만 문서 검색을 통째로 뺍니다. 그렇지 않으면 답할 것이 없어집니다.
        if has_place and is_live_question(question, live["places"]):
            guide_query = ""
        else:
            guide_query = asked_guide_query(guide_query, history) or ("" if has_place else guide_query)
    if not guide_query and (has_place or live["action"] == "missing_info") and GUIDE_WORD_PATTERN.search(question):
        missing_places = [place for place in live.get("places", []) if place not in question]
        guide_query = " ".join([*missing_places, question])
    if guide_query:
        # "내일 창덕궁 열어? 비 와?"는 알 수 없는 쪽도 안내하고, "내일 창덕궁 열어?"에는 붙이지 않습니다.
        is_asked = has_place or (live["action"] == "missing_info" and LIVE_WORD_PATTERN.search(question))
        return {"action": "guide", "query": guide_query, "live": live if is_asked else None}

    if live["action"] != "reply":
        return live
    # 조회한 데이터가 있을 때만 모델이 쓴 조언을 보여 줍니다. 근거 없이 쓴 글은 화면에 내보내지 않습니다.
    advice = [GiveAdvice(**call["args"]).answer.strip() for call in tool_calls if call["name"] == "GiveAdvice"]
    if known_summaries and any(advice):
        return {"action": "reply", "text": advice[0]}
    return live


def _distance_route(tool_calls, live, question):
    """거리를 물었으면 잴 장소를 모읍니다. 모델이 CheckDistance 대신 비교를 골라도 거리로 답합니다."""
    calls = [CheckDistance(**call["args"]) for call in tool_calls if call["name"] == "CheckDistance"]
    names = [name.strip() for call in calls for name in call.places if name.strip()]
    if live["action"] in ("compare", "access"):
        names += [name for name in live["places"] if name not in names]
    names = list(dict.fromkeys(names))
    if len(names) < 2:
        # "여의도한강공원까지 얼마나 걸려?"처럼 가는 방법도 골랐으면 그쪽에서 답합니다.
        return {"action": "reply", "text": CHAT_ASK_START_MESSAGE} if calls and live["action"] != "access" else live
    asks_live = CROWD_PATTERN.search(question) or WEATHER_PATTERN.search(question)
    # condition이 있으면 거리와 함께 혼잡도와 날씨도 비교합니다.
    return {"action": "distance", "places": names, "condition": live.get("condition") or DEFAULT_CONDITION if asks_live else ""}


def _live_route(tool_calls, question):
    """고른 도구에서 실시간 데이터로 할 일을 정합니다. 할 일이 없으면 장소를 되묻는 reply를 돌려줍니다."""
    # 주차나 교통을 물으면 다른 도구보다 먼저 처리합니다.
    access_calls = [CheckAccess(**call["args"]) for call in tool_calls if call["name"] == "CheckAccess"]
    if access_calls:
        places = list(dict.fromkeys(call.place.strip() for call in access_calls if call.place.strip()))
        if not places:
            return {"action": "reply", "text": CHAT_ASK_PLACE_MESSAGE}
        return {
            "action": "access",
            "places": places,
            "topics": list(dict.fromkeys(topic for call in access_calls for topic in call.topics)),
        }

    names = []
    condition = ""
    for call in tool_calls:
        if call["name"] == "CheckPlace":
            names.append(CheckPlace(**call["args"]).place)
        elif call["name"] == "ComparePlaces":
            compare = ComparePlaces(**call["args"])
            names.extend(compare.places)
            condition = condition or compare.condition.strip()
    names = list(dict.fromkeys(name.strip() for name in names if name.strip()))

    # 내일 이후를 물었는데 모델이 조회를 고르면, 오늘 데이터로 답하지 않도록 막습니다.
    # "오늘 주말인데 가도 돼?"처럼 오늘을 묻는 말은 막지 않습니다.
    if names and FUTURE_DAY_PATTERN.search(question) and not TODAY_PATTERN.search(question):
        return {"action": "missing_info", "topic": "내일 이후의 날씨와 혼잡도"}
    if names:
        action = "check" if len(names) == 1 else "compare"
        return {"action": action, "places": names, "condition": condition or DEFAULT_CONDITION}
    for call in tool_calls:
        if call["name"] == "MissingInfo":
            topic = MissingInfo(**call["args"]).topic.strip()
            # 조회할 수 있는 항목을 모델이 없는 정보로 고르기도 해서, 그때는 장소를 되묻습니다.
            if any(name in topic for name in ACCESS_TOPICS):
                return {"action": "reply", "text": CHAT_ASK_PLACE_MESSAGE}
            return {"action": "missing_info", "topic": topic}
    if any(call["name"] == "OutOfScope" for call in tool_calls):
        return {"action": "out_of_scope"}
    return {"action": "reply", "text": CHAT_ASK_PLACE_MESSAGE}

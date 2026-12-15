# 공식 원장 연동 현황과 키 발급 매뉴얼 (2026-12-06)

원칙: 이름으로 찾지 않고 **위키데이터 ID 등 확정 ID**로만 연결한다. 키가 없으면 조용히 건너뛴다(RULE #79). 결과는 저장소 파일에 먼저 쌓는다.
클라우드 세션은 외부 서버에 접속할 수 없고 계정 가입·본인인증을 대신할 수 없어, 키 발급은 사람이 해야 한다.

## 1. 현황
| 원장 | 상태 | 키(GitHub Secrets 이름) | 코드 |
|---|---|---|---|
| 영화진흥위원회 KOBIS | 연동됨 | `KOBIS_API_KEY` (등록됨) | `collect_people_catalog.py` |
| 금감원 OpenDART | 연동됨 | `OPENDART_API_KEY` (등록됨) | `collect_people_catalog.py` |
| 열린국회정보(의원 약력) | 연동됨 | `ASSEMBLY_KEY` (등록됨) | `collect_assembly_roster.py` |
| OpenAlex(논문·연구자) | 연동됨 | `OPENALEX_API_KEY` (등록됨) | `enrich_openalex_identifiers.py` |
| TMDB(영화·방송 출연/연출) | **이번에 추가**, 키 대기 | `TMDB_API_KEY` | `collect_tmdb_credits.py` → `data/tmdb/` |
| 선관위 후보자정보(공공데이터포털) | **추가, 승인 완료** | `DATA_GO_KR_KEY` | `collect_nec_candidates.py` → `data/nec/` (응답 형식은 문서 기준·미실측, 첫 실행 로그 확인) |
| KMDb(한국영화데이터베이스) | **수집기 추가, 키 대기** | `KMDB_API_KEY` | `collect_kmdb_films.py` → `data/kmdb/` (이름 검색 + 알려진 작품 겹침으로 동명이인 방어, 응답 형식 미실측) |
| KCI(한국학술지인용색인) | **수집기 추가, 키 대기** | `KCI_API_KEY` | `collect_kci_papers.py` → `data/kci/` (저자 소속 일치 2편 이상만 확정, 응답 형식 미실측) |
| 알리오(공공기관 임원) | **수집기 추가, 요청 URL 대기** | `DATA_GO_KR_KEY` + 저장소 변수 `ALIO_URL` | `collect_alio_executives.py` → `data/alio/` (이름·기관 일치·유일할 때만 연결) |
| Olympedia·KBO·KFA·관보 | **하지 않음** | – | 공개 API 가 없어 HTML 긁기가 필요하고 약관·구조 변경 위험이 크다. 위키데이터(P118·P413·P1532, 이번에 수집)로 대체 |

## 2. 사람이 해야 하는 일 (키 발급)
공통: 발급받은 키는 **저장소 Settings → Secrets and variables → Actions → New repository secret** 에 아래 이름으로 넣는다(`pyw31337/people`). 값은 채팅·코드에 붙이지 않는다.

1. **TMDB** (무료, 비영리 개인 사용 가능)
   1. https://www.themoviedb.org 가입 → 이메일 인증
   2. 설정 → API → "API 키 신청" → 용도 "개인·비영리 인물 정보 서비스", 서비스 주소 `https://pyw31337.github.io/people/` 로 신청
   3. 승인 즉시 나오는 **API 키(v3)** 를 `TMDB_API_KEY` 로 등록. (또는 v4 읽기 액세스 토큰을 `TMDB_READ_TOKEN`)
   4. 화면에 "이 제품은 TMDB API 를 사용하지만 TMDB 의 보증을 받지 않습니다" 표기가 필요하다(출처 줄에 추가 예정).
2. **선관위 당선인 정보** — 공공데이터포털(data.go.kr)
   1. 로그인 → "중앙선거관리위원회_당선인정보" 검색 → **활용신청**(자동 승인, 보통 즉시~1시간)
   2. 같은 방법으로 "후보자정보", "공공기관 임원 정보(알리오)"도 신청
   3. 이미 등록된 `DATA_GO_KR_KEY` 는 일반 인증키라 신청 승인 뒤 그대로 쓰인다. 승인되면 알려 주면 응답 형식을 확인해 수집기를 붙인다.
3. **KMDb** — https://www.kmdb.or.kr → 회원가입 → Open API 신청 → 서비스키를 `KMDB_API_KEY` 로.
4. **KCI** — https://open.kci.go.kr → 회원가입 → OpenAPI 인증키 신청 → `KCI_API_KEY` 로.
5. **알리오 요청 주소** — 공공데이터포털 마이페이지 → 활용신청 현황 → 신청한 "공공기관 임원" 서비스 → 상세의 **요청 URL**(또는 Swagger 예시)을 복사해
   인증키 자리를 `{key}`, 쪽 번호 자리를 `{page}` 로 바꾼 한 줄을 **Settings → Secrets and variables → Actions → Variables(변수) → `ALIO_URL`** 로 넣는다.
   (서비스마다 주소가 달라 저장소에 고정할 수 없다. 변수이므로 비밀이 아니다. 키 자체는 기존 `DATA_GO_KR_KEY` 를 쓴다.)

## 3. 키를 넣은 뒤
- 다음 `daily_ingest` 실행에서 자동으로 수집이 시작된다(TMDB 는 하루 500명). 바로 돌리려면 Actions → daily_ingest → Run workflow.
- 결과 수치는 `/admin` 데이터 품질과 빌드 로그의 `tmdb_profiles` 로 확인한다.

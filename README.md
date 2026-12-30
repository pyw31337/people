# 렛츠피플

[렛츠피플](https://pyw31337.github.io/people/)은 `오늘`·`인물`·`관계`·`지분` 네 화면으로 인물을 읽는 포털입니다. 오늘의 보도 인물, 이름·학교·지역 디렉터리, 근거가 붙은 관계 아틀라스, DART 임원 공시를 같은 인물 ID로 이어 봅니다.

## 공개 서비스

- 공개 인물 수는 배포에서 생성한 검색 인덱스의 건수입니다. 수집 원장 건수와 공개 인물 건수는 [배포 메타데이터](https://pyw31337.github.io/people/data/site.json)의 `source_records`와 `profiles`에 각각 기록됩니다.
- 공개 작품은 출처가 연결된 영화·공연입니다. 작품 자료는 [공개 작품 목록](data/editorial_works.json)에서 관리합니다. 제작비와 손익분기점은 이 목록의 제공 항목에 포함되지 않습니다.
- 인물 ID는 위키데이터 식별자가 있으면 `wd-Q…`를 사용합니다. 기존 카드 ID의 전환은 `data/editorial_people.json`에서 관리합니다. 외부 서비스는 `person.html?id=…`로 링크할 수 있습니다.
- 배포 커밋과 수집 기록 기준일은 [사이트 하단](https://pyw31337.github.io/people/#sources)과 `data/site.json`에서 확인할 수 있습니다.
- 화면은 네 개입니다. `/`(오늘: 뉴스룸 + 요약), `people.html`(인물: 동문·지역 줄기 + 디렉터리), `relations.html`(관계: 인물을 바꿔 걷는 아틀라스), `capital.html`(지분: DART 임원 현황). 상단 섹션 바가 네 화면을 잇고, 인물 상세는 `person.html?id=…`입니다. 모두 밝은 라이트 테마이며 LDS 간격 토큰과 Pretendard를 공유합니다.
- `인물`의 검색·분야/출생지/학교 필터·리스트/사진 전환·정렬은 이전 홈의 기능을 그대로 옮긴 것입니다. `오늘`의 예전 `?focus=` 링크는 인물 관계 지도로 넘어갑니다.
- `지분`은 금융감독원 전자공시(DART) 임원 현황과 임원·주요주주 소유상황·대량보유 보고서를 함께 보여 줍니다. 지분율은 보고서의 보유비율, 평가액은 보유주식 수 × 마지막 체결가로 계산한 추정치이며 기준일을 함께 표시합니다. 임원 현황은 이름·회사·직책·결산기준일이 모두 일치할 때, 보유 보고는 이름과 회사가 함께 확인될 때만 프로필로 연결합니다. 디자인 지침은 [LDS 문서](docs/LETS_DESIGN_SYSTEM.md)와 [Impeccable](https://github.com/pbakaus/impeccable/blob/main/skill/reference/craft-floor.md)을 참고합니다.
- 판·검사·법무부 출신이 어느 로펌·기업으로 옮겼는지는 `지분`의 ‘전관·이동’ 절, `관계`의 ‘이력으로 걷기’ 밴드, `인물`의 ‘이력으로 찾기’ 밴드, 인물 상세의 ‘경력 이동’ 절에서 봅니다. 한국어 위키백과 경력 항목에서 소속을 밝힌 줄만 옮기고 근거 문장·문서 주소를 함께 두며, 집계는 [data/careers.json](data/careers.json)(빌드 산출)과 `data/careers/`(수집 원장)에 있습니다.
- 화면 정의·디자인 원칙·데이터 P0·Phase별 결과는 [4메뉴 융합 로드맵](docs/ROADMAP.md)에 있습니다. Phase 1(데이터 P0)과 Phase 2(4메뉴 UI)의 실측 결과를 같은 문서에 기록합니다.
- 스포트라이트는 [렛츠뉴스 뉴스보드](https://pyw31337.github.io/news/)의 수집분에서 확인된 기사 제목을 사용합니다. 분야별 정렬 기준은 헤드라인 수 + 매체 수 × 2입니다. 대표 카드에는 서로 다른 분야와 이슈를 우선 표시하며, 저장본에는 수집일과 지난 시간을 표시합니다.
- 이름과 별칭은 필요한 검색 파일만 내려받습니다. 이름 일치 결과가 없으면 학력·출생지·경력으로 검색하며, 이름 결과 화면에서도 범위를 넓힐 수 있습니다. 분야·학교·출생지·소속 조건은 URL로 공유할 수 있습니다.
- 편집 검증을 거친 프로필은 `person/<id>/` 주소와 공유 메타데이터를 제공합니다. 프로필의 항목별 근거에서 원문, 자료 종류, 확인일 또는 수집일, 정정 요청을 열 수 있습니다. 관심 인물의 확인된 활동과 보도는 이 브라우저에서 업데이트로 표시합니다.

## 로컬 실행

Python 3.11 이상과 Git이 필요합니다.

```sh
git clone https://github.com/pyw31337/people.git
cd people
python3 scripts/build_public_site.py
python3 scripts/validate_public_site.py _site
python3 -m http.server 8000 --bind 127.0.0.1 --directory _site
```

[로컬 미리보기](http://127.0.0.1:8000/)를 엽니다. 다시 빌드할 때는 비어 있는 별도 디렉터리를 지정할 수 있습니다.

```sh
python3 scripts/build_public_site.py --output _site-preview
```

브라우저 확인은 Node.js 22, Playwright, Chromium으로 실행합니다.

```sh
npm install --no-save --package-lock=false playwright@1.56.1
npx playwright install chromium
node scripts/smoke_people.cjs
```

## 데이터 정합성

공개 빌드는 다음 단계를 거쳐 원장의 결함을 걷어냅니다. 단계별 결과 건수는 `data/site.json`의 `counts`에 남습니다.

1. **이름 정규화** — `name`이 `wd:Q…` 같은 식별자로 저장된 레코드는 `data/qid_labels.json`(위키데이터 한국어 라벨, `scripts/resolve_qid_names.py`로 생성)으로 이름을 복원하고, 복원할 수 없거나 `pol:…` 같은 내부 식별자, `3C23171A` 같은 수집 코드값인 레코드는 공개하지 않습니다(위키데이터 라벨은 코드 모양이어도 실제 이름이므로 제외).
2. **인물 식별** — 서로 다른 위키데이터 QID는 각각 유지합니다. 레거시 ID는 명시적 QID, 하나의 동일한 위키백과 문서 또는 편집자가 확인한 연결을 근거로 전환합니다. `data/profile-redirects.json`에는 원장에 기록된 기존 매핑을 유지합니다. 수집 경로가 달라 같은 사람이 두 ID로 들어온 경우(예: `p-…`와 `elite-…`)는 이름이 같고 **기록된 설명(정당·지역·직책)이 같거나, 두 레코드 모두 같은 기관을 적고 생년이 같을 때만** 대표 1건으로 합칩니다(`identity_merged`). 이름과 출생연도만 같다는 이유로는 병합하지 않습니다 — 같은 이름·같은 생년의 다른 인물이 실제로 있기 때문입니다. 합쳐진 ID는 `data/profile-aliases/{해시}.json`으로 나눠 저장해 옛 링크 하나가 전체 매핑을 내려받지 않게 합니다.
3. **분야 재분류** — 직업·직책·설명 키워드로 공개 8분야를 다시 판정합니다(대통령·국회의원 등 공직 표현 우선, 동점이면 먼저 언급된 분야).
4. **필드 검증** — 출생지에 섞여 들어온 날짜·병원·학교 문자열과 형식이 깨진 날짜를 버립니다. 출생지 자리에 통째로 들어간 날짜는 버리지 않고 생년(4자리)으로 옮기며(`birth_year_from_places`), 소개문의 `1967-09-13: None` 같은 빈 사건 표기는 지웁니다. 같은 이유로 클러스터 이름이 날짜인 줄기는 공개하지 않습니다.
5. **검색 인덱스** — 사진 URL과 화면에 필요한 필드만 담아 13개 샤드로 나눕니다.

## 수집과 배포

일일 수집은 Wikidata를 조회하고 원장과 수집 결과를 갱신합니다. 수집 성공, `main` 갱신 또는 수동 실행 후 Pages가 공개용 파일을 생성합니다. 배포 검증은 검색·프로필 ID 연결, 기존 URL 전환, 작품 크레딧, 키보드 동작과 모바일 레이아웃을 확인합니다. Pages에는 허용 목록을 통과한 `_site`만 올라갑니다. 원본 SQLite, 내부 로그, 예시 데이터는 이 산출물에서 제외됩니다.

운영 원장 `people_master.db`는 비공개 R2 버킷 `lets-people-ledger`에 저장합니다. `data/ledger.json`은 검증된 원장의 SHA-256, 크기 및 행 수를 기록합니다. 수집기는 이 매니페스트로 불러온 원장을 검사하고 갱신본을 다시 다운로드해 해시를 대조한 뒤 커밋합니다. Pages는 커밋된 인물 샤드로 빌드합니다. 수집 성공 시각은 관측 JSON의 `stages.collect.last_success_at`, 배포 성공 시각은 해당 Pages 실행 요약에서 확인할 수 있습니다.

운영 수집은 비공개 R2를 사용합니다. `daily_ingest.yml`을 `ledger_check_only=true`로 실행하면 원장 복구와 새 검증 기록 저장을 검사합니다. GitHub Actions는 기본 브랜치의 지정된 수집 워크플로에 발급되는 단기 OIDC 토큰으로 렛츠피플 Worker의 원장 경로에 접속합니다. 로컬 볼트 복제에는 로그인된 Wrangler를 사용합니다.

외장 볼트를 연결한 Mac에서는 기존 수집기의 `--direct-vault` 실행이 최신 운영 원장과 증빙을 검증해 복제합니다. 수동 복제에는 `python3 scripts/people_ledger.py mirror --latest`를 사용합니다.

공개 프로필은 빌드가 `data/profiles/{000..fff}.json`(4096조각, FNV-1a 해시)으로 내보내고 인물 페이지는 방문한 사람의 조각 하나만 읽습니다(원장 입력 샤드는 `data/profiles/{00..3f}.json` 64조각 그대로). 별칭 연결은 `data/profile-aliases/{00..3f}.json`, 작품 상세는 `data/works/{id}.json`으로 제공합니다. 이미지 파일·권리 정보는 각 인물 프로필에서 원문과 함께 확인할 수 있습니다.

## 로그인 전용 정보

가족별 재산 내역, 체납, 사건 기록, 비공인 가족, 개인 메모 같은 비공개 등급 자료는 이 저장소에 두지 않습니다. 이 자료는 렛츠피플 전용 계정으로 로그인한 허용 사용자에게만 비공개 API를 통해 보입니다. 등급 정의는 `policy/tiers.json`, 설정과 운영 방법은 [비공개 API 운영서](docs/PRIVATE_API.md)에 있습니다. 뉴스보드는 공개 등급 피드 `data/feed/people.public.v1.json`을 함께 씁니다.

## 출처 및 이용 조건

위키데이터 구조화 데이터의 이용 조건은 [Wikidata 라이선스](https://www.wikidata.org/wiki/Wikidata:Licensing)를 따릅니다. 위키백과 문서와 위키미디어 공용 이미지의 이용 조건은 각 원문·파일 페이지에서 확인하세요. 이 저장소에는 코드 전체의 별도 라이선스가 명시되어 있지 않습니다. 정보의 정정이나 출처 보완이 필요하면 [이슈](https://github.com/pyw31337/people/issues/new)로 알려 주세요.

### 작품 카탈로그

- `/people/work.html`에서 작품을 검색하고, `/people/work/<id>/`에서 크레딧·원문을 확인할 수 있습니다.
- `/people/data/works/catalog.json`은 작품 목록, `/people/data/works/<id>.json`은 상세 레코드입니다. KOBIS 코드와 확인된 IMDb ID를 `identifiers`에 기록합니다.
- `/people/data/observability/catalog-quality.json`은 검증된 공개 빌드에서 측정한 일별 지표입니다. 작품·참여 인물·타임라인 깊이의 변화는 이 집계로 확인합니다.

## 관리 화면 (`/admin`)

`https://pyw31337.github.io/people/admin/` — 렛츠아트 관리 화면(`art/admin`)과 같은 구조의 **읽기 전용** 운영 대시보드입니다.
개요 · 수집 파이프라인 · 배포·빌드 · 데이터 품질 · 저장소 · 연동(허브·뉴스보드) 여섯 화면.

- 수치는 모두 빌드가 남긴 실측 파일(`data/admin/status.json`·`history.json`)과 GitHub·렛츠허브의 공개 파일입니다(RULE #75).
  `scripts/admin_status.py` 가 빌드 때 만들고, 추이(`history.json`)는 직전에 배포된 파일에 오늘 한 점을 더해 이어 갑니다.
- 비밀번호 잠금은 **브라우저 안의 화면 잠금**일 뿐 서버 인증이 아닙니다. 그래서 집계 수치만 두고 비공개 등급 자료·토큰은 넣지 않습니다.
  저장소에는 PBKDF2 해시만 있고(`admin/auth.js`), 화면의 '비밀번호 변경'은 그 기기의 브라우저에만 저장됩니다.
- 검색엔진에는 노출하지 않습니다(`noindex`, 사이트맵 제외). 파일 목록은 `scripts/validate_public_site.py` 가 검사합니다.

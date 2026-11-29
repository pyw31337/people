# 렛츠피플

[렛츠피플 인물 백과사전](https://pyw31337.github.io/people/)에서 인물의 이름·별칭·소속을 검색하고, 경력, 관련 작품, 학연·지연과 원문 자료를 탐색할 수 있습니다.

## 공개 서비스

- 공개 인물 수는 배포에서 생성한 검색 인덱스의 건수입니다. 수집 원장 건수와 공개 인물 건수는 [배포 메타데이터](https://pyw31337.github.io/people/data/site.json)의 `source_records`와 `profiles`에 각각 기록됩니다.
- 공개 작품은 출처가 연결된 영화·공연입니다. 작품 자료는 [공개 작품 목록](data/editorial_works.json)에서 관리합니다. 제작비와 손익분기점은 이 목록의 제공 항목에 포함되지 않습니다.
- 인물 ID는 위키데이터 식별자가 있으면 `wd-Q…`를 사용합니다. 기존 카드 ID의 전환은 `data/editorial_people.json`에서 관리합니다. 외부 서비스는 `person.html?id=…`로 링크할 수 있습니다.
- 배포 커밋과 수집 기록 기준일은 [사이트 하단](https://pyw31337.github.io/people/#sources)과 `data/site.json`에서 확인할 수 있습니다.
- 홈과 프로필은 LDS 간격 토큰과 Pretendard를 공유합니다. 디자인 지침은 [LDS 문서](docs/LETS_DESIGN_SYSTEM.md)와 [Impeccable](https://github.com/pbakaus/impeccable/blob/main/skill/reference/craft-floor.md)을 참고합니다.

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

## 수집과 배포

일일 수집은 Wikidata를 조회하고 원장과 수집 결과를 갱신합니다. 수집 성공, `main` 갱신 또는 수동 실행 후 Pages가 공개용 파일을 생성합니다. 배포 검증은 검색·프로필 ID 연결, 기존 URL 전환, 작품 크레딧, 키보드 동작과 모바일 레이아웃을 확인합니다. Pages에는 허용 목록을 통과한 `_site`만 올라갑니다. 원본 SQLite, 내부 로그, 예시 데이터는 이 산출물에서 제외됩니다.

공개 프로필은 `data/profiles/{00..3f}.json`, 별칭 연결은 `data/profile-aliases.json`, 작품 상세는 `data/works/{id}.json`으로 제공합니다. 이미지 파일·권리 정보는 각 인물 프로필에서 원문과 함께 확인할 수 있습니다.

## 로그인 전용 정보

가족별 재산 내역, 체납, 사건 기록, 비공인 가족, 개인 메모 같은 비공개 등급 자료는 이 저장소에 두지 않습니다. 이 자료는 렛츠피플 전용 계정으로 로그인한 허용 사용자에게만 비공개 API를 통해 보입니다. 등급 정의는 `policy/tiers.json`, 설정과 운영 방법은 [비공개 API 운영서](docs/PRIVATE_API.md)에 있습니다. 뉴스보드는 공개 등급 피드 `data/feed/people.public.v1.json`을 함께 씁니다.

## 출처 및 이용 조건

위키데이터 구조화 데이터의 이용 조건은 [Wikidata 라이선스](https://www.wikidata.org/wiki/Wikidata:Licensing)를 따릅니다. 위키백과 문서와 위키미디어 공용 이미지의 이용 조건은 각 원문·파일 페이지에서 확인하세요. 이 저장소에는 코드 전체의 별도 라이선스가 명시되어 있지 않습니다. 정보의 정정이나 출처 보완이 필요하면 [이슈](https://github.com/pyw31337/people/issues/new)로 알려 주세요.

# 렛츠피플 비공개 API 운영서

저장소와 사이트는 **공개**로 둡니다. 비공개 등급(가족별 재산 내역, 고지거부 사유, 체납, 사건·조직 서술, 비공인 가족, 개인 메모)은 git에 두지 않습니다. 이 자료는 **렛츠피플 비공개 API**(Cloudflare Worker + D1)에만 AES-256-GCM으로 암호화해 저장합니다. 볼 수 있는 사람은 **렛츠 통합 계정**(구글·네이버 간편 로그인으로 이메일이 확인된 계정 + 허용 목록)으로 로그인한 사람뿐입니다.

```
공개 저장소(코드·공개/제한 등급) ──빌드──▶ GitHub Pages (누구나)
                                         │  로그인한 허용 계정만
                                         ▼
수집기 ──OIDC/키──▶ 비공개 API (Worker) ─▶ D1 (암호화 저장)
                                         │
공개 등급 피드 data/feed/people.public.v1.json ──▶ 뉴스보드
```

등급 정의는 `policy/tiers.json` 한 곳에만 있습니다. 빌드(`scripts/build_public_site.py`)와 검증(`scripts/validate_public_site.py`)은 이 파일을 읽어서 비공개 등급 행을 공개 산출물에서 뺍니다.

## 처음 한 번 설정하기 (맥미니)

1. **D1 만들기**
   ```sh
   cd people/worker
   npx wrangler@4.20.0 login
   npx wrangler@4.20.0 d1 create lets-people-private      # 출력된 database_id를 적어 둠
   ```
2. **구글 OAuth 클라이언트 만들기** (Google Cloud Console → API 및 서비스 → 사용자 인증 정보)
   - 유형은 "웹 애플리케이션", 승인된 리디렉션 URI는 `https://lets-people-private.<계정 하위도메인>.workers.dev/auth/google/callback`
   - OAuth 동의 화면은 "외부 · 테스트" 상태로 두고, 테스트 사용자에 허용할 구글 계정만 넣습니다. 그러면 구글 단계에서도 한 번 더 걸러집니다.
3. **GitHub 저장소 설정** (Settings → Secrets and variables → Actions)
   - Secrets
     - `CLOUDFLARE_API_TOKEN`: "Edit Cloudflare Workers" 템플릿에 D1 편집 권한을 더한 토큰
     - `CLOUDFLARE_ACCOUNT_ID`
   - Variables
     - `PEOPLE_D1_ID`: 1번의 database_id
     - `PEOPLE_PRIVATE_API`: `https://lets-people-private.<하위도메인>.workers.dev`
4. **배포**: Actions → "Let's People private API" → Run workflow. 스키마를 적용하고 Worker를 배포합니다.
5. **Worker 비밀값 넣기** (배포가 끝난 뒤, `people/worker`에서)
   ```sh
   npx wrangler@4.20.0 secret put GOOGLE_CLIENT_ID
   npx wrangler@4.20.0 secret put GOOGLE_CLIENT_SECRET
   npx wrangler@4.20.0 secret put ALLOWED_EMAILS     # 예: me@gmail.com,wife@gmail.com
   openssl rand -base64 32 | npx wrangler@4.20.0 secret put DATA_KEY
   openssl rand -hex 32 | tee ~/.lets-people-ingest-key | npx wrangler@4.20.0 secret put INGEST_KEY
   ```
   `DATA_KEY`를 잃으면 저장된 비공개 자료를 복호화할 수 없습니다. 비밀번호 관리자와 외장하드 볼트에 함께 보관하세요.
6. **확인**: `https://lets-people-private.<하위도메인>.workers.dev/health`가 `{"ok":true,"login":true,"encryption":true}`를 돌려주면 됩니다.
7. **비공개 자료 올리기** (맥미니, 원본이 있는 곳)
   ```sh
   export PEOPLE_PRIVATE_API=https://lets-people-private.<하위도메인>.workers.dev
   export PEOPLE_INGEST_KEY=$(cat ~/.lets-people-ingest-key)
   python3 scripts/sync_private_store.py --dry-run   # 올릴 건수만 확인
   python3 scripts/sync_private_store.py             # 업로드 후 종류별 저장 건수 출력
   ```
   GitHub Actions의 일일 수집도 `PEOPLE_PRIVATE_API` 변수가 있으면 같은 동기화를 합니다. 이때는 비밀키 대신 GitHub OIDC 토큰을 쓰고, main 브랜치에서만 허용됩니다.
   뉴스보드(`pyw31337/news`)의 `elite-split.yml`도 같은 방식(main 브랜치 OIDC)으로 `elite_network.json`의 비공개 등급을 이 API에 올립니다. 뉴스보드 저장소 Variables에도 `PEOPLE_PRIVATE_API`를 넣으세요.
8. **사이트 다시 배포**: Pages 워크플로를 다시 돌리면 `data/site.json`에 API 주소가 들어가고, 화면 오른쪽 위에 로그인 버튼이 생깁니다.

## 공개 저장소에서 비공개 파일 빼기

> 2026-11-30 완료: 업로드(960키·3,643건) 확인 후 두 파일을 제거하고 `.gitignore`에 넣었습니다. 아래는 다시 해야 할 때의 절차입니다.

7번의 `--status` 출력으로 비공개 자료가 API에 다 들어간 것을 확인한 뒤에 진행합니다.

```sh
python3 scripts/sync_private_store.py --status
git rm data/elite_network.json data/public_defaulters_people_db.json
git commit -m "chore: 비공개 등급 원본을 공개 저장소에서 제거 (비공개 API로 이관 완료)"
```

이후 원본은 외장하드 볼트(`LETS_DATA_VAULT/services/people/data/`)에만 두고, 바뀔 때마다 맥미니에서 7번을 다시 실행합니다.

**과거 커밋 기록**에도 이 파일들이 남아 있습니다. 완전히 지우려면 히스토리를 다시 써야 합니다.
- 되돌릴 수 없는 작업입니다.
- 실행하면 맥미니를 포함한 모든 로컬 사본을 새로 클론해야 합니다.

```sh
git clone --mirror https://github.com/pyw31337/people.git && cd people.git
git filter-repo --invert-paths --path data/elite_network.json --path data/public_defaulters_people_db.json
git push --force --mirror
```

남는 사본도 있습니다.
- GitHub의 PR 참조나 캐시에 남은 사본은 GitHub 지원팀에 요청해야 지워집니다.
- 뉴스보드는 사이트에 공개본만 올리고, `elite-split.yml`이 data 브랜치 원본을 공개본으로 바꿉니다(`PEOPLE_PRIVATE_API` 설정 후). data 브랜치의 과거 커밋도 같은 방식의 히스토리 정리가 필요합니다.

## 국회의원 전과 기록 (선관위 후보자 정보공개)

정치·여론 화면(`politics.html`)의 의원 상세를 펼치면 '범죄·전과 · 가족 재산' 칸이 있습니다. 로그인하지 않으면 안내만 보이고,
로그인한 허용 계정은 인물 상세와 같은 `/private/person` 으로 `crime`·`asset` 기록을 받습니다(키 `id:<국회 의원코드 또는 프로필 ID>`, `name:<이름>`).
이름으로만 맞은 기록은 '동명이인 확인 필요'로 표시합니다.

- 원천: 중앙선관위 후보자 정보공개 자료의 전과기록. **공직선거법 제49조제12항·정보공개법 제9조제1항제1호에 따라 선관위는 선거일 뒤
  이 자료를 공개하지 않습니다**(선거통계시스템 후보자 명부 안내문). 그래서 자동 수집하지 않고, 선거 기간에 공개 자료에서 옮겨 둔 원장만 씁니다.
- 원장 파일: `data/nec_criminal_records.json` (git 제외 · `policy/tiers.json` private_files). 형식은 `scripts/sync_private_store.py` 주석 참고.
- 올리기: 원장을 볼트에서 `data/`에 두고 7번(`sync_private_store.py`)을 실행합니다.

## 신상공개 피의자·피고인 (사건 기록 화면)

사건 기록 화면(`crime.html`)은 판결이 확정된 중대 강력사건(`data/crime/cases.json`, 공개)과 로그인 전용 칸으로 나뉩니다.
로그인 전용 칸은 `/private/person?id=crime-disclosures-index` 로 연도 목록을 받고, 연도별로 `id=crime-disclosures-<연도>`,
확정 미확인 위키백과 등재 사건 `id=crime-unverified`, 위키데이터 성범죄 유죄 기록 `id=crime-sensitive` 를 받습니다(모두 `crime` 종류).

- 수집: `scripts/collect_crime.py` (워크플로 `crime.yml`, 매일 06:40 작년·올해 · 매월 1일 2010년부터 전체). 경찰청 공식 게시는
  공개일부터 30일만 올라오고 해외 접속이 막혀 있어, 보도 목록(구글 뉴스 RSS)에서 '이름(나이)' 형태로 공개된 사람을 찾고,
  후속 보도 제목에서 재판 단계(수사중·재판중·1심·2심·확정)와 형량을 읽습니다. 읽지 못하면 '확인 안 됨'입니다.
- 원장 파일: `data/crime_disclosures.json` (git 제외 · `policy/tiers.json` private_files). 보도 제목·본문은 저장하지 않고 이름·나이·
  날짜·혐의 분류·공개 기관·출처 주소만 남깁니다. 피해자 정보와 미성년자(공개 당시 19세 미만)는 싣지 않습니다.
- 성범죄자 알림e 자료는 받지 않습니다(청소년성보호법 제55조 재게시 금지). 관련 보도도 수집 단계에서 걸러 냅니다.
- 올리기: 워크플로가 main 브랜치 OIDC로 `sync_private_store.py` 를 돌립니다. 연도별 키라 일일 실행이 다른 해를 지우지 않습니다.

## 접근 관리

- **허용 계정 추가·삭제**: `ALLOWED_EMAILS`를 다시 넣습니다. 목록에서 빠진 계정은 기존 세션도 즉시 막힙니다.
  비밀값을 바꾸지 않고 허용 계정을 더하려면 `worker/wrangler.toml` 의 `[vars] ALLOWED_EMAIL_SHA256` 에 소문자 이메일의 SHA-256 해시를 쉼표로 이어 적습니다(공개 저장소에 이메일을 적지 않기 위함 · 간편 로그인으로 이메일이 확인된 계정에만 적용).
- **감사 기록**: 로그인, 거부된 로그인, 비공개 프로필 열람은 D1 `audit` 테이블에 남습니다.
  `npx wrangler@4.20.0 d1 execute lets-people-private --remote --command "SELECT * FROM audit ORDER BY at DESC LIMIT 50"`
- **세션**: 30일 동안 유효하고, 이 브라우저의 localStorage에만 저장됩니다. 로그아웃하면 서버에서도 지웁니다.

## 테스트

```sh
cd worker && npm test                         # Worker 단위 테스트 (node:sqlite로 D1 대체)
python3 scripts/build_public_site.py --output _site && python3 scripts/validate_public_site.py _site
node scripts/smoke_people.cjs                 # 공개 화면 스모크 테스트
```

# 인물 사진 보관 · 연도별 변화

- 수집: `scripts/collect_portrait_archive.py`(workflow `portrait-archive.yml`, 매일 04:20 KST, 30명). 화제 인물(`data/hero_wall.json`)·급상승 인물부터, 사람마다 30일에 한 번.
- 출처: 위키데이터 P373(공용 분류) → 위키미디어 공용 분류의 사진. **자유 이용 허락(CC·퍼블릭 도메인 등)이 확인된 사진만**, 촬영 연도(`DateTimeOriginal`, 없으면 파일명의 연도)가 확인된 것만, 연도당 1장(가장 큰 사진). 연도를 알 수 없으면 담지 않는다(추측 금지).
- 처리(RULE #74): 정방향 회전 → 긴 변 ≤2400px → WebP q85 → SHA-256 이름. 같은 파일은 한 번만 저장.
- 보관 순서(RULE #79): 로컬 저장소(`PORTRAIT_STORE`) → R2 `letspeople-portraits` (`portraits/v1/<sha256>.webp`, immutable 캐시) → 색인 `data/portrait_archive/<id>.json`(git).
  사진 파일은 git 에 올리지 않는다. 용량 추정: 장당 150~400KB, 사람당 연 1장씩 평균 8장 → 1만 명 기준 약 20GB(R2 무료 10GB 초과분은 월 약 $0.015/GB).
- 화면: 인물 페이지 「연도별 사진」(2장 이상일 때). 지금은 위키미디어 크기 조절 주소로 보여 주고, R2 공개 주소(`r2.dev` 또는 커스텀 도메인)를 켜면 `key` 로 바꿔 끼운다.
- 필요한 설정(사람 손): 저장소 Secrets `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`(버킷 `letspeople-portraits` 쓰기 권한). 없으면 워크플로가 안내만 하고 끝난다.
- 중립: 얼굴 변화를 평가·점수화하지 않고 사진·연도·출처·이용 허락만 나란히 둔다.

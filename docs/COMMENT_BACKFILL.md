# 과거 댓글 소급 수집(아이맥)

`scripts/backfill_person_comments.py` — 클라우드 IP는 네이버가 막으므로 **아이맥(집 IP)** 에서 돌립니다.

## 동작
- 작업 단위 = 사람 × 달. 로컬 큐(`data/_comment_backfill/queue.sqlite`, git 제외)에 쌓고 최근 달부터 `--since` 연도까지 거꾸로 처리합니다. 처리한 달은 다시 하지 않습니다(체크포인트).
- 한 달에 네이버 뉴스 검색(관련도순)에서 제목에 이름이 든 기사 최대 3건 → 기사별 공감순 댓글 20건 + 네이버가 공개한 성별·연령 통계.
- 결과는 `data/comments/<인물id>.json` 에 기존 수집기와 같은 형식으로 합칩니다. 180일이 지난 달은 달별 요약(`months`)으로 접혀 영구 보관되고, 몇 번을 돌려도 같은 결과입니다.
- 대상 사람: 이름이 한 사람뿐인 인물(동명이인 제외) 중 화제 인물(`hero_wall`)과 이미 댓글이 쌓인 인물.
- 요청 사이 2.5~4.5초 대기, 차단 문구나 연속 6회 실패면 조용히 멈추고 다음 실행에서 이어 갑니다. 기사 본문은 저장하지 않습니다.

## 실행
```
git pull
python3 scripts/backfill_person_comments.py --since 2018 --max-jobs 60 --people 20 --push
python3 scripts/backfill_person_comments.py --status      # 남은 작업·확보 건수
```
매일 한 번 돌리려면 launchd/cron 에 위 첫 줄을 등록합니다(하루 60작업 ≈ 10분). `--push` 는 `data/comments` 만 커밋·push 하며, push 가 실패해도 로컬 결과는 남습니다.

## 주의
- 네이버 검색 HTML 은 약관·robots 상 자동 수집이 제한될 수 있으니 낮은 빈도로만 쓰고 `--max-jobs` 로 한도를 둡니다. 검색 화면 구조가 바뀌면 `parse_search` 가 0건을 돌려주므로 `--status` 의 확보 건수가 늘지 않는지 보세요.
- 어조는 단어 기반 추정이며 인물에 대한 찬반이 아닙니다(기존 화면 고지와 동일). 실제 네이버 응답으로는 아직 시험하지 못했고, 모의 응답 테스트(`tests/test_backfill_person_comments.py`)만 통과했습니다.

## 매일 자동 실행(아이맥 launchd)
```
cd ~/Developer/people && git pull
zsh scripts/launchd/install_comment_backfill.sh            # 등록: 매일 04:17, 하루 120작업
launchctl kickstart -k gui/$(id -u)/com.letspeople.comment-backfill   # 지금 한 번 실행해 보기
tail -f ~/Library/Logs/letspeople-comment-backfill.log     # 로그
zsh scripts/launchd/install_comment_backfill.sh --remove   # 제거
```
실행 때마다 `git pull --rebase --autostash` 후 수집하고 `data/comments` 만 push 합니다. 맥이 잠자기 중이면 깨어난 뒤 실행됩니다.

#!/usr/bin/env bash
# 공개 저장소 pyw31337/people 의 git 이력에서 비공개·대용량 파일을 지운다(되돌릴 수 없음).
#   - data/people_master.db               옛 원장(21개 버전, 약 9.5억 바이트) — 지금은 릴리스 data-ledger·외장 볼트에 있음
#   - data/elite_network.json             비공개 등급(의원 가족 재산·범죄·조직) 원본 — 지금은 비공개 API 에만 있음
#   - data/public_defaulters_people_db.json  삭제한 가짜 체납자 데이터
# 현재 main 의 파일 내용은 그대로다(트리 해시를 비교해 다르면 push 하지 않는다).
#
# 미리보기(올리지 않음): DRY_RUN=1 bash ~/Developer/people/scripts/maintenance/purge_private_history.sh
# 실행(맥미니·아이맥): bash ~/Developer/people/scripts/maintenance/purge_private_history.sh
# 필요: git, python3(git-filter-repo 자동 설치), gh(로그인돼 있으면 자동 수집을 잠시 멈춘다)
set -euo pipefail
REPO=pyw31337/people
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
PATHS=(data/people_master.db data/elite_network.json data/public_defaulters_people_db.json)

command -v git-filter-repo >/dev/null || python3 -m pip install --user -q git-filter-repo
FILTER="$(command -v git-filter-repo || echo "$(python3 -m site --user-base)/bin/git-filter-repo")"

WF=""
if [ "${DRY_RUN:-0}" != 1 ] && command -v gh >/dev/null && gh auth status >/dev/null 2>&1; then
  WF="$(gh api repos/$REPO/actions/workflows --jq '.workflows[]|select(.path==".github/workflows/daily_ingest.yml")|.id')"
  [ -n "$WF" ] && gh api -X PUT repos/$REPO/actions/workflows/$WF/disable && echo "자동 수집(daily_ingest)을 잠시 멈췄습니다"
  trap '[ -n "$WF" ] && gh api -X PUT repos/'"$REPO"'/actions/workflows/$WF/enable && echo "자동 수집을 다시 켰습니다"; rm -rf "$WORK"' EXIT
fi

echo "1/4 전체 이력 받기"
git clone -q --mirror "https://github.com/$REPO" "$WORK/people.git"
cd "$WORK/people.git"
before_tree="$(git rev-parse 'main^{tree}')"
before_size="$(du -sh . | cut -f1)"

echo "2/4 파일 지우기: ${PATHS[*]}"
args=(); for p in "${PATHS[@]}"; do args+=(--path "$p"); done
"$FILTER" --force --invert-paths "${args[@]}" >"$WORK/filter.log" 2>&1 || { cat "$WORK/filter.log"; exit 1; }
git for-each-ref --format='%(refname)' refs/pull | xargs -r -n1 git update-ref -d   # PR 참조는 GitHub 가 관리(올릴 수 없음)
git reflog expire --expire=now --all && git gc -q --prune=now --aggressive

echo "3/4 확인"
left="$(git log --all --format= --name-only | grep -c -E 'people_master\.db|elite_network\.json|public_defaulters' || true)"
[ "$left" = 0 ] || { echo "지운 파일이 이력에 남아 있습니다($left) — 중단"; exit 1; }
[ "$(git rev-parse 'main^{tree}')" = "$before_tree" ] || { echo "main 내용이 바뀌었습니다 — 중단"; exit 1; }
remote_main="$(git ls-remote "https://github.com/$REPO" refs/heads/main | cut -f1)"
echo "   이력 크기 $before_size → $(du -sh . | cut -f1), main 내용 동일"

[ "${DRY_RUN:-0}" = 1 ] && { echo "DRY_RUN=1 — 올리지 않고 끝냅니다"; exit 0; }
echo "4/4 정리된 이력 올리기(강제)"
git remote add origin "https://github.com/$REPO" 2>/dev/null || true
# 받은 뒤 누가 main 에 새로 올렸다면 덮어쓰지 않는다
git push --force-with-lease="main:$remote_main" origin refs/heads/main:refs/heads/main
# 나머지 브랜치·태그도 옛 이력을 붙들고 있으면 파일이 남는다 → 정리된 것으로 강제로 바꾼다.
# (data-ledger 태그는 릴리스 이름표일 뿐이라 가리키는 커밋이 바뀌어도 원장 파일은 그대로다)
others=$(git for-each-ref --format='%(refname)' refs/heads refs/tags | grep -v '^refs/heads/main$' || true)
[ -z "$others" ] || git push --force origin $(for r in $others; do printf '%s:%s ' "$r" "$r"; done)
echo
echo "완료. 다른 컴퓨터의 people 복사본은 옛 이력이라 이렇게 맞춰 주세요(로컬 변경이 없을 때):"
echo "  cd ~/Developer/people && git fetch origin && git reset --hard origin/main"
echo "남는 것: 예전 PR(#1~#10) 화면이 옛 커밋을 참조합니다. 완전히 지우려면 GitHub 지원에 캐시 삭제를 요청해야 합니다."

#!/usr/bin/env python3
"""인물 페이지 규칙 — 기록 타임라인·발언 비교 주제·작품 합치기·경력 합치기(js/people-chronicle.js)."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

node = shutil.which("node")
if not node:
    print("  node 가 없어 건너뜀")
    sys.exit(0)
script = Path(tempfile.mkdtemp()) / "t.mjs"
script.write_text((Path(__file__).resolve().parents[1] / "js" / "people-chronicle.js").read_text(encoding="utf-8") + r"""
const check = (ok, text) => { console.log((ok ? '  ok  ' : '  FAIL ') + text); if (!ok) process.exit(1); };
const row = (d, title, press = '가', cat = '보도') => ({ d, title, press, cat });
const day = [row('2026-12-02', '홍길동, 뉴욕비평가협회 여우주연상 수상', '가', '수상'), row('2026-12-02', '홍길동 뉴욕비평가협회 여우주연상 쾌거', '나', '수상'),
  row('2026-12-03', '아시아 최초…홍길동, 뉴욕비평가협회 여우주연상', '다', '수상'), row('2026-12-03', '홍길동 신작 예고편 공개', '라'),
  row('2026-12-03', '홍길동 광고 모델 발탁', '마'), row('2026-12-03', '홍길동 기부 소식 전해져', '바')];
check(stories(day, '홍길동').length === 4, '같은 사건을 다룬 기사는 하나로 묶는다');
check(stories(day, '홍길동').find((s) => s.count === 3)?.outlets === 3, '묶은 기사의 매체 수를 실제로 센다');
const linked = [row('2026-05-02', '홍길동 신작 영화 개봉 확정', '가'), { ...row('2026-05-02', '홍길동 신작 영화 개봉 "설레는 마음"', '나'), url: 'https://example.com/a' },
  { ...row('2026-05-03', '홍길동 신작 영화 개봉 기대감', '다'), url: 'javascript:alert(1)' }];
const grouped = stories(linked, '홍길동');
check(grouped.length === 1 && grouped[0].url === 'https://example.com/a' && grouped[0].press === '나', '묶은 사건은 원문 주소가 있는 기사를 대표로 고른다');
const [year] = chronicle(day, { name: '홍길동' });
const shown = [...year.picked, ...year.rest];
const perDay = shown.reduce((o, r) => ({ ...o, [r.d]: (o[r.d] || 0) + 1 }), {});
check(year.total === 6 && Object.values(perDay).every((n) => n <= 2), '하루 두 건을 넘기지 않고, 모은 건수는 그대로 센다');
const long = Array.from({ length: 20 }, (_, i) => Array.from({ length: 30 }, (_, k) => row(`${2007 + i}-${String(k % 12 + 1).padStart(2, '0')}-${String(k % 28 + 1).padStart(2, '0')}`, `홍길동 사건${i}번${k} 소식${k * 7}`))).flat();
const years = chronicle(long, { name: '홍길동' });
check(years.length === 20 && years.slice(1).every((y) => y.picked.length === 3 && new Set(y.picked.map((r) => r.d.slice(0, 7))).size === 3), '해마다 서로 다른 달에서 세 건을 고른다');
const said = (d, quote) => ({ d, quote, title: `홍길동 "${quote}"`, press: '가' });
const talk = [said('2007-05-01', '진짜 연기만 생각했다'), said('2015-05-01', '연기할 때 역설적인 자유를 느낀다'), said('2024-05-01', '배우로서 새 배역에 피가 끓었다'),
  said('2007-06-01', '영화 진짜 좋아요'), said('2015-06-01', '사랑 진짜 어려워요'), said('2024-06-01', '진짜 감사합니다 영화 사랑')];
const themes = agendas(talk, { kind: '문화·예술', name: '홍길동' });
check(themes.length === 1 && themes[0].term === '연기와 배역을 대하는 태도' && themes[0].items.length === 3, '흔한 낱말(진짜·영화·사랑)은 주제가 되지 않는다');
const work = [said('2007-05-01', '‘밀양’ 촬영은 힘들었다'), said('2015-05-01', '‘밀양’ 덕분에 성장'), said('2024-05-01', '다시 봐도 ‘밀양’'), said('2020-05-01', '밀양 지역에 갔다')];
check(agendas(work, { kind: '문화·예술', works: ['밀양'] }).find((a) => a.type === 'work')?.items.length === 3, '작품은 따옴표로 적힌 발언만 묶는다');
check(distinctQuotes([said('2026-01-01', '몸 부서지더라도 해내고 싶었다'), said('2026-01-02', '몸 부서지더라도 해내고 싶었던 액션')]).length === 1, '여러 매체가 옮긴 같은 말은 한 번만');
const films = mergeWorks([[{ title: '길복순', year: 2023, role: '배우', source: 'KOBIS', url: 'work/a/' }], [{ title: '길 복순', year: 2023, role: '출연', source: 'KMDb' }],
  [{ title: '길복순', year: null, role: '대표작', source: 'TMDB' }, { title: '하녀', year: 1960, role: '배우' }, { title: '하녀', year: 2010, role: '배우' }]]);
check(films.length === 3 && films.find((f) => f.title === '길복순').role === '배우' && films.find((f) => f.title === '길복순').url === 'work/a/', '같은 작품은 하나로, 제목이 같아도 연도가 다르면 따로');
check(JSON.stringify([dated('1979~1983년 서울대학교 학사'), dated('1989년 ~ 2002년 : KBS 아나운서'), dated('피아트 설계 (1955년~1959년)'), dated('1995년 3월 ~ 교수'), dated('4차산업혁명위원회 위원')].map((r) => r.d + '|' + r.label))
  === JSON.stringify(['1979~1983|서울대학교 학사', '1989~2002|KBS 아나운서', '1955~1959|피아트 설계', '1995.3~현재|교수', '|4차산업혁명위원회 위원']), '위키백과 경력 줄에서 기간과 내용을 나눈다');
""", encoding="utf-8")
sys.exit(subprocess.run([node, str(script)]).returncode)

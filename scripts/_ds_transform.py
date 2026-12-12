import re, collections, pathlib
E = pathlib.Path('.')
counts = collections.Counter()

# 1) HTML: lds 링크를 nbp 토큰보다 먼저 (8개 진입 페이지)
for name in ['index.html','capital.html','people.html','relations.html','org.html','orgs.html','taste.html','work.html']:
    p = E/name
    s = p.read_text()
    old = '<link rel="stylesheet" href="assets/nbp/tokens.css?v=__BUILD__">'
    assert s.count(old) == 1, name
    new = ('<link rel="stylesheet" href="https://pyw31337.github.io/lets/sdk/lds-tokens.css?v=1.0.0">\n'
           '  <link rel="stylesheet" href="https://pyw31337.github.io/lets/sdk/lds-base.css?v=1.0.0">\n'
           '  ' + old)
    p.write_text(s.replace(old, new))
    counts['html lds links'] += 1

# 2) nbp tokens.css -> 매핑 층 (news 방식, 폴백=토큰 값)
(E/'assets/nbp/tokens.css').write_text('''/* 렛츠피플 토큰 — 디자인시스템 이행 (2026-12-12).
   뼈대 값은 lets/sdk/lds-tokens.css?v=1.0.0 단일 원본을 따르고, 이 파일은
   기존 변수명을 --lds-* 의미 토큰에 매핑하는 층으로만 남는다. 폴백값은
   토큰 값과 동일하게 적어, lds 링크가 없는 페이지(person.html 등)도 같은
   값으로 동작한다.
   배리에이션(허용 범위): 종이색 배경 #fbfbfa, 액센트 #2450e0, 차트 명도
   단계, 관계 유형 색(people.css). 그 외 크기·간격·반경은 토큰 스케일만. */
:root{
  /* 배리에이션: 액센트 계열만 서비스 값으로 덮어쓴다 */
  --lds-accent:#2450e0; --lds-accent-deep:#1b3fb0; --lds-accent-soft:rgba(36,80,224,.10);
  /* 색: 의미 토큰 매핑 */
  --c-bg:#fbfbfa; --c-surface:var(--lds-surface,#ffffff);
  --c-sunken:var(--lds-surface-2,#f1f5f9); --c-sunken-2:var(--lds-surface-3,#e8edf3);
  --c-line:var(--lds-line,#e2e8f0); --c-line-strong:var(--lds-line-strong,#cbd5e1);
  --c-ink-1:var(--lds-ink,#0f172a); --c-ink-2:var(--lds-ink-2,#334155);
  --c-ink-3:var(--lds-ink-3,#64748b); --c-ink-4:var(--lds-muted,#64748b);
  --c-accent:var(--lds-accent,#2450e0); --c-accent-soft:var(--lds-accent-soft,rgba(36,80,224,.10));
  --c-pos:var(--lds-ok,#117c49); --c-pos-soft:var(--lds-ok-soft,#e6f4ec);
  --c-neg:var(--lds-danger,#d33a3a); --c-neg-soft:var(--lds-danger-soft,#fbeaea);
  --c-warn:var(--lds-warn,#b7791f); --c-warn-soft:var(--lds-warn-soft,#faf0dc);
  --c-mute:var(--lds-line-strong,#cbd5e1);
  /* 차트 명도 단계(데이터 시각화 배리에이션) */
  --c-k1:#2450e0; --c-k2:#5d7ff0; --c-k3:#93a9f5; --c-k4:#c2cffa; --c-k5:#dfe6fc;
  /* 글꼴: 단계는 토큰 8단계만 (xl 21→20, 2xl 26→24, 3xl 34→32, display 상한 72→48) */
  --f-sans:var(--lds-font-sans,"Pretendard Variable",Pretendard,-apple-system,"Apple SD Gothic Neo",sans-serif);
  --f-serif:var(--lds-font-serif,"Noto Serif KR","Nanum Myeongjo",serif);
  --fs-xs:var(--lds-fs-caption,12px); --fs-sm:var(--lds-fs-sm,13px); --fs-md:var(--lds-fs-body,15px);
  --fs-lg:var(--lds-fs-lg,17px); --fs-xl:var(--lds-fs-h3,20px); --fs-2xl:var(--lds-fs-h2,24px);
  --fs-3xl:var(--lds-fs-h1,32px); --fs-display:var(--lds-fs-display,clamp(32px,5vw,48px));
  --fw-regular:var(--lds-fw-regular,400); --fw-medium:var(--lds-fw-medium,500);
  --fw-semibold:var(--lds-fw-semibold,600); --fw-bold:var(--lds-fw-bold,700);
  --fw-heavy:var(--lds-fw-extrabold,800);
  --lh-tight:var(--lds-lh-tight,1.3); --lh-snug:var(--lds-lh-caption,1.5); --lh-body:var(--lds-lh-body,1.6);
  --ls-display:-0.035em; --ls-head:-0.02em; --ls-body:-0.01em;
  /* 간격: 토큰 스케일(4/8/12/16/20/24/32/40/48/64)만 */
  --s-1:var(--lds-sp-1,4px); --s-2:var(--lds-sp-2,8px); --s-3:var(--lds-sp-3,12px);
  --s-4:var(--lds-sp-4,16px); --s-5:var(--lds-sp-5,20px); --s-6:var(--lds-sp-6,24px);
  --s-7:var(--lds-sp-8,32px); --s-8:var(--lds-sp-12,48px); --s-9:var(--lds-sp-16,64px);
  --s-10:calc(var(--lds-sp-16,64px) + var(--lds-sp-8,32px));
  --sec-y:var(--lds-sec-gap,clamp(40px,6vw,72px));
  /* 모서리·그림자 */
  --r-sm:var(--lds-r-sm,6px); --r-md:var(--lds-r-md,10px);
  --r-lg:var(--lds-r-lg,16px); --r-full:var(--lds-r-full,999px);
  --e-1:var(--lds-shadow-sm,0 1px 2px rgba(15,23,42,.06));
  --e-2:var(--lds-shadow-md,0 4px 16px rgba(15,23,42,.08));
  /* 레이아웃: 컨테이너·여백 토큰으로 수렴(1440→1320, 거터 상한 64→32) */
  --page-max:var(--lds-page-max,1320px); --gutter:var(--lds-gutter,clamp(16px,4vw,32px));
}
''')

# 3) lets-design-system.css 로컬 복사본: :root 토큰만 매핑 (컴포넌트·폰트 import 유지)
p = E/'css/lets-design-system.css'
pairs = [
 ('--lds-focus: #1d4ed8;', '--lds-focus: var(--lds-accent, #2450e0);'),
 ('--space-6: 6px;', '--space-6: var(--lds-sp-2, 8px);'),
 ('--font-family-base: "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, system-ui, sans-serif;',
  '--font-family-base: var(--lds-font-sans, "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, system-ui, sans-serif);'),
 ('--fs-xs: 11px;', '--fs-xs: var(--lds-fs-caption, 12px);'),
 ('--fs-sm: 13px;', '--fs-sm: var(--lds-fs-sm, 13px);'),
 ('--fs-md: 15px;', '--fs-md: var(--lds-fs-body, 15px);'),
 ('--fs-lg: 17px;', '--fs-lg: var(--lds-fs-lg, 17px);'),
 ('--fs-xl: 20px;', '--fs-xl: var(--lds-fs-h3, 20px);'),
 ('--fs-2xl: 24px;', '--fs-2xl: var(--lds-fs-h2, 24px);'),
 ('--fs-3xl: 32px;', '--fs-3xl: var(--lds-fs-h1, 32px);'),
 ('--fs-display: clamp(28px, 4vw, 40px);', '--fs-display: var(--lds-fs-display, clamp(32px, 5vw, 48px));'),
 ('--lh-tight: 1.25;', '--lh-tight: var(--lds-lh-tight, 1.3);'),
 ('--lh-snug: 1.45;', '--lh-snug: var(--lds-lh-caption, 1.5);'),
 ('--lh-body: 1.6;', '--lh-body: var(--lds-lh-body, 1.6);'),
 ('--bg-page: #f8fafc;', '--bg-page: var(--lds-bg, #f8fafc);'),
 ('--bg-surface: #ffffff;', '--bg-surface: var(--lds-surface, #ffffff);'),
 ('--bg-subtle: #f1f5f9;', '--bg-subtle: var(--lds-surface-2, #f1f5f9);'),
 ('--bg-hover: #e2e8f0;', '--bg-hover: var(--lds-line, #e2e8f0);'),
 ('--border-subtle: #e2e8f0;', '--border-subtle: var(--lds-line, #e2e8f0);'),
 ('--border-strong: #cbd5e1;', '--border-strong: var(--lds-line-strong, #cbd5e1);'),
 ('--text-primary: #0f172a;', '--text-primary: var(--lds-ink, #0f172a);'),
 ('--text-secondary: #334155;', '--text-secondary: var(--lds-ink-2, #334155);'),
 ('--text-muted: #64748b;', '--text-muted: var(--lds-muted, #64748b);'),
 ('--radius-sm: 6px;', '--radius-sm: var(--lds-r-sm, 6px);'),
 ('--radius-md: 10px;', '--radius-md: var(--lds-r-md, 10px);'),
 ('--radius-lg: 16px;', '--radius-lg: var(--lds-r-lg, 16px);'),
 ('--radius-xl: 20px;', '--radius-xl: var(--lds-r-xl, 24px);'),
 ('--radius-full: 9999px;', '--radius-full: var(--lds-r-full, 999px);'),
 ('--shadow-sm: 0 1px 2px 0 rgba(15, 23, 42, 0.05);', '--shadow-sm: var(--lds-shadow-sm, 0 1px 2px rgba(15,23,42,.06));'),
 ('--shadow-md: 0 4px 6px -1px rgba(15, 23, 42, 0.07), 0 2px 4px -2px rgba(15, 23, 42, 0.05);',
  '--shadow-md: var(--lds-shadow-md, 0 4px 16px rgba(15,23,42,.08));'),
]
s = p.read_text()
for old, new in pairs:
    assert s.count(old) == 1, old
    s = s.replace(old, new); counts['lds-copy mapping'] += 1
for n, tok in [(4,'sp-1'),(8,'sp-2'),(12,'sp-3'),(16,'sp-4'),(20,'sp-5'),(24,'sp-6'),(32,'sp-8'),(40,'sp-10'),(48,'sp-12'),(64,'sp-16')]:
    old = f'--space-{n}: {n}px;'
    assert s.count(old) == 1, old
    s = s.replace(old, f'--space-{n}: var(--lds-{tok}, {n}px);'); counts['lds-copy mapping'] += 1
p.write_text(s)

# 4) people.css 리터럴 치환
p = E/'css/people.css'
s = p.read_text()
for old, new in [('900','800'),('850','800'),('750','700'),('650','600')]:
    s, n = re.subn(r'(font-weight\s*:\s*)' + old + r'\b', r'\g<1>' + new, s)
    counts[f'fw {old}->{new}'] += n
fsmap = {'12.5':'var(--lds-fs-sm, 13px)','13.5':'var(--lds-fs-sm, 13px)','14':'var(--lds-fs-sm, 13px)','14.5':'var(--lds-fs-body, 15px)',
 '15.5':'var(--lds-fs-body, 15px)','16.5':'var(--lds-fs-lg, 17px)','16':'var(--lds-fs-body, 15px)','18':'var(--lds-fs-lg, 17px)','19':'var(--lds-fs-lg, 17px)',}
def fs_repl(m):
    v = m.group(2)
    if v in fsmap:
        counts[f'fs {v}'] += 1
        return m.group(1) + fsmap[v]
    return m.group(0)
s = re.sub(r'(font-size\s*:\s*)([0-9.]+)px(?=\s*[;}])', fs_repl, s)
def sp_repl(m):
    prop, val = m.group(1), m.group(2)
    def one(mm):
        v = mm.group(1)
        mp = {'6':'8','10':'12','14':'16'}
        if v in mp:
            counts[f'spacing {v}->{mp[v]}'] += 1
            return mp[v] + 'px'
        return mm.group(0)
    return prop + re.sub(r'(?<![0-9.\-])(6|10|14)px\b', one, val)
s = re.sub(r'((?:margin|padding|gap|row-gap|column-gap)[a-z-]*\s*:\s*)([^;}]+)', sp_repl, s)
def r_repl(m):
    v = m.group(2)
    mp = {'3':'var(--lds-r-sm, 6px)','4':'var(--lds-r-sm, 6px)','5':'var(--lds-r-sm, 6px)',
          '7':'var(--lds-r-md, 10px)','8':'var(--lds-r-md, 10px)',
          '9':'var(--lds-r-md, 10px)','12':'var(--lds-r-lg, 16px)',
          '99':'var(--lds-r-full, 999px)',}
    if v in mp:
        counts[f'radius {v}'] += 1
        return m.group(1) + mp[v]
    return m.group(0)
s = re.sub(r'(border-radius\s*:\s*)([0-9]+)px(?=\s*[;}])', r_repl, s)
s, n = re.subn(r'(min-height\s*:\s*)44px\b', r'\g<1>var(--lds-hit, 44px)', s); counts['min-height 44'] += n
for old, new in [
 ('--r-lg: 14px;', '--r-lg: var(--lds-r-lg, 16px);'),
 ('--pad: clamp(16px, 3vw, 40px);', '--pad: var(--lds-gutter, clamp(16px, 4vw, 32px));'),
 ('--max: 1320px;', '--max: var(--lds-page-max, 1320px);'),
 ('--display: clamp(26px, 3.2vw, 38px);', '--display: clamp(24px, 3.2vw, 32px);'),
 ('--gap-section: clamp(44px, 5vw, 68px);', '--gap-section: var(--lds-sec-gap, clamp(40px, 6vw, 72px));'),
 ('--accent-soft: var(--c-accent-soft);', '--accent-soft: var(--c-accent-soft); --ink-3: var(--c-ink-3);'),
]:
    c = s.count(old); assert c >= 1, old
    s = s.replace(old, new); counts['root remap'] += c
p.write_text(s)

for k in sorted(counts): print(k, counts[k])

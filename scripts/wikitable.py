"""위키 문서의 {| … |} 표를 행·열 격자로 읽는다(rowspan·colspan 펼침, 각주·서식 제거)."""
from __future__ import annotations

import re
def clean(c):
    c=re.sub(r'<ref[^>]*?/>|<ref[^>]*?>.*?</ref>','',c,flags=re.S)
    c=re.sub(r'<!--.*?-->','',c,flags=re.S)
    c=re.sub(r'<[^>]+>','',c)
    c=re.sub(r"'''?",'',c)
    c=re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]',r'\1',c)
    return re.sub(r'\s+',' ',c).strip()
def attrs_split(cell):
    # "attrs | content" (single pipe not part of [[ ]])
    m=re.match(r'^((?:[^|\[\]]|\[\[[^\]]*\]\])*?)\|(?!\|)(.*)$',cell,flags=re.S)
    if m and ('=' in m.group(1)):
        return m.group(1),m.group(2)
    return '',cell
def span(a,k):
    m=re.search(k+r'\s*=\s*"?(\d+)',a); return int(m.group(1)) if m else 1
def grid(t):
    rows=[];cur=None
    for line in t.split('\n')[1:]:
        line=line.rstrip()
        if line.startswith('|}'): break
        if line.startswith('|+'): continue
        if line.startswith('|-'):
            cur=[];rows.append(cur);continue
        if line[:1] in '!|':
            if cur is None: cur=[];rows.append(cur)
            hdr=line[0]=='!'
            body=line[1:]
            parts=re.split(r'\|\||!!',body)
            for p in parts:
                a,c=attrs_split(p)
                cur.append((clean(c),span(a,'colspan'),span(a,'rowspan'),hdr))
        elif cur and cur: # continuation
            pass
    # expand
    out=[];pend={}
    for r in rows:
        row=[];col=0;it=iter(r);
        cells=list(r);i=0
        while i<len(cells) or col in pend:
            if col in pend:
                v,n=pend[col];row.append(v)
                if n>1: pend[col]=(v,n-1)
                else: del pend[col]
                col+=1;continue
            v,cs,rs,h=cells[i];i+=1
            for k in range(cs):
                row.append(v)
                if rs>1: pend[col]=(v,rs-1)
                col+=1
        out.append(row)
    return out
def tables(wt):
    i=0;res=[]
    while True:
        a=wt.find('{|',i)
        if a<0:break
        b=wt.find('\n|}',a); res.append((a,wt[a:b+3])); i=b+3
    return res

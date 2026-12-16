"""Parsers in scripts/collect_politics.py — fixed text from real NESDC / Gallup pages (no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_politics as cp  # noqa: E402

DETAIL = """<div>6.표본오차 용어 설명 조사대상 설명</div><table>여론조사 기본 등록 글번호 17409 여론조사 명칭 선거구분 제22대 대통령선거 지역 전국 전체
선거명 정기(정례)조사,정당지지도,대통령선거 (전국 정기(정례)조사 정당지지도 대통령선거 ) 조사의뢰자 인터넷언론 : 스트레이트뉴스
조사기관명 조원씨앤아이 공동조사기관명 조사지역 전국 조사일시 2026-12-12 &nbsp; 11 시 00 분 ~ 20 시 18 분 2026-12-14 &nbsp; 11 시 00 분 ~ 12 시 10 분
조사일수 조사시간 15시간 45분 조사대상 전국 거주 만18세 이상 남녀 표본의 크기 표본의 크기 구분 조사완료 사례수(명) 가중값 적용 기준 사례수(명) 전체 2001 2001
조사방법 1 무선 ARS 100 % 피조사자 선정방법 조사방법 2 % 전체 접촉률 17.9% 전체 응답률 3.4% 표본오차 95% 신뢰수준에 &plusmn;2.2%P
여론조사결과 공표·보도 매체 방송 공표·보도 매체명 스트레이트뉴스 홈페이지 최초 공표·보도 지정일시 2026-12-16 05시 00분 전체질문지 자료
<a onclick="javascript:view('AAA%3D', 'BBB%3D%3D', 'B0000005', 'KKK%3D');" >설문지_스트레이트뉴스(26년 27차).pdf</a>
결과분석 자료 <a onclick="javascript:view('AAA%3D', 'CCC%3D%3D', 'B0000005', 'KKK%3D');" >스트레이트뉴스(26년 27차) 보고서.pdf</a></table>"""

GALLUP = """    ● 역대 대통령 직무 수행 평가 1988-2026 (%)
     13대 노태우      긍정   29  57  53  41  45  28  26   -  28  18  28  25  12   -   -  15   -  12   -   -
      1988-1993   부정   46  16  25  27  25  41  45   -  40  62  55  54  40   -   -  41   -  56   -   -
     21대 이재명      긍정   60  58  62  63  46
      2025-2030   부정   29  32  28  28  44
"""


def layout(rows):
    """[(y, [(x, text), ...]), ...] → pdftotext -bbox 단어 목록(글자당 6pt 폭) — 기관별 PDF 모양을 고정 재현."""
    words = []
    for y, items in rows:
        for x, t in items:
            words.append({"x0": x, "x1": x + 6 * len(t), "y0": y, "y1": y + 8, "t": t})
    return [words]


# NBS형: 괄호 사례수, 정수 값, T2/B2 합계 열
NBS = layout([
    (10, [(40, "[표"), (60, "1]"), (80, "국정운영"), (130, "평가")]),
    (30, [(200, "①매우"), (250, "②잘하는"), (300, "③잘못하는"), (350, "④매우"), (400, "모름"), (450, "T2(①+②)"), (500, "B2(③+④)")]),
    (50, [(40, "▩전체▩"), (100, "(1,000)"), (150, "(1,000)"), (205, "18"), (255, "28"), (305, "18"), (355, "26"), (405, "9"), (455, "46"), (505, "44")]),
    (62, [(40, "중도"), (100, "(301)"), (150, "(300)"), (205, "20"), (255, "23"), (305, "21"), (355, "22"), (405, "14"), (455, "43"), (505, "43")]),
    (74, [(40, "무당층"), (100, "(150)"), (150, "(140)"), (205, "5"), (255, "20"), (305, "25"), (355, "30"), (405, "20"), (455, "25"), (505, "55")]),
])
# 한국갤럽형: 쉼표 사례수, 퍼센트 값, 합계 열 없이 '잘하고 있다/잘못하고 있다'
GALLUP_T = layout([
    (10, [(40, "대통령"), (80, "직무"), (110, "수행"), (140, "평가")]),
    (30, [(200, "잘하고"), (250, "잘못하고"), (300, "의견"), (350, "모름")]),
    (40, [(200, "있다"), (250, "있다"), (300, "유보"), (350, "응답거절")]),
    (60, [(40, "전체"), (100, "1,003"), (150, "1,003"), (205, "35%"), (255, "54%"), (305, "11%"), (355, "3%")]),
    (72, [(40, "중도"), (100, "300"), (150, "298"), (205, "37%"), (255, "51%"), (305, "12%"), (355, "2%")]),
])
# 적합도 표: 열 머리에 질문 문장 조각이 섞여도 끝의 이름만 쓴다
CAND_T = layout([
    (10, [(40, "3."), (60, "차기"), (90, "대선"), (120, "후보"), (150, "적합도")]),
    (30, [(195, "가장오세훈"), (250, "적합한조국"), (300, "한동훈"), (350, "그외인물"), (400, "없음")]),
    (50, [(40, "전체"), (100, "(1004)"), (150, "(1004)"), (205, "16.0"), (255, "9.5"), (305, "12.8"), (355, "5.3"), (405, "13.0")]),
])


def main():
    rec = cp.parse_detail(DETAIL, 19673)
    assert rec["reg"] == 17409 and rec["client"] == "스트레이트뉴스" and rec["agency"] == "조원씨앤아이", rec
    assert rec["dates"] == ["2026-12-12", "2026-12-14"] and rec["n"] == 2001, rec
    assert rec["contact"] == 17.9 and rec["response"] == 3.4 and rec["moe"] == 2.2, rec
    assert rec["target"] == "전국 거주 만18세 이상 남녀", rec["target"]
    assert rec["methods"] == [{"method": "무선 ARS", "share": 100.0}], rec["methods"]
    assert rec["published"] == "2026-12-16T05:00:00+09:00"
    assert [f["kind"] for f in rec["files"]] == ["questionnaire", "result"], rec["files"]
    assert cp.round_label(rec["files"], rec) == "26년 27차"
    pres = cp.parse_presidents(GALLUP)
    assert [p["name"] for p in pres] == ["노태우", "이재명"], pres
    assert pres[0]["quarters"][7]["pos"] is None and pres[1]["quarters"][4] == {"year": 2, "q": 1, "pos": 46, "neg": 44}
    rows = cp.tag_rows([{"label": "전체"}, {"label": "국민의힘"}, {"label": "긍정"}, {"label": "모름"}, {"label": "진보"}, {"label": "모름"}])
    assert [r["group"] for r in rows] == ["total", "party", "approval", "approval", "ideology", "ideology"], rows
    from poll_pdf import find_tables
    known = {"오세훈", "조국", "한동훈"}
    t = find_tables(NBS, cp.APPROVAL_ANY, cp.APPROVAL_SKIP)[0]
    a = cp.approval_from(t)
    assert (a["pos"], a["neg"], a["dk"]) == (46, 44, 9) and a["seg"] == {"중도층": [43, 43], "무당층": [25, 55]}, a
    a = cp.approval_from(find_tables(GALLUP_T, cp.APPROVAL_ANY, cp.APPROVAL_SKIP)[0])
    assert (a["pos"], a["neg"], a["dk"]) == (35, 54, 11) and a["seg"]["중도층"] == [37, 51], a
    c = cp.candidates_from(find_tables(CAND_T, cp.CAND_ANY, cp.CAND_SKIP)[0], known)
    assert [(x["name"], x["v"]) for x in c] == [("오세훈", 16.0), ("한동훈", 12.8), ("조국", 9.5)], c
    bad = {"columns": ["긍정", "부정"], "rows": [{"label": "전체", "n": 1000, "values": [70.0, 60.0]}]}
    assert cp.approval_from(bad) is None  # 합이 100을 넘으면 열을 잘못 읽은 것 — 버린다
    assert cp.org_of("(주)한국리서치", "㈜엠브레인퍼블릭, 케이스탯리서치, ㈜코리아리서치인터내셔널, ㈜한국리서치") == "NBS"
    assert cp.org_of("한국갤럽조사연구소", "한국갤럽 자체 조사") == "한국갤럽"
    assert cp.org_of("케이에스오아이 주식회사(한국사회여론연구소)") == "KSOI"
    assert cp.weekly_org({"raw": "26.05.11.~12. 무선ARS(100)"}, "리얼미터") == "리얼미터"
    assert cp.weekly_org({"raw": "메타보이스 오마이뉴스 25.01.02.~03."}, "") == "메타보이스"
    import poll_pdf
    joined = poll_pdf._join_pm([{"x0": 0, "x1": 5, "t": "±"}, {"x0": 8, "x1": 20, "t": "3.1"}, {"x0": 30, "x1": 40, "t": "48.0"}])
    assert [w["t"] for w in joined] == ["±3.1", "48.0"], joined  # 2025년 중반까지의 주간 PDF는 '±'가 따로 떨어져 있다
    assert poll_pdf.WNUM.match("0.") and not poll_pdf.WNUM.match("±")
    print("politics parsers ok")


if __name__ == "__main__":
    main()

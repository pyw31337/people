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
    print("politics parsers ok")


if __name__ == "__main__":
    main()

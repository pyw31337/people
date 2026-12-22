import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_site as b

def cat(desc, role="", occ=()): return b.classify({"description": desc, "primary_role": role, "occupations": list(occ)})
def tags(desc): return b.role_tags({"description": desc})

assert cat("Vice President of the United States from 1974 to 1977") == "politics"           # 영어 직책(록펠러)
assert cat("콘스탄티노폴리스의 라틴 황제") == "politics" and "군주" in tags("콘스탄티노폴리스의 라틴 황제")
assert cat("영국의 공주이자 사회활동가") == "public" and tags("영국의 공주이자 사회활동가") == ["왕족"]
assert cat("더불어민주당 충청남도 공주시가선거구 구·시·군의원") == "politics" and "왕족" not in tags("더불어민주당 충청남도 공주시가선거구 구·시·군의원")
assert cat("독일군 장교") == "public" and tags("독일군 장교") == ["군인"]
assert cat("쿠데타로 집권한 군인") == "politics" and "군인" in tags("쿠데타로 집권한 군인")
assert cat("군인 출신 배우") == "culture"                                                    # 다른 분야 강한 말이 있으면 그쪽
assert tags("이탈리아의 제5대 대통령 (1898–1988)") == ["국가원수"]
assert tags("대통령비서실장을 지낸 정치인") == [] and tags("이탈리아 총리") == ["정부수반"]
assert cat("대한민국의 군인 출신 정치가") == "politics"                                     # 군인 출신 정치가는 정치·행정 유지
assert tags("웨일스의 사진가이자 영화 제작자; 마거릿 공주의 전남편") == []                  # 왕족의 배우자는 왕족이 아니다
assert cat("웨일스의 사진가이자 영화 제작자; 마거릿 공주의 전남편") == "culture"
assert tags("Secretary-General, International Maritime Organization") == [] and tags("Son of General Choi Hong Hi") == []
assert tags("Vice President of the United States from 1974 to 1977") == [] and tags("President of the United States") == ["국가원수"]
assert tags("무소속 부산광역시 기장군 구·시·군의 장") == []
assert b.classify({"description": "대한민국의 군인 (1949–2025)", "positions": [{"role": "대한민국의 국방부 장관"}]}) == "politics"
assert b.classify({"description": "프랑스의 군인", "positions": [{"role": "Head of State of Vichy France"}]}) == "politics"
assert b.classify({"description": "대한민국의 군인", "positions": []}) == "public"
pp = {"a": {"category": "public", "category_kr": "x", "role_tags": ["군인"], "positions": [{"role": "대한민국의 국방부 장관"}]},
      "b": {"category": "public", "category_kr": "x", "role_tags": ["군인"], "positions": [{"role": "대사"}]}}
assert b.promote_by_positions(pp) == 1 and pp["a"]["category"] == "politics" and pp["b"]["category"] == "public"
assert tags("더불어민주당 경상남도 남해군 구·시·군의 장") == [] and tags("영국 왕립 해군 제독") == ["군인"]
assert tags("가수") == []
print("category roles ok")

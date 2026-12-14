import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_company_sites as S

assert S.domain_of("www.samsung.com") == "samsung.com"
assert S.domain_of("http://www.hyundai.co.kr/index.do") == "hyundai.co.kr"
assert S.domain_of("https://Kia.com/kr") == "kia.com"
for bad in ("", "-", "없음", "123", "localhost", "http://", "http://10.0.0.1"):
    assert S.domain_of(bad) == "", bad
print("OK company sites")

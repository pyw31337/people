"""영문으로 남은 위키데이터 설명·직함·직업을 한국어로 옮긴다.
사전에 있는 말만 옮기고, 모르는 말은 원문을 그대로 둔다(추측 번역 금지)."""
import re

NATION = {"South Korean": "대한민국", "Korean": "한국", "North Korean": "북한", "American": "미국", "Japanese": "일본",
          "Chinese": "중국", "British": "영국", "English": "영국", "French": "프랑스", "German": "독일", "Italian": "이탈리아",
          "Russian": "러시아", "Canadian": "캐나다", "Australian": "호주", "Spanish": "스페인", "Indian": "인도"}

JOB = {
    "politician": "정치인", "singer": "가수", "actor": "배우", "actress": "배우", "businessperson": "기업인", "businessman": "기업인",
    "businesswoman": "기업인", "voice actor": "성우", "voice actress": "성우", "lawyer": "변호사", "film actor": "영화 배우",
    "film actress": "영화 배우", "television actor": "텔레비전 배우", "television actress": "텔레비전 배우", "stage actor": "연극 배우",
    "journalist": "언론인", "poet": "시인", "baseball player": "야구 선수", "screenwriter": "시나리오 작가", "trot singer": "트로트 가수",
    "writer": "작가", "musician": "음악가", "physician": "의사", "handball player": "핸드볼 선수", "novelist": "소설가",
    "rapper": "래퍼", "footballer": "축구 선수", "football player": "축구 선수", "composer": "작곡가", "film director": "영화감독",
    "television director": "텔레비전 감독", "director": "감독", "field hockey player": "필드하키 선수", "judge": "판사",
    "skater": "스케이트 선수", "speed skater": "스피드스케이팅 선수", "short track speed skater": "쇼트트랙 선수",
    "figure skater": "피겨 스케이팅 선수", "wrestler": "레슬링 선수", "boxer": "복서", "judoka": "유도 선수", "archer": "양궁 선수",
    "fencer": "펜싱 선수", "cyclist": "사이클 선수", "curler": "컬링 선수", "skier": "스키 선수", "swimmer": "수영 선수",
    "golfer": "골프 선수", "tennis player": "테니스 선수", "basketball player": "농구 선수", "volleyball player": "배구 선수",
    "table tennis player": "탁구 선수", "badminton player": "배드민턴 선수", "taekwondo practitioner": "태권도 선수",
    "gymnast": "체조 선수", "weightlifter": "역도 선수", "athlete": "운동선수", "sport shooter": "사격 선수", "shooter": "사격 선수",
    "rower": "조정 선수", "diver": "다이빙 선수", "runner": "육상 선수", "long-distance runner": "장거리 육상 선수",
    "model": "모델", "presenter": "진행자", "comedian": "코미디언", "producer": "프로듀서", "record producer": "음반 프로듀서",
    "singer-songwriter": "싱어송라이터", "songwriter": "작사가", "lyricist": "작사가", "dancer": "무용가", "choreographer": "안무가",
    "artist": "예술가", "painter": "화가", "sculptor": "조각가", "photographer": "사진작가", "architect": "건축가", "designer": "디자이너",
    "professor": "교수", "university teacher": "대학 교수", "researcher": "연구자", "scientist": "과학자", "physicist": "물리학자",
    "chemist": "화학자", "mathematician": "수학자", "biologist": "생물학자", "economist": "경제학자", "historian": "역사학자",
    "philosopher": "철학자", "engineer": "공학자", "inventor": "발명가", "entrepreneur": "기업가", "banker": "은행가",
    "civil servant": "공무원", "diplomat": "외교관", "military officer": "군인", "general": "장군", "soldier": "군인",
    "activist": "활동가", "human rights activist": "인권 운동가", "independence activist": "독립운동가", "judge ": "판사",
    "prosecutor": "검사", "public prosecutor": "검사", "pastor": "목사", "priest": "사제", "monk": "승려", "nurse": "간호사",
    "dentist": "치과의사", "pharmacist": "약사", "chef": "요리사", "youtuber": "유튜버", "streamer": "스트리머", "influencer": "인플루언서",
    "radio personality": "라디오 진행자", "television presenter": "텔레비전 진행자", "announcer": "아나운서", "columnist": "칼럼니스트",
    "essayist": "수필가", "playwright": "극작가", "critic": "비평가", "translator": "번역가", "illustrator": "삽화가",
    "cartoonist": "만화가", "manhwa artist": "만화가", "animator": "애니메이터", "drummer": "드러머", "guitarist": "기타리스트",
    "pianist": "피아니스트", "violinist": "바이올리니스트", "conductor": "지휘자", "opera singer": "성악가", "idol": "아이돌",
    "coach": "코치", "football manager": "축구 감독", "baseball coach": "야구 코치", "basketball coach": "농구 감독",
    "handball coach": "핸드볼 감독", "referee": "심판", "chairperson": "회장", "executive": "경영인", "mixed martial artist": "종합격투기 선수",
    "martial artist": "무술인", "esports player": "e스포츠 선수", "professional gamer": "프로게이머", "jockey": "기수",
    "amateur wrestler": "아마추어 레슬링 선수", "sport cyclist": "사이클 선수", "recording artist": "음반 아티스트",
    "character actor": "성격 배우", "beauty pageant contestant": "미인대회 참가자", "olympic competitor": "올림픽 선수",
    "artistic gymnast": "기계체조 선수", "rugby union player": "럭비 선수", "rugby sevens player": "7인제 럭비 선수",
    "ice dancer": "아이스댄스 선수", "wheelchair curler": "휠체어 컬링 선수", "music arranger": "편곡가", "peace activist": "평화 운동가",
    "jazz musician": "재즈 음악가", "advertising model": "광고 모델", "reality television participant": "리얼리티 출연자",
    "television personality": "방송인", "radio host": "라디오 진행자", "tv host": "방송 진행자", "scholar": "학자",
}

# 위키데이터에 흔하지만 사전에 없던 직업 — 위 목록과 같은 방식으로만 뜻을 적는다.
JOB.update({
    "association football player": "축구 선수", "athletics competitor": "육상 선수", "biathlete": "바이애슬론 선수",
    "academic": "학자", "professional golfer": "프로 골프 선수", "bicycle racer": "사이클 선수", "racing cyclist": "사이클 선수",
    "film producer": "영화 프로듀서", "cross-country skier": "크로스컨트리 스키 선수", "alpine skier": "알파인 스키 선수",
    "freestyle skier": "프리스타일 스키 선수", "ski jumper": "스키 점프 선수", "snowboarder": "스노보드 선수",
    "ice hockey player": "아이스하키 선수", "sledge hockey player": "아이스 슬레지하키 선수", "bobsledder": "봅슬레이 선수",
    "classical singer": "성악가", "child actress": "아역 배우", "child actor": "아역 배우", "trade unionist": "노동운동가",
    "computational chemist": "계산화학자", "pediatrician": "소아과 의사", "sportsperson": "운동선수",
    "military personnel": "군인", "comics artist": "만화가", "literary critic": "문학평론가",
    "educator": "교육자", "film editor": "영화 편집자",
})

ROLE = {
    "Knesset member": "이스라엘 크네세트 의원", "UNICEF Goodwill Ambassador": "유니세프 친선대사",
    "President of the Jury at the Cannes Festival": "칸 영화제 심사위원장", "People's Deputy of Ukraine": "우크라이나 최고회의 의원",
    "Minister of Foreign Affairs": "외무장관", "Minister of Finance": "재무장관", "Minister of Defence": "국방장관",
    "Minister of Defense": "국방장관", "Minister of the Interior": "내무장관", "Minister of Justice": "법무장관",
    "Minister of Education": "교육장관", "Minister of Health": "보건장관", "Prime Minister": "총리", "prime minister": "총리",
    "Leader of the Opposition": "야당 대표", "board member": "이사회 구성원", "chairperson": "의장", "Chairperson": "의장",
    "member of the Swedish Riksdag": "스웨덴 의회 의원", "member of the House of Commons of Canada": "캐나다 하원의원",
    "member of the Chamber of Deputies of the Italian Republic": "이탈리아 하원의원",
    "member of the Chamber of Deputies of the Kingdom of Italy": "이탈리아 왕국 하원의원",
    "Italian senator for life": "이탈리아 종신 상원의원", "senator of the Kingdom of Italy": "이탈리아 왕국 상원의원",
    "Member of the Congress of Deputies": "스페인 하원의원", "member of the Sejm": "폴란드 하원의원",
    "member of the Parliament of Norway": "노르웨이 의회 의원", "member of the Parliament of Finland": "핀란드 의회 의원",
    "member of the House of Representatives of the Netherlands": "네덜란드 하원의원",
    "member of the National Assembly of Hungary": "헝가리 국회의원", "member of the Bulgarian National Assembly": "불가리아 국회의원",
    "member of the Chamber of Representatives of Belgium": "벨기에 하원의원", "Senator of Belgium": "벨기에 상원의원",
    "member of the Reichstag of the Weimar Republic": "바이마르 공화국 제국의회 의원", "member of the Reichstag of Nazi Germany": "나치 독일 제국의회 의원",
    "Deputy of the French Third Republic": "프랑스 제3공화국 하원의원", "member of Rajya Sabha": "인도 상원의원",
    "Member of the Académie française": "아카데미 프랑세즈 회원", "Byzantine emperor": "비잔티움 황제",
    "President of the Royal Society": "왕립학회 회장", "president of the French Academy of Sciences": "프랑스 과학 아카데미 회장",
    "Member of the Politburo of the CPSU Central Committee": "소련공산당 중앙위원회 정치국원",
    "Representative of the Parliamentary Assembly of the Council of Europe": "유럽평의회 의원총회 대표",
    "substitute member of the Parliamentary Assembly of the Council of Europe": "유럽평의회 의원총회 대리 대표",
    "Chairperson of ECOWAS": "서아프리카경제공동체 의장", "chairperson of the Organisation of African Unity": "아프리카통일기구 의장",
    "Secretary General of the Non-Aligned Movement": "비동맹운동 사무총장", "Chairman of the Council of CIS Heads of State": "독립국가연합 국가원수회의 의장",
    "French co-prince of Andorra": "안도라 공동 대공", "président-directeur général": "대표이사 회장",
    "Italian Minister of Foreign Affairs": "이탈리아 외무장관", "Italian Minister of the Interior": "이탈리아 내무장관",
    "Minister of Defense of Israel": "이스라엘 국방장관", "President pro tempore of the Union of South American Nations": "남미국가연합 임시의장",
}

_nat = "|".join(sorted(map(re.escape, NATION), key=len, reverse=True))
_DESC = re.compile(rf"^(?P<nat>{_nat})(?:-(?P<nat2>[A-Za-z]+))?\s+(?P<job>[A-Za-z].*)$")
# "lawyer and politician"·"lawyer, politician"·"singer & actor" — 위키데이터 설명에는
# 직업이 여럿인 사람이 이렇게 이어진다.
_JOB_SPLIT = re.compile(r",\s*|\s+and\s+|\s*&\s*")
_PAREN = re.compile(r"\s*\(([^()]*)\)\s*$")
# 위키데이터가 직업 앞에 붙이는 한정어 — 나머지가 사전에 있으면 함께 옮긴다.
_QUALIFIER = re.compile(r"^(?:male|female)\s+", re.I)
_OLYMPIC = re.compile(r"^Olympic\s+", re.I)


def occupation(text):
    raw = (text or "").strip()
    return JOB.get(raw.lower()) or JOB.get(_QUALIFIER.sub("", raw).lower()) or JOB.get(_OLYMPIC.sub("", raw).lower())


def _paren_ko(inner):
    """"(born 1987)" → "(1987년생)", "(1934-2010)" → "(1934–2010)". 모르는 괄호는 None."""
    inner = (inner or "").strip()
    if re.fullmatch(r"born\s*\d{4}", inner, re.I):
        return inner.split()[-1] + "년생"
    if re.fullmatch(r"\d{4}\s*[-–]\s*(?:\d{4})?", inner):
        return inner.replace("-", "–")
    if inner.lower().startswith("orcid"):
        return ""
    return None


def description(text):
    """"South Korean singer" → "대한민국의 가수", "South Korean lawyer and politician" →
    "대한민국의 변호사·정치인". 하나라도 모르는 말이나 괄호가 있으면 원문 그대로(추측 번역 금지)."""
    src = (text or "").strip()
    low = src.lower()
    if low in JOB:
        return JOB[low]
    base, suffix = src, ""
    m = _PAREN.search(base)
    if m:
        inner = _paren_ko(m.group(1))
        if inner is None:
            return text
        base = base[:m.start()].strip()
        suffix = f" ({inner})" if inner else ""
    nation = _DESC.match(base)
    if nation and nation.group("nat2"):
        return text
    jobs_text = nation.group("job") if nation else base
    parts = [p.strip() for p in _JOB_SPLIT.split(jobs_text) if p.strip()]
    jobs = [occupation(p) for p in parts]
    if not parts or not all(jobs):
        return text
    joined = "·".join(jobs)
    if nation:
        return f"{NATION[nation.group('nat')]}의 {joined}" + suffix
    return joined + suffix


def role(text):
    return ROLE.get((text or "").strip(), text)

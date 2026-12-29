"""문체·구성 검사(종목 공통): writing_rules.md를 사람이 기억하지 않아도 되게 기계로 잡는다.

    python style_lint.py 437730   → 문제 목록, 있으면 종료코드 1 (research.py --finish가 Word 전에 막는다), 경고는 '[경고]'로 출력만
막는 것(lint)
- 제목 비유·대구, 제목 숫자 2개 이하, 첫 두 문단(■ 체크포인트 제외) 숫자 8개 이하, '# 부록' 있음
- IR협의회 절 순서·표지 ■ 3줄·산업현황 출처 인용 2개(structure), 판정어(verdict_words)
- 투자포인트 개수(thesis_points·point_count — 이 검사는 여기 한 곳): thesis.md ### 2~3개, 본문 ### 수 = thesis 수(thesis 없으면 본문 2개 이상),
  같은 자리 본문·thesis 제목의 핵심 낱말 겹침, 투자포인트 소제목 하락·제약형(point_headings)
- 소제목(##·###)은 결론형 명사구 — '~다'·'?'로 끝나는 문장 소제목은 막음(headings, 2026-12-07 IR협의회 양식: 콜론 규칙 폐지)
- 측주: 투자포인트·실적·Valuation의 ### 소절마다(### 없는 절은 ## 아래) 소제목 바로 아래 '> 측주: …' 1~4줄(sidenotes)
- 증권사 시각 600자·부록 비대(layout)
- 메타·지시·예고 문장, 작업 흔적, 본문에 내부 파일명·폴더
- 필수·계획 도표/캡처를 본문에 다 썼는지, 계획 밖 그림은 없는지(chart_plan.json), 그림 뒤 해석 문단, 기업개요 그림·원문 캡처 1장
- 그림·표 아래 3줄 안 '자료:' 줄(source_lines), 빈 소제목(empty_headings)
경고(warnings — 칸 채우기 검사, 2026-12-08 사용자 승인으로 실패에서 내림)
- 제목 '회사명 : 핵심 사실' 콜론(title_form), 산업현황 유형별 그림 수·글자 수·숫자 패턴(industry_depth),
  어려운 말 첫 괄호 풀이(glossary), [핵심] 노트 반영(core_notes hard=False)
  (실패로 되돌림 2026-12-08: 요약 판정 문장·확인 시점(summary_verdict), [핵심] 중 K8 회사 계획·20% 넘는 부문 매출 금액(core_notes hard=True))
- 서술 문단 숫자 12개 초과·6개 초과 문단 30% 초과(readability), 긴 문단·긴 본문(length)
- 숫자 4개 이상 문장 10% 초과(dense_sentences), '우리는' 문장 4개 이상(we_sentences),
  출처 없는 최상급(unsourced_superlatives), 실적 절에만 있는 수주잔고·공급계약 증거(evidence_placement) …
옮긴 것: 부록 '확인이 필요한 질문' → thesis_check.questions, 실적 숫자 대조 → audits.py(body_vs_numbers는 audits가 부른다)
"""
import re
import sys
from pathlib import Path

from citations import TAG   # 인용 정규식은 citations 한 곳(W 포함)

DATA = Path(__file__).resolve().parent / "data"
META = ["결론부터 말하면", "질문을 뒤집어", "이 표가 말하는", "이 글은", "알아보", "기억해 둘", "짚어 둘", "눈여겨볼",
        "인 이유다", "라는 뜻이다", "읽어야 한다", "읽으면 안 된다", "조심해서 읽을", "살펴보자", "정리하면", "요약하면"]
TRACE = ["작성자 계산", "작성자 가정", "정독", "조회일", "누적값 차감", "에이전트", "노트에", "미확인으로 둔다", "[핵심]"]
METAPHOR = ["옷을 갈아입", "먼저 왔고", "먼저 왔다", "숙제", "약한 고리", "발목을 잡", "발목이 잡", "날개를 달", "날개를 단", "신호탄", "청신호", "빨간불"]
EXEMPT_H = ("확인 이벤트", "향후 확인", "다가오는", "부록")
NUM = re.compile(r"(?<![\d.,])\d[\d,]*(?:\.\d+)?")  # 숫자 토큰(연·월·분기 포함 단순 세기)
FILEREF = re.compile(r"(?<![\w/(])(deep|tables|biz|sec|doc_cache)/|(?<![\w/])[A-Za-z0-9_\-]+\.(json|csv|py|md)\b")
BODY_MAX = 25000  # IR협의회 양식(2026-12-07): 본문 약 18쪽 — 목표 2만~2.5만 자
LABEL = re.compile(TAG.pattern + r"|20\d\d년|\d{1,2}월(?:\s?\d{1,2}일)?|\d{1,2}/\d{1,2}|\d+개월|[1-4]Q\d\d|\d\s?분기|20\d\d[EF]|HS\s?\d+|\d+kV|20\d\d-\d\d(?:-\d\d)?")


def nums(s):
    """읽는 부담이 되는 숫자만 센다: 연도·월·날짜·분기·기간(개월)·품목번호·전압 규격 같은 이름표는 뺀다."""
    return NUM.findall(LABEL.sub(" ", s))

APPX = re.compile(r"^#\s*부록", re.M)


def _plain(block):  # 표·그림·제목·목록을 뺀 서술 문단만
    b = block.strip()
    return b and not b.startswith(("|", "#", "!", "-", "*"))


def lint(code):
    base = DATA / code
    raw = (base / "report.md").read_text(encoding="utf-8")
    md = strip_side(raw)  # 측주 줄은 본문 문단이 아니다(문단·숫자 검사에서 뺀다) — 측주 검사만 raw를 본다
    out = []
    lines = md.splitlines()
    title = lines[0]
    if re.search(r"(는|은)\s[^,]*고,\s.*(다|만든다|간다)\b", title) or any(m in title for m in METAPHOR):
        out.append(f"제목에 대구·비유 → {title}")
    tnums = NUM.findall(re.sub(r"\(기준일[^)]*\)", "", title.split(" : ", 1)[-1]))
    if len(tnums) > 2:
        out.append(f"제목 숫자 {len(tnums)}개(2개 이하) → {title}")
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    if not am:
        out.append("'# 부록' 없음 — 증권사 추정 비교·자체 추정 상세·민감도·재무 상세는 부록으로 옮긴다")
    paras = [b for b in re.split(r"\n\s*\n", main) if _plain(b)]
    first = sum(len(nums(p)) for p in [b for b in paras if not b.lstrip().startswith("■")][:2])  # 표지 ■ 체크포인트는 개조식 숫자 요약이라 빼고 센다
    if first > 8:
        out.append(f"첫 두 문단 숫자 {first}개(8개 이하) — 회사가 무엇인지·투자포인트를 먼저, 숫자는 뒤로")
    for fm in FILEREF.finditer(re.sub(r"!\[.*?\]\(.*?\)", "", md)):
        out.append(f"본문에 내부 파일명·폴더 → {fm.group(0)}")
    for ln in lines:
        if ln.startswith("## ") and not any(e in ln for e in EXEMPT_H):
            if any(w in ln for w in AI_HEADS):
                out.append(f"소제목이 지어낸 이름표다(증권사·블로그가 쓰는 명사형으로: 기업개요 및 매출구조, 3분기 실적, 밸류에이션 …) → {ln}")
            tail = ln.split(" : ", 1)[-1]  # 대구는 콜론 뒤에서, "~고, ~다" 꼴만(수주잔고·재고·최고 같은 낱말은 대구가 아니다)
            if re.search(r"\S고,\s.+다$", tail) or any(m in ln for m in METAPHOR):
                out.append(f"소제목 대구·비유 → {ln}")
    body = re.sub(r"!\[.*?\]\(.*?\)", "", md)
    for w in META:
        for m in re.finditer(re.escape(w), body):
            out.append(f"메타·지시 문장 '{w}' → …{body[max(0, m.start() - 25):m.end() + 15]}…".replace("\n", " "))
    for w in TRACE + METAPHOR:
        for m in re.finditer(re.escape(w), body):
            out.append(f"작업 흔적·비유 '{w}' → …{body[max(0, m.start() - 25):m.end() + 15]}…".replace("\n", " "))
    import json
    plan = json.loads((base / "chart_plan.json").read_text(encoding="utf-8")) if (base / "chart_plan.json").exists() else {}
    used = set(re.findall(r"charts/([\w]+)\.png", md))
    need = ["01_quarterly", "02_annual", "04_margin"] + [c["id"] for c in plan.get("charts", [])
                                                                        if not (c.get("type") == "peers_table" and not c.get("multiple"))]  # 표만 만드는 peers_table은 그림이 없다
    for f in need:  # 필수 도표와 계획에 적은 도표는 본문에 써야 한다(안 쓸 거면 계획에서 지운다)
        if f not in used:
            out.append(f"계획·필수 도표를 본문에 안 씀 → charts/{f}.png")
    # 그림으로 회사를 보여 준다(2026-12-02) — 블로그처럼 기업개요에 그림,
    # 원문 자료(증권사·IR)가 있으면 캡처 1장 이상(우리가 못 그리는 공정도·구조도·로드맵·추정 표)
    main_md = md[:APPX.search(md).start()] if APPX.search(md) else md
    ov = next((s for s in re.split(r"\n(?=## )", main_md) if s.startswith("## ") and re.search(KINDS[0][1], s.splitlines()[0])), "")  # 절 구조 검사와 같은 낱말로 찾는다
    if ov and "![" not in ov:
        out.append("기업개요 절에 그림이 없다 — 회사가 무엇을 하는지 보여 주는 그림(공정도·사업 구조도·제품 사진 캡처, 없으면 제품별 매출 도표)")
    sid = base / "source_ids.json"
    has_src = sid.exists() and any(k[:1] in "RI" for k in json.loads(sid.read_text(encoding="utf-8")))
    if has_src and "captures/" not in main_md:
        out.append("원문 캡처가 0장 — 증권사·IR 자료의 그림 중 우리가 다시 그릴 수 없는 것(공정도·사업 구조도·로드맵·추정 표)을 캡처한다(카드의 '캡처 후보')")
    caps = {c["id"] for c in plan.get("captures", [])}
    used_caps = set(re.findall(r"captures/([\w]+)\.png", md))
    for f in caps - used_caps:
        out.append(f"계획한 캡처를 본문에 안 씀 → captures/{f}.png")
    for f in used_caps - caps:
        out.append(f"계획에 없는 캡처(출처·쪽을 chart_plan.json에 적는다) → captures/{f}.png")
    for f in used - set(need) - {"30_pbr_band"}:  # 계획 밖 기본 도표를 썼다면 계획에 적는다(밴드 그림은 valuation.py가 만든다)
        out.append(f"계획에 없는 도표(chart_plan.json에 builtin으로 적는다) → charts/{f}.png")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", md) if b.strip()]
    for i, b in enumerate(blocks):  # 그림 바로 뒤에는 해석 문단(그림만 놓고 넘어가지 않는다)
        if b.startswith("![") and b.endswith(")"):
            nxt = blocks[i + 1] if i + 1 < len(blocks) else ""
            if not nxt or nxt.startswith(("![", "#", "|")):
                out.append(f"그림 뒤 해석 문단 없음 → {b[:50]}")
    tech = base / "tech.json"
    asof = json.loads(tech.read_text(encoding="utf-8")).get("기준일", "") if tech.exists() else ""
    out += structure(md, asof)
    out += layout(md) + headings(md) + sidenotes(raw) + voice(md)
    out += company_claims(base, md) + negative_claims(code, md) + stale_estimates(base, md)
    out += source_lines(base)
    out += empty_headings(md) + thesis_points(md, base) + point_headings(md)   # 하락·제약형 소제목은 실패(thesis_check와 같게 — 2026-12-08 실행 전 감사)
    # 실패로 되돌림(과거 실수 되살리기 2026-12-08): 요약 판정·확인 시점, [핵심] 중 K8 회사 계획·20% 넘는 부문 매출 금액 — 나머지 [핵심]은 경고
    out += summary_verdict(md) + core_notes(base, md, hard=True)
    if (base / "numbers.json").exists():   # 실적 숫자 대조(body_vs_numbers)는 audits.py가 부른다
        N = json.loads((base / "numbers.json").read_text(encoding="utf-8"))
        out += verdict_words(md, N) + multiple_forms(md, N)
    if "{{" in md:
        out.append("치환 안 된 자리표시가 report.md에 남았다 — body/에 쓰고 join_body로 합친다")
    return out


def title_form(md):
    """경고: 제목 '회사명 : 핵심 사실' 꼴(build_pdf 표지는 콜론이 없어도 회사명을 떼고 쓴다 — build_pdf.cover_title)."""
    title = md.splitlines()[0] if md.strip() else ""
    return [] if " : " in title else [f"제목 형식: '회사명 : 핵심 사실'이 아니다 → {title}"]


def chart_end(base, md):
    """경고: 도표 제목이 말하는 분기가 그림의 마지막 분기보다 늦다(동성화인텍·한국카본 — 그림은 2분기까지인데 제목은 3분기 값)."""
    import json
    key = lambda q, y: (int(y), int(q))
    out = []
    for cap, f in re.findall(r"!\[([^\]]*)\]\((charts/\w+)\.png\)", md):
        j = base / f"{f}.json"
        e = re.fullmatch(r"([1-4])Q(\d\d)", json.loads(j.read_text(encoding="utf-8")).get("end", "")) if j.exists() else None
        qs = [key(q, y) for y, q in re.findall(r"20(\d\d)년\s*([1-4])분기", cap)] + [key(q, y) for q, y in re.findall(r"([1-4])Q(\d\d)(?!\d)", cap)]
        if e and qs and max(qs) > key(*e.groups()):
            out.append(f"도표 제목의 시점이 그림에 없다 — 그림은 {e[0]}까지다 → [{cap}] {f}.png")
    return out


# 본문 절은 이름을 강제하지 않고 낱말로 알아본다(증권사·블로그가 쓰는 명사형 소제목을 그대로 쓰게)
# IR협의회 양식 순서(2026-12-07): 기업개요 → 산업현황 → 투자포인트 → 실적 추이 및 전망 → 증권사 시각 → Valuation → 리스크 → 향후 이벤트·체크포인트
KINDS = [("기업개요", r"기업\s?개요"), ("산업현황", r"산업\s?(현황|동향|분석|환경)"), ("투자포인트", r"투자\s?포인트"),
         ("실적", r"실적"), ("증권사 시각", r"증권사|컨센서스|시장의 시각"), ("밸류에이션", r"(?i)valuation|밸류에이션"),
         ("리스크", r"리스크|위험\s?요인"), ("향후 확인 사항", r"향후\s?(확인|이벤트)|체크포인트")]
AI_HEADS = ["지금 무슨 일이", "회사와 사업 모델"]
JARGON = ["재공품", "운전자본", "재고자산회전", "공헌이익", "영업레버리지"]
NOW_MAX_ROWS = 16  # 실적 절 표 줄 수


def _sections(main):
    """부록 앞 본문을 '## ' 소제목 단위로 → [(소제목, 내용)]"""
    parts = re.split(r"^## ", main, flags=re.M)
    return [(p.split("\n", 1)[0], p.split("\n", 1)[1] if "\n" in p else "") for p in parts[1:]]


def _split4(md):
    """부록 앞 본문 → (앞 4절, 나머지 절). 앞 4절(요약·기업개요·산업현황·투자포인트)은 확실성을 괄호 꼬리표가 아니라 말투로 드러내는
    범위다(writing_rules 6·7절). 요약 = 첫 '## ' 앞에서 표지(제목·■ 체크포인트 줄)를 뺀 것 — 표지는 나머지 쪽."""
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    lines = re.split(r"^## ", main, maxsplit=1, flags=re.M)[0].splitlines()
    cover = lambda ln: ln.startswith(("#", "■"))
    pats = [p for n, p in KINDS[:3]]
    front, back = ["\n".join(ln for ln in lines if not cover(ln))], ["\n\n".join(ln for ln in lines if cover(ln))]
    for h, b in _sections(main):
        (front if any(re.search(p, h.split(" : ")[0]) for p in pats) else back).append(b)
    return "\n\n".join(front), "\n\n".join(back)


def structure(md, asof=""):
    """writing_rules 7절: 이해가 쌓이는 순서, '지금 무슨 일이' 분량, 향후 확인 표."""
    out = []
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    secs = _sections(main)
    where, start = {}, 0
    for name, pat in KINDS:  # 앞 절보다 뒤에서 찾는다 → 순서까지 함께 확인
        idx = next((i for i, (h, _) in enumerate(secs) if i >= start and re.search(pat, h)), None)
        if idx is None:
            out.append(f"본문에 '{name}' 절이 없거나 순서가 다르다(기업개요 → 산업현황 → 투자포인트 → 실적 추이 및 전망 → 증권사 시각 → Valuation → 리스크 → 향후 이벤트·체크포인트)")
        else:
            where[name], start = idx, idx + 1
    if "산업현황" in where and len(TAG.findall(secs[where["산업현황"]][1])) < 2:   # 투자포인트 개수는 thesis_points 한 곳
        out.append("'산업현황' 절 출처 인용 2개 미만 — 시장 규모·성장률은 외부 기관·산업 리포트 출처([W01]·[R110-p5])로")
    head = main.split("\n## ", 1)[0]
    if len(re.findall(r"^■ ", head, re.M)) != 3:
        out.append("표지 체크포인트가 3줄이 아니다 — 제목 바로 아래 '■ '로 시작하는 개조식 3줄(회사·매출 구성 / 투자포인트 / 실적·밸류 위치)")
    for h, body in secs:
        if where.get("실적") is not None and h == secs[where["실적"]][0]:
            rows = [ln for ln in body.splitlines() if ln.startswith("|") and not re.match(r"^\|[\s:\-|]+\|$", ln)]
            if len(rows) > NOW_MAX_ROWS + 1:
                out.append(f"실적 절 표 {len(rows) - 1}줄({NOW_MAX_ROWS}줄 이하)")
        if where.get("향후 확인 사항") is not None and h == secs[where["향후 확인 사항"]][0]:
            tbl = [ln for ln in body.splitlines() if ln.startswith("|")]
            head = next((ln for ln in tbl if "날짜" in ln and "기본 가정" in ln), "")   # 앞에 다른 표(생산능력 등)가 와도 된다
            if not head:
                out.append("향후 확인 표 없음: | 날짜 | 이벤트 | 확인할 것 | 기본 가정 | 다르게 나오면 |")
            else:
                cols = [c.strip() for c in head.strip("|").split("|")]
                ci, di = next(i for i, c in enumerate(cols) if "기본 가정" in c), cols.index("날짜")
                for ln in tbl[tbl.index(head) + 2:]:
                    cells = [c.strip() for c in ln.strip("|").split("|")]
                    if len(cells) <= ci or not cells[ci]:
                        out.append(f"향후 확인 표 '기본 가정' 빈 칸 → {ln[:40]}")
                    d = re.sub(r"[./]", "-", cells[di]) if len(cells) > di else ""
                    if asof and re.match(r"20\d\d-\d\d", d) and d[:7] < asof[:7]:
                        out.append(f"향후 확인 표에 기준일 이전 날짜 → {cells[di]}")
    return out   # 부록 '확인이 필요한 질문'은 thesis_check.questions 한 곳


SIDE = re.compile(r"^>\s*측주\s*[:：]\s*(.*)$")   # build_pdf.py와 같은 문법 — PDF가 왼쪽 측주 열에 놓는다
SIDE_KINDS = ("투자포인트", "실적", "밸류에이션")
SIDE_MAX = 4


def strip_side(md):
    """'> 측주:' 줄을 뺀 본문(문단·숫자 검사용)."""
    return re.sub(r"(?m)^[ \t]*>\s*측주\s*[:：].*(?:\r?\n|$)", "", md)


def _side_block(text):
    """소제목 바로 아래(빈 줄은 건너뛴다) 이어지는 '> 측주:' 줄의 글 → [문장]"""
    block = []
    for ln in text.splitlines():
        if not ln.strip():
            continue
        m = SIDE.match(ln.strip())
        if not m:
            break
        block.append(m.group(1).strip())
    return block


def multiple_forms(md, N):
    """현재 PER·PBR을 자리수만 달리 적은 것(1.05배·1.1배) — 2026-12-07 피엠티 블라인드 패널 지적. 한 가지 표기로."""
    out = []
    for k, n in N.items():
        m = re.fullmatch(r"(per|pbr)@[\d-]+", k)
        if not m or n.get("v") is None:
            continue
        v = float(n["v"])
        forms = {f for f in {f"{v:.2f}", f"{v:.1f}"} if re.search(m.group(1).upper() + r"[^\n|]{0,15}?" + re.escape(f) + "배", md)}
        if len(forms) > 1:
            out.append(f"현재 {m.group(1).upper()}를 {sorted(forms)}배로 섞어 씀 — 하나로({{{{n:{k}}}}} 자리표시 권장)")
    return out


def voice(md):
    """2026-12-07 피엠티 블라인드 패널: '우리 추정'·'당사'를 섞어 쓰고 1인칭이 잦아 말투·양식 6/10(IR협의회 9). 자체 추정은 '자체 추정'으로, 1인칭(우리/당사)은 Valuation·결론에서 3문장 이하."""
    ss = _prose_sentences(md)
    we = r"우리(?:는|의|가| 추정| 기본| 판단)|당사(?![자국])"  # 당사자·당사국은 1인칭이 아니다
    n = sum(bool(re.search(we, x)) for x in ss)
    out = [f"1인칭 문장 {n}개(3개 이하) — '우리 추정'은 '자체 추정', 판단은 '동사는 ~'·'~로 판단된다'로"] if n > 3 else []
    prose = " ".join(ss)  # 부록 앞 서술만(부록의 증권사 인용 '당사는'은 빼고)
    if re.search(r"당사(?![자국])", prose) and re.search(r"우리(?:는| 추정)", prose):
        out.append("'당사'와 '우리'를 섞어 씀 — 하나로(자체 추정)")
    return out


SRC_LINE = re.compile(r"^\s*자료\s*[:：]")
# 코드가 표 아래 '자료:' 줄까지 붙여 주는 {{table:이름}} — facts_calc.tables()의 forecast·quarterly·model·financials, peers.py의 peers.md.
# estimate(estimate_tables.md)·brokers·brokers_summary(broker_views.md)는 자료 줄이 없어 본문에 직접 단다.
TABLE_SRC = {"forecast", "consensus", "consensus_detail", "target", "target_sens", "quarterly", "model", "financials", "peers", "is", "bs", "cf", "ratios", "segments_cost", "da_parts", "bridge", "sens", "model_pl", "model_cash", "nonop"}


def _src_hint(base, s):
    """고칠 줄을 그대로 보여 준다: 자체 도표는 charts/{id}.json의 src(charts.py·plan_charts.py가 적어 둔 것), 그 밖은 꼴."""
    import json
    m = re.search(r"\((charts/[\w]+)\.png\)", s)
    side = base / f"{m.group(1)}.json" if m else None
    src = json.loads(side.read_text(encoding="utf-8")).get("src", "") if side and side.exists() else ""
    if src:
        return f"'{src if SRC_LINE.match(src) else '자료: ' + src}' 한 줄"
    if (tm := re.fullmatch(r"\{\{table:(\w+)\}\}", s)) and tm.group(1) == "estimate":
        return "'자료: 자체 추정' 한 줄"
    return ("'자료: 원 출처, 인용처' 한 줄(원문 캡처 예: 자료: Omdia, 신한투자증권(2026-11-11) · 직접 모은 표: 자료: 고객사 발표, DART, 자체 정리"
            " · 자체 계산: 자료: DART, 자체 계산)")


def source_lines(base):
    """그림·표 아래 출처 줄(2026-12-08 덕산네오룩스: 그림 16개 아래 '자료:' 0개 — IR협의회는 모든 그림·표 아래
    '자료: Omdia, 한국IR협의회 기업리서치센터'를 단다). 그림 줄, 마크다운 표 마지막 줄, {{table:이름}} 줄 바로 아래 3줄 안에
    '자료:'로 시작하는 줄이 있어야 한다(TABLE_SRC는 코드가 붙인다). body/가 있으면 'body/파일:줄', 없으면 'report.md:줄'."""
    files = sorted((base / "body").glob("*.md")) or [base / "report.md"]
    out = []
    for f in files:
        if not f.exists():
            continue
        name = f"body/{f.name}" if f.parent.name == "body" else f.name
        lines = f.read_text(encoding="utf-8").splitlines()
        for i, ln in enumerate(lines):
            s = ln.strip()
            tm = re.fullmatch(r"\{\{table:(\w+)\}\}", s)
            tbl_end = s.startswith("|") and not (i + 1 < len(lines) and lines[i + 1].strip().startswith("|"))
            if not (s.startswith("![") or tbl_end or (tm and tm.group(1) not in TABLE_SRC)):
                continue
            if not any(SRC_LINE.match(x) for x in lines[i + 1:i + 4]):
                out.append(f"{'그림' if s.startswith('![') else '표'} 아래 '자료:' 줄 없음 — 바로 아래(3줄 안)에 "
                           f"{_src_hint(base, s)} → {name}:{i + 1} {s[:40]}")
    return out


IND_FIGS = 3
# IR협의회 산업현황 서술 길이: data/reports/*/·_pool의 IR협의회 txt 41편을 '기업개요'~'산업현황' 쪽 머리글 사이,
# 한글 15자 이상 줄만 세어 대략 쟀다(2026-12-08) — 중앙값 약 4,400자, 하위 25% 약 3,900자, 덕산네오룩스(2026-03) 3,100자.
# 텍스트 추출 잡음(쪽 경계·도표 글자)이 있어 하위 25%보다 조금 낮게 둔다.
IND_MIN = 3500
MARKET = re.compile(r"시장\s?규모[^\n]{0,60}\d|(?:CAGR|연평균|성장률)[^\n]{0,40}\d")
# 산업현황 유형(2026-12-08 IR협의회 18편 정독): 시장 규모·CAGR을 아예 안 쓴 편이 4편(HPSP·원익IPS·신흥에스이씨·아가방)이다.
# 수요 단위(thesis.md '## 돈 버는 방식')에 따라 산업 절이 증명하는 것이 다르다 — 유형마다 필수 재료를 다르게 본다.
# 공급 제약형(같은 날 IR 검증 D·E): 그린광학 저마늄(생산국 집중·수출 통제·가격), 싸이닉 8인치(가동률·CAPA 감소·가격 인상) — 수급형 포함.
IND_KINDS = ("시장 확장형", "채택 변수형", "고객 연동형", "통계 대체형", "공급 제약형")
IND_MIN_OTHER = 2500  # 시장 확장형 밖 유형: 원익IPS 약 3.1천·시공테크 2.6천·선익 2.3천 자 — 시장 숫자 대신 원리·고객 표가 분량을 채운다
ADOPT = re.compile(r"(?:채택|적용|고객|공정|탑재|침투|세대|단수|노드)[^\n]{0,40}\d")
# 고객이 익명이면 고객 소재국 정책·현지화 진척, 동종 상장사 실적으로 대신한다(검증 F 하나기술 인도 PLI)
CUSTOMER = re.compile(r"(?:CAPEX|캐파|CAPA|설비투자|투자 계획|가동 계획|생산 계획|생산능력|판매량|증설|투자액|신규 라인|라인 전환|공정 전환"
                      r"|정책|PLI|현지화|동종)[^\n]{0,60}\d")
STATS = re.compile(r"관세청|KOSIS|국가데이터처|통계청|협회|HS\s?\d|IFPI|Pollstar|무역통계|수출입")
SUPPLY = re.compile(r"(?:가동률|CAPA|캐파|생산능력|수출 ?통제|수출량|생산국|점유|가격|판가)[^\n]{0,40}\d")


def industry_kind(base):
    """thesis.md '- 산업 유형:' 줄의 유형들(쓴 순서). 유형은 소절마다 다를 수 있다(그린광학 시장 확장형 + 공급 제약형). 없으면 None → 시장 확장형 기준."""
    f = base / "thesis.md"
    m = re.search(r"산업 유형\s*[:：]([^\n]*)", f.read_text(encoding="utf-8-sig")) if f.exists() else None
    ks = sorted((k for k in IND_KINDS if m and k in m.group(1)), key=lambda k: m.group(1).index(k))
    return tuple(ks) or None


def industry_depth(md, kind=None):
    """산업현황 깊이(2026-12-08 덕산네오룩스: 그림 1장·3천 자로 IR협의회보다 얕았다). 유형별로 막는 것(절이 없으면 structure가 막는다):
    시장 확장형(기본) — 그림 3장·시장 규모·성장률 숫자·서술 IND_MIN자 / 채택 변수형 — 그림·표 2개·채택 변수 숫자(채택 고객·공정·탑재량)
    / 고객 연동형 — 그림·표 2개·고객 투자·생산 계획 숫자 / 통계 대체형 — 그림 3장·공공·협회 통계 출처 / 공급 제약형 — 그림·표 2개·
    생산국·가동률·CAPA·가격 숫자. 시장 확장형 밖은 서술 IND_MIN_OTHER자. kind는 유형 하나 또는 여럿(소절마다 다르면 유형마다 재료를 본다)."""
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    sec = next((b for h, b in _sections(main) if re.search(KINDS[1][1], h)), None)
    if sec is None:
        return []
    ks = [k for k in ((kind,) if isinstance(kind, str) else kind or ()) if k in IND_KINDS] or ["시장 확장형"]
    tag = f"[{'+'.join(ks)}{'' if kind else ' — thesis.md 산업 유형 없음, 기본값'}]"
    out = []
    figs = len(re.findall(r"!\[", sec))
    tables = len(re.findall(r"^\|[\s:|-]*-{3}[\s:|-]*$", sec, re.M)) + len(re.findall(r"\{\{table:", sec))
    if {"시장 확장형", "통계 대체형"} & set(ks):
        if figs < IND_FIGS:
            out.append(f"{tag} 산업현황 그림 {figs}장({IND_FIGS}장 이상) — 시장 규모·출하 전망·점유율·밸류체인 그림(원 출처 도표, 통계 대체형은 통계 시계열)")
    elif figs + tables < 2:
        out.append(f"{tag} 산업현황 그림·표 {figs + tables}개(2개 이상) — 원리 도식·방식 비교표(채택 변수형), 고객 투자·캐파 표(고객 연동형), "
                   "가격 선·생산국 비중·가동률 표(공급 제약형)")
    if "시장 확장형" in ks and not MARKET.search(sec):
        out.append(f"{tag} 산업현황에 시장 규모·성장률 숫자가 없다 — '시장 규모는 2026년 357억달러(−7.9%)', '연평균 6.4% 성장' 같은 문단이나 표(조사기관 출처와 함께)")
    if "채택 변수형" in ks and not ADOPT.search(sec):
        out.append(f"{tag} 산업현황에 채택 변수 숫자가 없다 — 수요 단위의 항(채택 고객 수·적용 공정 수·세대·대당 탑재량)이 어떻게 움직이나를 숫자로")
    if "고객 연동형" in ks and not CUSTOMER.search(sec):
        out.append(f"{tag} 산업현황에 고객 투자·생산 계획 숫자가 없다 — 고객사 CAPEX·캐파·신규 라인·공정 전환 일정(고객 발표 출처), "
                   "고객이 익명이면 고객 소재국 정책·현지화 진척 또는 동종 상장사 실적")
    if "통계 대체형" in ks and not STATS.search(sec):
        out.append(f"{tag} 산업현황에 공공·협회 통계 출처가 없다 — 관세청 HS 수출입·KOSIS·국가데이터처·협회 연례 통계")
    if "공급 제약형" in ks and not SUPPLY.search(sec):
        out.append(f"{tag} 산업현황에 공급 제약 숫자가 없다 — 생산국 집중도·수출 통제·수출량·가격 시계열 또는 가동률·CAPA 증감·가격 인상률(원 출처와 함께)")
    n = sum(len(p) for p in re.split(r"\n\s*\n", sec) if _plain(p) and not SRC_LINE.match(p) and not p.strip().startswith("주"))
    need = IND_MIN if "시장 확장형" in ks else IND_MIN_OTHER
    if n < need:
        out.append(f"{tag} 산업현황 서술 {n:,}자({need:,}자 이상, IR협의회 중앙값 약 4,400자) — 수요 구조·역풍·원리·경쟁·동사로 넘기는 문장 중 빠진 것이 있는지 본다(다 있으면 그대로 둔다)")
    return out


STRONG_EV = re.compile(r"(?:수주잔고|공급계약|단일판매|수주 공시)[^\n.]{0,40}\d")


def evidence_placement(md):
    """증거 배치(경고, 2026-12-08 IR 검증 E 케이지에이: 수주 공시·잔고 250억이 실적 절에만 있고 포인트 증거는 MOU·LOI였다).
    실적 절에 수주잔고·공급계약 숫자가 있는데 투자포인트 절에는 그런 증거가 한 번도 없으면 경고 — 가장 강한 증거는 포인트·측주로 올린다."""
    am = APPX.search(md)
    secs = _sections(md[:am.start()] if am else md)
    pt = "".join(b for h, b in secs if re.search(KINDS[2][1], h))
    now = "".join(b for h, b in secs if re.search(KINDS[3][1], h) and not re.search(KINDS[2][1], h))
    if pt and (m := STRONG_EV.search(now)) and not re.search(r"수주잔고|공급계약|단일판매|수주", pt):
        return [f"실적 절의 증거({m.group(0)[:30]}…)가 투자포인트 증거보다 강하다 — 수주잔고·공급계약은 해당 포인트 본문·측주로 올린다"]
    return []


POINT_NEG = re.compile(r"(?<![가-힣])가(?:를|르는)|묶(?!음)|상한|(?<![가-힣])거리|부담|우려|둔화|리스크|할인(?!점)|제약(?!사|회사|업|\s?바이오)|지연(?!\s?시간)|압박|희석|약화|역풍|훼손|불확실")


def point_headings(md):
    """투자포인트 성격(경고, 2026-12-08 덕산네오룩스: '단가 인하가 가를', '인도 지연이 묶고 설비가 상한을', '소수주주 몫 사이의 거리').
    '## 투자포인트'의 ### 소제목이 하락·제약형 표현이면 경고한다."""
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    out = []
    for h, b in _sections(main):
        if not re.search(KINDS[2][1], h):
            continue
        for sub in re.findall(r"^### (.+)$", b, re.M):
            ws = sorted({m.group(0) for m in POINT_NEG.finditer(sub)})
            if ws:
                out.append(f"투자포인트 소제목이 하락·제약형({', '.join(ws)}) — 투자포인트는 이익이 늘 동력(제품·고객·원리→숫자→확인 시점), "
                           f"하락 요인은 리스크·Valuation으로 → {sub.strip()}")
    return out


POINTS_MIN, POINTS_MAX = 2, 3


def _thesis_points(th):
    m = re.search(r"^## 투자포인트(?! 후보)[^\n]*\n(.*?)(?=^## |\Z)", th or "", re.M | re.S)
    return [w.strip() for w in re.findall(r"^### (.+)$", m.group(1), re.M)] if m else []


def point_count(th):
    """thesis.md '## 투자포인트' ### 2~3개(투자포인트 개수 검사는 이 파일 한 곳 — thesis_check --plan도 이것을 부른다)."""
    n = len(_thesis_points(th))
    return [] if not n or POINTS_MIN <= n <= POINTS_MAX else [f"thesis.md: '## 투자포인트' ### {n}개 — {POINTS_MIN}~{POINTS_MAX}개"]


def thesis_points(md, base):
    """본문 투자포인트 = thesis.md '## 투자포인트'(2026-12-08 덕산네오룩스: 논지 대신 쟁점 목록을 옮겨 4개를 쓰고 핵심 동력이 빠졌다).
    thesis ### 2~3개(point_count), 본문 '## 투자포인트'의 ### 수 = thesis 수, 자리마다 제목 짝 — outline.md 대응 줄
    '- 포인트 n: 본문 제목 ↔ thesis 제목'이 있으면 그 짝, 없으면 핵심 낱말 겹침.
    thesis에 ### 포인트가 없으면 본문 투자포인트 절에 ### 2개 이상(옛 structure 검사)."""
    f = base / "thesis.md"
    th = f.read_text(encoding="utf-8-sig") if f.exists() else ""
    want = _thesis_points(th)
    am = APPX.search(md)
    secs = [(h, b) for h, b in _sections(md[:am.start()] if am else md) if re.search(KINDS[2][1], h)]
    got = [s for h, b in secs for s in re.findall(r"^### (.+)$", b, re.M)]
    if not want:
        n = sum(max(1, len(re.findall(r"^### ", b, re.M))) for h, b in secs)
        return [] if not secs or n >= POINTS_MIN else [
            f"투자포인트가 {POINTS_MIN}개 이상 없다 — '## 투자포인트' 아래 '### 결론형 명사구'(번호 없이)로 {POINTS_MIN}~{POINTS_MAX}개, thesis.md '## 투자포인트'의 ### 그대로"]
    out = point_count(th)
    # 포인트를 바꾸는 절차는 검수 전과 뒤가 다르다(2차 감사)
    fix = ("thesis.md를 먼저 고치고 factcheck_rp(바뀐 절만)·센터장 '## 재리뷰'를 받는다(SKILL 8단계)" if any(base.glob("factcheck*.md")) else
           "검수 전이면 thesis.md를 먼저 고치고 thesis_check --plan, 숫자·계획이 바뀌면 research.py --numbers를 다시 돌린다(SKILL 7단계)")
    if len(got) != len(want):
        out.append(f"본문 투자포인트 ### {len(got)}개 ≠ thesis.md '## 투자포인트' {len(want)}개 — 본문은 thesis 포인트를 순서 그대로 쓴다"
                   f"({' / '.join(want)}). 포인트를 바꾸려면 {fix}")
        return out
    # 소제목만 바꾼 우회를 막는다(2026-12-08 실행 전 감사). outline.md에 '- 포인트 n: 본문 제목 ↔ thesis 제목' 대응 줄이 있으면 그 대응을 본다
    # (2차 감사: 쉬운 말로 바꾼 제목이 낱말 겹침에 걸렸다). 대응 줄이 없는 자리만 핵심 낱말 겹침으로 판정한다
    of = base / "outline.md"
    pairs = {int(n): (b.strip(), t.strip()) for n, b, t in
             re.findall(r"^\s*[-*]\s*포인트\s*(\d+)\s*[:：]\s*(.+?)\s*↔\s*(.+?)\s*$", of.read_text(encoding="utf-8-sig"), re.M)} if of.exists() else {}
    for i, (b, t) in enumerate(zip(got, want), 1):
        if i in pairs:
            pb, pt = pairs[i]
            if pt != t:
                out.append(f"outline.md 포인트 {i} 대응 줄의 thesis 제목 '{pt}'이 thesis.md 투자포인트 {i} '{t}'와 다르다 — 대응 줄을 thesis 제목 그대로, 포인트를 바꾸려면 {fix}")
            elif pb != b.strip():
                out.append(f"본문 투자포인트 {i} '{b.strip()}'이 outline.md 포인트 {i} 대응 줄의 본문 제목 '{pb}'과 다르다 — 둘 중 하나를 맞춘다")
        elif b.strip() != t and not (_toks(b) - _GENERIC) & (_toks(t) - _GENERIC):
            out.append(f"본문 투자포인트 {i} '{b.strip()}'이 thesis.md 투자포인트 {i} '{t}'와 핵심 낱말이 겹치지 않는다 — 쉬운 말로 바꾼 제목이면 "
                       f"outline.md에 '- 포인트 {i}: {b.strip()} ↔ {t}' 대응 줄, 포인트를 바꾸려면 {fix}")
    return out


_GENERIC = {"매출", "확대", "성장", "증가", "이익", "실적", "수요", "효과", "기대", "본격", "회복", "개선", "신규", "동력", "수혜"}


SUPER = re.compile(r"최대급|최고급|(?:국내|업계|세계|글로벌)\s?(?:최대|최고|최초)|유일|독보적|압도적|거듭|반복적으로|번번이|(?<![가-힣])늘(?=\s(?!수\s|것|거|듯|만큼|때|경우|가능))")  # '늘 수 있다'·'늘 것'은 동사 '늘다'
CITE = re.compile(TAG.pattern + r"|\([^()\n]{1,40},\s*(?:20\d\d|\d{1,2}\s?월|\d{1,2}/\d{1,2})[^()\n]*\)")   # 출처 꼬리표 또는 (매체, 날짜)
SAYS = re.compile(r"에 따르면|밝혔다|밝히고 있다|발표했다|(?:본다|보고 있다|전망했다|전망한다|추정한다|추정했다)\s*\.?$|판단된다|추정된다|전망이다")   # 앞 4절의 말투 출처


def unsourced_superlatives(md):
    """원문에 없는 수식어(경고, 2026-12-08 덕산네오룩스 '국내 최대', '거듭'): 최상급·반복·과장 수식어가 든 본문 문장(부록 앞)에
    출처 꼬리표([R..]/[I..]/[D..]/[W..]) 또는 '(매체, 날짜)'가 없으면 경고한다.
    앞 4절은 '~에 따르면'·'○○증권은 ~로 본다'·'회사는 ~라고 밝혔다'·'~로 판단된다' 말투도 출처로 본다(2026-12-21 SNT 패널: 꼬리표가 작업 기록처럼 읽힘)."""
    out = []
    for is_front, text in zip((True, False), _split4(md)):
        for p in re.split(r"\n\s*\n", text):
            if not (_plain(p) or p.strip().startswith(("- ", "* "))):
                continue
            for s in re.split(r"(?<=\.)\s+", p.strip()):
                m = SUPER.search(s)
                if m and not CITE.search(s) and not (is_front and SAYS.search(s)):
                    out.append(f"출처 없는 수식어 '{m.group(0).strip()}' — 원문 표현이면 출처 꼬리표 또는 (매체, 날짜), 아니면 지운다 → {s.strip()[:60]}")
    return out


def sidenotes(md):
    """측주(2026-12-07 피엠티 블라인드 비교 — IR협의회는 소제목 옆 측주 2~4줄로 요점을 먼저 준다).
    막는 것: ① 투자포인트·실적·Valuation 절의 ### 소절(### 없는 절은 ## 자체)에 소제목 바로 아래 측주가 없음
    ② 측주 블록 4줄 초과(본문 어디서든) ③ 글 없는 측주 줄. 다른 절은 측주가 없어도 된다."""
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    pats = [p for n, p in KINDS if n in SIDE_KINDS]
    out = []
    for h, body in _sections(main):
        topic = h.split(" : ")[0]
        if not any(re.search(p, topic) for p in pats) or re.search(KINDS[4][1], topic):  # 증권사 시각의 '컨센서스·실적'은 아님
            continue
        subs = re.split(r"^### ", body, flags=re.M)
        units = [(s.split("\n", 1)[0], s.split("\n", 1)[1] if "\n" in s else "") for s in subs[1:]] or [(h, body)]
        for uh, ub in units:
            if not _side_block(ub):
                out.append(f"측주 없음 — 소제목 바로 아래 '> 측주: 요점' 1~4줄(개조식 명사형, 숫자 포함) → {uh.strip()}")
    block, runs = [], []
    for ln in main.splitlines() + [""]:
        m = SIDE.match(ln.strip())
        if m:
            block.append(m.group(1).strip())
        elif ln.strip():
            if block:
                runs.append(block)
            block = []
    for b in runs:
        if len(b) > SIDE_MAX:
            out.append(f"측주 {len(b)}줄({SIDE_MAX}줄 이하) — 문단의 결론만 명사형으로 → {b[0][:30]}")
        if any(not x for x in b):
            out.append("빈 측주 줄('> 측주:' 뒤에 글이 없다)")
    return out


def headings(md):
    """소제목은 결론형 명사구(IR협의회: '수율 개선이 결정할 수익성 회복', '2026F PER 12.3배') — '~다'·'?'로 끝나는 문장은 막는다.
    콜론 꼴('주제 : 사실')은 더 요구하지 않는다(2026-12-07). 숫자는 넣어도 된다."""
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    return [f"소제목이 문장이다 — 결론형 명사구로('~다' 대신 '~ 회복', '~ 확대 전망') → {ln}"
            for ln in main.splitlines()
            if ln.startswith(("## ", "### ")) and not any(e in ln for e in EXEMPT_H) and re.search(r"(다\.?|\?)\s*$", ln)]


EXPLAIN = {"턴키": r"턴키", "온기": r"(?<![가-힣])온기", "건설중인자산": r"건설중인자산", "법인세수익": r"법인세수익",
           "이연법인세": r"이연법인세", "비지배": r"비지배", "지분법": r"지분법", "SOTP": r"(?<![A-Za-z])SOTP(?![A-Za-z])",
           "리레이팅": r"리레이팅"}
GLOSS = re.compile(r"^[^.。\n]{0,12}[(（—–]")  # 처음 쓴 뒤 12자 안에 괄호·줄표 풀이


def readability(md):
    """경고: 가독성(2026-12-02 독자 패널: 두산테스나 가독성 6/10 대 산일전기 9/10 — 숫자 몰린 문단·풀지 않은 용어·사실 두 개를 붙인 소제목).
    2026-12-19 실패에서 내림 — 이유를 길게 푼 문단이 개수 상한에 막혔다(현대로템 새 글 10곳).
    ① 서술 문단 숫자 12개 초과 ② 숫자 6개 초과 문단이 30% 초과. 어려운 말 괄호 풀이는 glossary(경고).
    (소제목 콜론 뒤 22자·숫자·쉼표·회계 말 검사는 2026-12-07 IR협의회 양식 전환으로 없앴다 — 소제목은 headings가 본다)"""
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    out = []
    blocks = [p.strip() for p in re.split(r"\n\s*\n", main) if p.strip()]
    paras = [p for p in blocks if (_plain(p) or p.startswith(("**", "- ", "* "))) and len(p) > 60 and not re.match(r"\*\*[^\n]*\*\*\n\|", p)]  # 제목 붙은 표는 표다 · 굵은 글씨·글머리표 목록도 센다(목록으로 숫자를 나열해 피하지 않게)
    cnt = [len(nums(p)) for p in paras]
    out += [f"숫자가 몰린 문단({n}개, 12개 이하) — 결론 숫자 1~2개와 근거 한 줄만 남기고 나머지는 표·부록으로 → {p.strip()[:45]}…"
            for p, n in zip(paras, cnt) if n > 12]  # IR협의회 본문은 숫자가 더 많다(2026-12-07 완화: 9 → 12, 15% → 30%)
    if paras and sum(n > 6 for n in cnt) / len(paras) > 0.30:
        out.append(f"숫자 6개 넘는 문단이 {sum(n > 6 for n in cnt)}/{len(paras)}개(30% 이하) — 설명에 꼭 필요한 숫자만 남기고 나머지는 표로")
    return out


def glossary(md):
    """경고: 어려운 말(EXPLAIN)을 처음 쓸 때 12자 안에 괄호·줄표 풀이 없음."""
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    out = []
    text = "\n".join(ln for ln in main.splitlines() if not ln.startswith(("#", "!", "|")))  # 소제목·그림·표 줄 말고(코드가 만든 표에는 풀이를 달 수 없다), 문단·목록에서 처음 나온 곳
    for w, pat in EXPLAIN.items():
        m = re.search(pat, text)
        if m and not GLOSS.match(text[m.end():]) and text[max(0, m.start() - 1)] not in "(（":
            i = m.start()
            out.append(f"'{w}'를 처음 쓸 때 괄호 풀이 없음 — 예: {w}(…를 뜻한다) → …{text[max(0, i - 20):i + len(w) + 10]}…".replace("\n", " "))
    return out

_S = r"(?:[^.\n]|\.(?=\d))*"   # 한 문장 안(25.3배의 소수점은 문장 끝이 아니다)
VERDICT = re.compile(rf"(현재가|주가|시가총액|지금 가격){_S}(?:우리|자체)\s?(기본|판단|추정|계산|가치)|(?:우리|자체)\s?(기본|판단|추정|계산|가치){_S}(현재가|주가|시가총액|지금 가격)")  # 1인칭 통일: '자체 추정'(voice 검사와 충돌하지 않게)
WHEN = re.compile(r"\d{1,2}월|[1-4]\s?분기|[1-4]Q|20\d\d년|상반기|하반기|연말|연초")
PARA_MAX, BROKER_MAX = 450, 600


def layout(md):
    """구성 관문(2026-12-03 시니어 리뷰 4편 공통: 결론이 판정으로 닫히지 않음, '증권사 시각'이 서술로 김, 긴 문단, 부록 비대).
    막는 것: ② 증권사 시각 절 서술 600자 초과 ④ 부록 서술이 본문 서술보다 김(부록은 표 위주).
    ① 요약 판정 문장·확인 시점은 summary_verdict, ③ 긴 문단·긴 본문은 length(경고)."""
    am = APPX.search(md)
    main, appx = (md[:am.start()], md[am.start():]) if am else (md, "")
    plain = lambda s: [TAG.sub("", b.strip()) for b in re.split(r"\n\s*\n", s)
                       if _plain(b) and not b.strip().startswith("자료") and not re.match(r"\d+[.)]\s", b.strip())]   # 번호 목록(리스크·IR 질문)은 문단이 아니다
    out = []
    sec = next((s for s in re.split(r"\n(?=## )", main) if s.startswith("## ") and re.search(dict(KINDS)["증권사 시각"], s.splitlines()[0].split(" : ")[0])), "")   # 소제목 주제가 증권사 시각인 절(실적 절의 '컨센서스 하회'는 아님)
    if (n := sum(len(p) for p in plain(sec))) > BROKER_MAX:
        out.append(f"증권사 시각 절 서술 {n}자({BROKER_MAX}자 이하) — 표 1개 + 2~3문장(목표가 범위·공통·갈림), 증권사별 설명은 부록 표로")
    a, m = sum(map(len, plain(appx))), sum(map(len, plain(main)))
    if a > m:
        out.append(f"부록 서술 {a:,}자가 본문 서술 {m:,}자보다 길다 — 부록은 표 위주(표는 세지 않는다) — 산식·근거는 표로, 설명은 표마다 한두 줄, 작성 과정 서술은 deep/ 노트로")
    return out


def length(md):
    """경고: 긴 문단(출처 태그 제외)·긴 본문. 2026-12-19 실패에서 내림 — IR협의회 23편 정독에서 좋은 대목은 이유 하나를 길게 잇는데,
    막아 두면 작성자가 설명을 압축해 사실만 나열한다. 되풀이를 찾는 신호로만 쓴다."""
    am = APPX.search(md)
    paras = [TAG.sub("", b.strip()) for b in re.split(r"\n\s*\n", md[:am.start()] if am else md)
             if _plain(b) and not b.strip().startswith("자료") and not re.match(r"\d+[.)]\s", b.strip())]
    out = [f"긴 문단({len(p)}자) — 두 이야기가 섞였으면 나눈다. 이유 하나를 잇느라 긴 것은 그대로 둔다 → {p[:40]}…" for p in paras if len(p) > PARA_MAX]
    if (n := sum(map(len, paras))) > BODY_MAX:
        out.append(f"본문(부록 앞) 서술 {n:,}자(보통 2만~2.5만 자) — 되풀이한 설명이 있는지 본다. 이해에 필요한 설명은 줄이지 않는다")
    return out


def summary_verdict(md):
    """요약(제목~첫 소제목, 그리고 '## 요약' 절이 있으면 그 절)에 현재가 판정 문장·판정이 바뀔 확인 시점이 없음(layout ①에서 옮김).
    3차 감사: 01_요약.md가 '## 요약'으로 시작하면 요약을 비어 있다고 봤다 — 그 절도 요약으로 읽는다(쓰는 규칙은 소제목 없이 시작)."""
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    src = main.split("\n## ", 1)[0].split("\n", 1)[-1]
    if m := re.search(r"^## 요약[^\n]*\n(.*?)(?=^## |\Z)", main, re.M | re.S):
        src += "\n\n" + m.group(1)
    summ = "\n\n".join(p for p in re.split(r"\n\s*\n", src)
                       if _plain(p) or p.strip().startswith("**"))  # 표·그림 말고 서술만(IR 요약의 굵은 소제목 단락도 서술)
    out = []
    if not VERDICT.search(summ):
        out.append("요약에 판정 문장이 없다 — '현재가는 ~을 반영한다 / 자체 추정보다 높다·낮다' 한 문장(매수·매도 의견은 쓰지 않는다)")
    if not WHEN.search(summ):
        out.append("요약에 판정이 바뀔 확인 시점이 없다 — 예: '2월 4분기 실적에서 ~가 확인되면'")
    return out


def jargon(md):
    """본문(부록 앞)에 설명 없이 쓴 회계 용어 — 경고."""
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    return [f"회계 용어 '{w}' 본문 사용 — 사업 언어로 풀거나 같은 문장에서 설명" for w in JARGON if w in main]


def _big_segments(base):
    """analyst_primary.md '## 사업 구성'에서 매출 비중 20% 넘는 부문을 가리키는 낱말 — 부문 이름('|' 앞), 그 첫 낱말, 키워드
    (3차 감사: '화학소재 사업'처럼 이름이 길면 카드 줄의 '화학소재 매출'이 안 걸렸다)."""
    from sources import SEG_LINE
    f = base / "deep" / "analyst_primary.md"
    if not f.exists():
        return []
    out = []
    for m in SEG_LINE.finditer(f.read_text(encoding="utf-8-sig")):
        if float(m.group(2)) > 20:
            out += [m.group(1), m.group(1).split()[0], *m.group(3).replace(",", " ").replace("·", " ").split()]
    return list(dict.fromkeys(w for w in out if w))


OFFICIAL = re.compile(r"\[[DSI]\d{2,4}|회사 발표|공시")   # 공시(D·S)·회사 IR(I)·'회사 발표'·'공시' 출처 줄 — 증권사 추정(R만)은 아니다


def core_notes(base, md, hard=None):
    """정독 노트에서 [핵심]으로 표시한 줄의 숫자가 본문에 하나도 없으면 빠뜨린 것이다.
    hard=True: 실패 몫만 — 공시·회사 발표 출처(OFFICIAL) 줄 중 K8(회사가 밝힌 계획) 카드의 [핵심], 20% 넘는 부문(이름·첫 낱말·키워드) + '매출'
    + 억·조 금액이 든 [핵심](2026-12-07 사례: 착공 일정·부문 매출 금액이 본문에서 빠졌다). 증권사 추정(R 출처만)·K6 증권사 카드는 경고
    (3차 감사 — 증권사 추정치를 본문에 꼭 쓰라고 막았다). hard=False: 나머지(경고). None: 전부."""
    import json
    flat = md.replace(",", "")
    out = []
    tech = base / "tech.json"
    asof = json.loads(tech.read_text(encoding="utf-8")).get("기준일", "") if tech.exists() else ""
    im = base / "deep" / "issue_map.md"  # 카드 방식: [핵심]은 카드 쓰는 사람이 붙이고 issue_map.md에 모인다(--final — RA 카드·중간 파일은 겹치니 보지 않는다)
    # 직접 정독 카드 파일은 함께 본다 — '## 회사 뼈대'·'## 깔때기 재료' 같은 카드 밖 절의 [핵심]은 issue_map에 모이지 않는다(2026-12-08 실행 전 감사)
    direct = [base / "deep" / n for n in ("cards_analyst.md", "cards_dart.md")] + sorted((base / "deep").glob("cards_industry*.md"))   # 산업은 편마다 한 파일
    seen = set()
    segs = _big_segments(base)
    for f in ([im, *direct] if im.exists() else sorted((base / "deep").glob("*.md"))):
        if not f.exists():
            continue
        k = ""
        for ln in f.read_text(encoding="utf-8").splitlines():
            if ln.startswith("#"):
                m = re.match(r"#+\s*\[?(K\d+)\b", ln)   # 지금 쟁점 — '## K8 …'·'### [K8] …', 다른 ## 절에서 끊긴다
                k = m.group(1) if m else ("" if ln.startswith("## ") else k)
            if "[핵심]" not in ln or "[제외" in ln or ln.strip() in seen:  # [제외: 사유] 표시 줄은 본문에 안 써도 된다(다른 종목·범위 밖)
                continue
            is_hard = k != "K6" and OFFICIAL.search(ln) and (
                k == "K8" or ("매출" in ln and re.search(r"\d\s*(?:억|조)", ln) and any(g in ln for g in segs)))
            if hard is not None and bool(is_hard) != hard:
                continue
            seen.add(ln.strip())
            body = re.sub(r"\[[^\]]*\]|\b\d[QH]\d{2}\b|\b20\d\d[-./]\d{1,2}([-./]\d{1,2})?|\b[1-4]Q\b", " ", ln)  # 출처 ID·분기·날짜는 숫자로 보지 않는다
            nums = [n.replace(",", "") for n in re.findall(r"(\d[\d,]*\.?\d*)\s*(?:억|조|%|원|배|만|명|개|편|건|bp)", body)]
            nums = [n for n in nums if len(n) >= 2 and not re.fullmatch(r"20\d\d", n)]  # 단위가 붙은 두 자리 이상 숫자만, 연도는 뺀다
            if nums and not any(n in flat for n in nums):
                out.append(f"[핵심] 노트를 본문에 안 씀 → {f.name}: {ln.strip()[:70]}")
            elif not nums and re.search(r"계획|예정|목표|착공|가동|양산|완공|증설|출시", ln):  # 숫자 없이 날짜만 있는 계획 줄('2027년 2월 착공') — 그 연·월이 본문에 있어야 한다(2026-12-07 피엠티)
                ym = lambda s: {(y, int(mo)) for y, mo, _ in DATE.findall(s)}  # noqa: E731
                want = {d for d in ym(re.sub(r"\[[^\]]*\]", " ", ln)) if f"{d[0]}-{d[1]:02d}" >= asof[:7]}  # 이미 지난 날짜(이사회 결의일 등)는 보지 않는다
                if want and not want & ym(md):
                    out.append(f"[핵심] 노트(일정)를 본문에 안 씀 → {f.name}: {ln.strip()[:70]}")
    return out


# 회사 발표 대조(2026-12-07 피엠티: 대표 인터뷰의 '2027년 2월 신공장 착공'을 모아 놓고 본문엔 "완공 시점은 공시되지 않아"라고 썼다)
PLAN_FAM = [("착공", "완공", "준공", "가동", "증설", "확충", "신공장", "공장", "생산라인", "설비", "생산능력", "CAPA"),
            ("양산", "출시", "개발", "퀄", "인증", "신제품", "신사업", "진출"), ("목표", "가이던스")]
DENY = re.compile(r"[^.\n]*(공시되지 않|공개되지 않|확인되지 않|밝히지 않|알려지지 않)[^.\n]*")
_STOP = {"사실", "회사", "발표", "보도", "회사가", "회사는", "밝힌", "계획", "있다", "없다", "있는", "우리", "기준", "이후", "이전", "올해", "내년", "억원", "조원", "만원", "백만원"}


def _toks(s):
    return {re.sub(r"(으로|에서|을|를|이|가|은|는|의|에|와|과|도|로|용)$", "", w) for w in re.findall(r"[A-Za-z]{2,}|[가-힣]{2,}", s)} - _STOP


def company_claims(base, md):
    """issue_map.md의 '회사 발표' 줄([제외: 사유] 줄은 뺀다)을 본문과 대조한다 — 막는다.
    ② 본문 '공시되지 않·공개되지 않·확인되지 않' 문장이 회사 발표 줄과 같은 계획 주제(계획 낱말 묶음 PLAN_FAM — 착공·증설 / 양산·개발 / 목표)면 실패.
       일반 낱말 겹침은 보지 않는다(삼성SDI '셀 단가는 공시되지 않는다'가 제품 소개 줄과 겹쳐 오탐).
       같은 문장에 '회사 … 밝힌·발표·계획'이 함께 있으면(발표는 적고 나머지가 없다는 뜻) 통과, checked_negatives.txt에 적은 문장도 통과.
    ③ 날짜(연·월)가 든 회사 발표 줄의 숫자(단위 붙은 것)·날짜가 본문(표 포함)에 없으면 실패. 우연히 같은 숫자를 피하려고
       본문의 그 값 앞뒤 30자 안에 같은 계획 낱말 묶음이나 줄의 낱말이 있어야 쓴 것으로 본다."""
    im = base / "deep" / "issue_map.md"
    if not im.exists():
        return []
    ok_f = base / "checked_negatives.txt"
    checked = [ln.split("|")[0].strip() for ln in ok_f.read_text(encoding="utf-8").splitlines() if ln.strip()] if ok_f.exists() else []
    claims, title = [], ""
    for ln in im.read_text(encoding="utf-8").splitlines():
        if ln.startswith("#"):
            title = ln
        elif "회사 발표" in ln and "[제외" not in ln:
            text = re.sub(r"\[[^\]]*\]|\([^)]*회사 발표[^)]*\)", " ", ln)  # 출처 꼬리표·'(회사 발표, 매체 날짜)'의 보도일은 내용이 아니다
            fams = [f for f in PLAN_FAM if any(w in text + title for w in f)]
            claims.append((ln.strip(), text, fams, _toks(text + " " + title) - {w for f in PLAN_FAM for w in f}))
    out, front = [], _split4(md)[0]
    for m in DENY.finditer(md):
        s = m.group(0).strip()
        if s.startswith("|") or any(c and c in s for c in checked) or re.search(r"회사[^.\n]{0,20}(밝힌|밝혔|발표|계획)", s):
            continue
        ex = "'회사는 ~할 계획이라고 밝혔다'" if s in front else "'회사는 ~할 계획이다(매체, 날짜)'"   # 앞 4절은 꼬리표 없이 말투로(writing_rules 7절)
        for full, _, fams, toks in claims:
            if any(any(w in s for w in f) for f in fams):
                out.append(f"회사 발표가 있는 주제를 '{m.group(1)}…'로 씀 — {ex}로 쓰고 판단을 붙인다 → {s[:50]} / 근거: {full[:60]}")
                break
    flat = md.replace(",", "")
    near = lambda i, j, fams, toks: any(w in flat[max(0, i - 30):j + 30] for f in fams for w in f) or any(t in flat[max(0, i - 30):j + 30] for t in toks)  # noqa: E731
    for full, text, fams, toks in claims:
        dates = {(y, int(mo)) for y, mo, _ in DATE.findall(text)}
        if not dates:
            continue
        vals = [n.replace(",", "") for n in re.findall(r"(\d[\d,]*\.?\d*)\s*(?:억|조|%|원|배|만|명|개|장|bp)", re.sub(DATE, " ", text))]
        hit = any(near(d.start(), d.end(), fams, toks) for d in DATE.finditer(flat) if (d.group(1), int(d.group(2))) in dates)
        hit = hit or any(near(v.start(), v.end(), fams, toks) for n in vals if len(n) >= 2
                         for v in re.finditer(rf"(?<![\d.]){re.escape(n)}(?![\d.])", flat))
        if not hit:
            out.append(f"회사 발표(일정·숫자)를 본문·체크포인트 표에 안 씀 — 쓰지 않을 거면 issue_map 줄에 [제외: 사유] → {full[:80]}")
    return out


NEG = r"[^.\n]*((자료|공시|보고서|리포트|IR)[^.\n]{0,4}에(는|도)? 없|확인되지 않|알려지지 않|밝히지 않았|언급이 없|공개되지 않)[^.\n]*"


def negative_claims(code, md):
    """'자료에 없다'고 쓴 문장의 드문 낱말 두 개가 원문 한 곳(300자 안)에 같이 나오면, 실제로는 자료가 있는 것이다."""
    """'자료에 없다'는 문장은 주제어가 원문(리포트·IR·DART)에 나오면 다시 찾아보게 막는다.
    찾아보고도 없다고 판단했으면 data/{코드}/checked_negatives.txt에 문장 일부와 확인한 내용을 한 줄로 적는다."""
    from verify_numbers import sources
    src = {k: v for k, v in sources(code).items() if k.startswith("원문/")}
    ok_f = DATA / code / "checked_negatives.txt"
    checked = [ln.split("|")[0].strip() for ln in ok_f.read_text(encoding="utf-8").splitlines() if ln.strip()] if ok_f.exists() else []
    stop = {"공개된", "자료에", "자료", "공시", "보고서", "리포트", "어떤", "경로", "확인", "회사", "있는지", "없다", "않았다",
            "공개되지", "확인되지", "알려지지", "밝히지", "언급이", "아직", "다만", "그래서", "둘째", "셋째", "크기는", "않는다", "않지만", "않아", "공시되지", "공시하지", "이름"}
    out = []
    for m in re.finditer(NEG, md):
        sent = m.group(0).strip()
        if any(c and c in sent for c in checked):
            continue
        toks = {re.sub(r"(으로|에서|을|를|이|가|은|는|의|에|와|과|도|로)$", "", w)
                for w in re.findall(r"[A-Za-z]{3,}|[가-힣]{2,}", sent)} - stop
        hits = {w: [k for k, t in src.items() if w in t] for w in toks if len(w) >= 2}
        hits = {w: v for w, v in hits.items() if v}
        if hits:  # 원문에 나오는 낱말 중 가장 드문 것(=주제어)
            w = min(hits, key=lambda k: len(hits[k]))
            files = ", ".join(f[3:30] for f in hits[w][:2])
            out.append(f"'없다' 문장의 주제어 '{w}'가 원문에 있음({files}) — 다시 찾아 고치거나 checked_negatives.txt에 기록 → {sent[:60]}")
    return out


def release_date(base, filed):
    """실적 발표일(영업(잠정)실적 공정공시 제출일, filed 이전 60일 안 가장 늦은 것). 없으면 (제출일 − 14일, False)."""
    import json
    from datetime import datetime, timedelta
    d0 = datetime.strptime(filed, "%Y%m%d")
    cands = []
    for name in ("facts.json", "filings_detail.json"):
        f = base / name
        if f.exists():
            j = json.loads(f.read_text(encoding="utf-8"))
            for it in (j.get("filings", []) if isinstance(j, dict) else j):
                t, d = str(it.get("title", "")), str(it.get("date", ""))
                if "정정" in t:  # [기재정정]은 발표를 고쳐 다시 낸 것 — 발표일이 아니다(삼성SDI 3Q26: 정정 11/16, 발표 10/29)
                    continue
                if "잠정" in t and "실적" in t and re.fullmatch(r"\d{8}", d) and d0 - timedelta(days=60) <= datetime.strptime(d, "%Y%m%d") <= d0:
                    cands.append(d)
    return (max(cands), True) if cands else ((d0 - timedelta(days=14)).strftime("%Y%m%d"), False)


def stale_estimates(base, md):
    """실적 발표일보다 앞선 증권사 추정(올해 숫자)을 인용하면서 '실적 발표 전'이라고 밝히지 않았는지.
    발표일 = 영업(잠정)실적 공정공시일(facts.json·filings_detail.json). 없으면 최신 정기보고서 제출일 − 14일로 대신한다."""
    docs = sorted(p.stem[:8] for p in (base / "doc_cache").glob("*.html"))
    if not docs:
        return []
    rel, found = release_date(base, docs[-1])
    year = rel[:4]
    out = []
    for sent in re.split(r"(?<=[.다])\s", md):
        if not re.search(r"추정|전망|예상", sent) or not re.search(rf"{year}년|올해", sent) or re.search(r"발표 전|실적 전", sent):
            continue
        for mm, dd in re.findall(r"\((?:[가-힣A-Za-z]+,? )?(\d{1,2})/(\d{1,2})\)", sent):
            if f"{year}{int(mm):02d}{int(dd):02d}" < rel:
                note = "" if found else ", 잠정실적 공시 못 찾아 제출일−14일로 추정"
                out.append(f"실적 발표({rel[4:6]}/{rel[6:]}{note}) 전 추정을 표시 없이 인용 → {sent.strip()[:70]}")
                break
    return out


PAGE = re.compile(r"(?<![A-Za-z])p\.?\s?(\d+)(?:\s?[~\-–]\s?(\d+))?|(\d+)(?:\s?[~\-–]\s?(\d+))?\s?쪽")
from sources import BROKERS, broker as _broker, company_pdfs  # noqa: E402


def reading_coverage(base, threshold=0.5):
    """노트가 인용한 쪽(p.4, 4쪽, p.44~47)을 PDF별로 모아 쪽수 대비 비율이 threshold 미만이면 경고(종목 리포트만)."""
    import json
    import fitz
    meta = base / "meta.json"
    name = json.loads(meta.read_text(encoding="utf-8")).get("name", "") if meta.exists() else ""
    pdfs = {p: _broker(p.stem) for p in company_pdfs(base.parent / "reports" / name)}  # 산업 리포트는 종목 쪽만 읽는 게 규칙이라 완독 검사 대상이 아니다
    if not pdfs:
        return []
    cited = {p: set() for p in pdfs}
    claimed = set()  # 노트가 읽었다고 밝힌 PDF("읽은 쪽:" 줄에 이름이 나오거나 쪽을 인용). 안 읽은 PDF는 범위 결정이지 누락이 아니다
    for f in sorted((base / "deep").glob("*.md")):
        cur = None  # 가장 가까운 앞쪽 줄에서 언급된 PDF(증권사+날짜); 없으면 증권사만 맞는 것
        for ln in f.read_text(encoding="utf-8").splitlines():
            hit = [p for p, (d, b) in pdfs.items() if b and b in ln and d in ln] or [p for p, (d, b) in pdfs.items() if b and b in ln and len(pdfs) and sum(1 for _, (_, b2) in pdfs.items() if b2 == b) == 1]
            if hit:
                cur = hit[0]
                if "읽은 쪽" in ln:
                    claimed.add(cur)
            if cur is None:
                continue
            for m in PAGE.finditer(ln):
                a, b = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
                a, b = int(a), int(b or a)
                if b - a > 300:
                    continue
                cited[cur].update(range(a, b + 1))
                claimed.add(cur)
    out = []
    for p, pages in cited.items():
        if p not in claimed:
            continue
        n = len(fitz.open(str(p)))
        got = len([x for x in pages if 1 <= x <= n])
        if n and got / n < threshold:
            out.append(f"완독 의심: {p.name} {n}쪽 중 {got}쪽만 노트에 인용({got * 100 // n}%)")
    return out


PERIOD = re.compile(r"20\d\d년|\d{2}년|\d\s?분기|\d\s?Q|상반기|하반기|\d{2,4}[EF](?![A-Za-z])|전년|올해|내년")

SRC = re.compile("|".join(map(re.escape, BROKERS)) + r"|회사|컨센서스|우리")  # 출처가 다르면 값이 달라도 충돌이 아니다
VAL = r"(-?[\d,]+\.?\d*)\s?(억원|억|%|원|개|배)"
# 같은 지표라도 이 말이 붙으면 다른 항목이다(PBR 1.05배 현재 vs 밴드 하단 0.74배, 차입금 vs 순차입금 — 2026-12-07 피엠티 오탐)
MODS = ("밴드", "하단", "상단", "중간", "중앙", "중위", "최고", "최저", "고점", "저점", "평균", "전년", "누적", "피어", "동종", "목표", "적정")


def number_conflicts(md, kpi_names):
    """같은 KPI(이름·별칭)+단위+수식어가 서로 다른 문단에서 다른 값이고 두 문장의 기간 표기가 같으면 경고(표 제외).
    수식어 = 이름 앞 8자와 이름~값 사이에 나온 MODS, 이름 바로 앞 '순'(순차입금·순이익)."""
    seen = {}  # (이름, 단위, 수식어) → [(문단 번호, 값, 문장)]
    for i, para in enumerate(re.split(r"\n\s*\n", md)):
        if para.lstrip().startswith(("|", "#", "!")):
            continue
        for sent in re.split(r"(?<=[.다])\s", para):
            for k in kpi_names:
                for m in re.finditer(re.escape(k) + r"([^\d\n]{0,10}?)" + VAL, sent):
                    unit = "억원" if m.group(3) == "억" else m.group(3)
                    near = sent[max(0, m.start() - 8):m.start()] + m.group(1)
                    mod = tuple(w for w in MODS if w in near) + (("순",) if sent[m.start() - 1:m.start()] == "순" else ())
                    seen.setdefault((k, unit, mod), []).append((i, m.group(2).replace(",", ""), sent))
    out = []
    for (k, unit, _), rows in seen.items():
        for x in range(len(rows)):
            for y in range(x + 1, len(rows)):
                (i, v, s), (j, w, t) = rows[x], rows[y]
                if i != j and v != w and sorted(PERIOD.findall(s)) == sorted(PERIOD.findall(t)) and set(SRC.findall(s)) == set(SRC.findall(t)):
                    out.append(f"숫자 충돌 '{k}' {unit}: {v} vs {w} → {s.strip()[:40]} / {t.strip()[:40]}")
                    break
            else:
                continue
            break
    return out


def join_body(code):
    """본문은 data/{코드}/body/NN_절이름.md에 절마다 쓴다 — 하위 에이전트는 report.md를 직접 쓰지 못한다(하네스가 '보고서 파일'
    쓰기를 막아 삼성SDI·두산테스나 모두 우회했다). body/가 있으면 파일명 순으로 이어 report.md를 새로 만든다(고칠 때도 body/를 고친다)."""
    parts = sorted((DATA / code / "body").glob("*.md"))
    nn = [p.name.split("_")[0] for p in parts]
    if dup := sorted({n for n in nn if nn.count(n) > 1}):  # 절 이름을 바꾸고 옛 파일을 남기면 같은 절이 두 번 들어간다
        raise ValueError(f"body/ 번호 중복 {dup} — 옛 절 파일을 지우거나 번호를 고친다(report.md는 만들지 않았다)")
    texts = [p.read_text(encoding="utf-8-sig").strip() for p in parts]   # 메모장 등이 붙인 BOM이 절 첫머리에 끼지 않게
    # 표지는 body/00_표지.md(본문을 다 쓴 뒤 마지막에, 검수 뒤 묶음). 옛 실행처럼 01_요약.md 첫머리에 표지가 있어도 읽는다 — 두 곳이면 막는다
    covers = [p.name for p, t in zip(parts, texts) if t.startswith("# ") and not t.startswith("# 부록")]
    if len(covers) > 1:
        raise ValueError(f"표지(# 제목 줄)가 두 곳 {covers} — 00_표지.md만 남기고 다른 절 첫머리의 '# 제목·■' 줄을 지운다(report.md는 만들지 않았다)")
    if parts:
        text = "\n\n".join(texts)
        (DATA / code / "filled_values.json").unlink(missing_ok=True)  # 지난 실행의 치환 값이 남아 검증을 가리지 않게
        if "{{" in text:  # 자리표시 → numbers.json 값(모르는 키면 합치지 않는다)
            import json
            import facts_calc
            nj = DATA / code / "numbers.json"
            if not nj.exists():
                raise ValueError("자리표시가 있는데 numbers.json이 없다 — python facts_calc.py 먼저")
            log = []
            try:
                text = facts_calc.fill(text, json.loads(nj.read_text(encoding="utf-8")), facts_calc.tables(code), log)
            except KeyError as e:
                raise ValueError(f"자리표시 {e} — numbers.json에 없는 키이거나 계산 불가(report.md는 만들지 않았다)") from None
            (DATA / code / "filled_values.json").write_text(json.dumps(sorted(set(log)), ensure_ascii=False), encoding="utf-8")
        # 임시 파일에 쓰고 바꿔 끼운다 — 검수자 둘이 동시에 style_lint를 돌려도 반쯤 쓴 report.md를 읽지 않게(2차 감사)
        import os
        tmp = DATA / code / f"report.md.{os.getpid()}.part"
        tmp.write_text(text + "\n", encoding="utf-8")
        os.replace(tmp, DATA / code / "report.md")
    return len(parts)


METRIC = [("영업이익률", "opm", "%"), ("매출액", "rev", "억"), ("영업이익", "op", "억"), ("매출", "rev", "억")]
QTR = re.compile(r"(?:20)?(\d\d)년\s?([1-4])분기|([1-4])Q(\d\d)")
YR = re.compile(r"(?<![\d,])(20\d\d)(?:년(?:\s?(예상|전망|추정))?|([FEA]))(?![\d,])")
BROKER_Q = re.compile("|".join(map(re.escape, BROKERS)) + r"|컨센서스")
QUOTE = re.compile("|".join(map(re.escape, BROKERS)) + r"|컨센서스|회사\s?(?:목표|가이던스|계획|제시)|약세|강세|시나리오|최근 4분기|TTM|누적|상반기|하반기|역산|거꾸로|필요하|라면|(?:하|되|지|오르|내리|빼|넣으)면(?![가-힣])|하려면")


def body_vs_numbers(md, N):
    """본문 문장 '지표 + 기간 + 값'을 numbers.json과 대조(사후 대조). 기간이 하나뿐인 문장만, 인용·시나리오 문장은 뺀다.
    표시 자리수 반올림까지 허용 — 비츠로셀(본문 897억 vs 표 875억) 같은 같은 리포트 안 불일치를 막는다.
    2026-12-08 중복 정리: 실적 숫자 대조는 audits.py 한 관문 — 확정 실적(분기·연간 A)의 매출·영업이익은 audits.period_audit가
    공시 원천(quarterly·annual.csv)으로 보고(TTM·순이익·한 문장 여러 기간까지), 여기는 자체 추정(F)과 영업이익률(%)만 본다.
    audits.check가 이 함수를 부른다(style_lint.lint는 부르지 않는다)."""
    am = APPX.search(md)
    out = []
    for para in re.split(r"\n\s*\n", md[:am.start()] if am else md):
        if para.lstrip().startswith(("|", "#", "!")):
            continue
        for s in re.split(r"(?<=[.다])\s", para):
            if QUOTE.search(s):
                continue
            qs = QTR.findall(s)
            ys = [y for y in YR.findall(s)] if not qs else []
            if len(qs) + len(ys) != 1:
                continue
            if qs:
                a, b, c, d = qs[0]
                per = f"20{a or d}Q{b or c}"
            else:
                y, word, tag = ys[0]  # 표기 없으면 확정 실적(A)이 있으면 A, 없으면 우리 추정(F)
                per = f"{y}F" if (word or tag in ("F", "E")) else f"{y}A" if tag == "A" or any(k.endswith(f".{y}A") for k in N) else f"{y}F"
            for name, key, unit in METRIC:
                m = re.search(re.escape(name) + r"(?:은|는|이|가|도)?\s?(?:약\s?)?(-?[\d,]+(?:\.\d+)?)\s?(조원|억원|억|%)(대)?", s)
                if not m or (unit == "%") != (m.group(2) == "%"):
                    continue
                if re.match(r"\s*(?:이상|이하|미만|초과|증가|감소|늘|줄|개선|악화|상회|하회|웃돌|밑돌|많|적|차이|씩|높|낮)", s[m.end():]):
                    break   # 증감 폭·범위('23억원 줄어든다')는 수준이 아니다 — audits.DELTA와 같은 낱말
                if unit != "%" and not per.endswith("F"):   # 확정 실적 금액은 audits.period_audit
                    break
                x = N.get(f"{key}.{per}")
                if x is None:
                    break
                v = float(m.group(1).replace(",", "")) * (10000 if m.group(2) == "조원" else 1)
                dec = len(m.group(1).split(".")[1]) if "." in m.group(1) else 0
                tol = 0.5 * 10 ** -dec * (10000 if m.group(2) == "조원" else 1) + 1e-9
                if m.group(3):  # '33%대' = 33 이상 34 미만
                    v, tol = v + 0.5 * 10 ** -dec * (10000 if m.group(2) == "조원" else 1), tol + 1e-9
                if abs(v - x["v"]) > tol:
                    out.append(f"숫자 원천 불일치: '{name} {m.group(1)}{m.group(2)}'({per}) ≠ numbers.json {key}.{per} = {x['v']:,} → {s.strip()[:50]}")
                break
    return out


def unseen_citations(base, md):
    """본문 인용 [R238-p2]의 쪽 이미지(pages/)가 없으면 경고 — 정독 RA 훑기 몫이 첫 쪽·추정 표만 본 숫자를 원문 확인 없이 쓴 곳일 수 있다.
    직접 정독 txt 편(정독 목록 TXT_MARK 줄)은 이미지를 미리 만들지 않으니 뺀다(2026-12-21 SNT 7곳·삼현 — 거짓 경보로 검수가 원문 대조를 건너뜀)."""
    from page_images import pages_in  # 'R12-p1~4'·'R238-p2·p3' 같은 여러 쪽 인용도 쪽마다 편다
    from research import TXT_MARK
    rt = base / "reading_tasks.md"
    a = rt.read_text(encoding="utf-8").split("### A", 1)[-1].split("### B", 1)[0] if rt.exists() else ""
    txt_ids = {k for ln in a.splitlines() if TXT_MARK in ln for k in re.findall(r"^- \[([RI]\d{2,4})\]", ln)}
    am = APPX.search(md)
    seen = sorted(m for m in pages_in(md[:am.start()] if am else md)
                  if m[0] in "RI" and m.split("-p")[0] not in txt_ids and not (base / "pages" / f"{m}.png").exists())
    return [f"쪽 이미지 없는 인용 {len(seen)}곳(훑기로만 본 쪽일 수 있다 — 원문 쪽을 열어 확인): {', '.join(seen[:12])}"] if seen else []


FUTURE = re.compile(r"만기|예정|도래|앞두")
DATE = re.compile(r"(?<![\d,.])(20\d\d)\s?(?:년\s?|[.\-/])(1[0-2]|0?[1-9])(?![\d,])(?!\s?분기)(?:\s?(?:월\s?|[.\-/])(3[01]|[12]\d|0?[1-9])(?!\d)일?)?(?:월)?(?![\d.]*\s?(?:억|조|%|원|배))")


def past_as_future(md, asof):
    """본문 문장(표·제목 제외)에서 기준일 이전 날짜를 미래 표현(만기·예정·도래, 날짜에 붙은 '부터/까지')과 함께 쓰면 경고.
    2026-12-07 피엠티: 리스크 절이 이미 지난 만기를 미래처럼 썼는데 향후 확인 표만 보는 검사가 못 잡았다.
    과거형으로 끝난 문장(~했다·~였다), 기준일 이후 날짜가 같이 나오는 범위(2026.10~2027.7 분할 상환)는 넘긴다."""
    if not asof:
        return []
    am = APPX.search(md)
    out = []
    for para in re.split(r"\n\s*\n", md[:am.start()] if am else md):
        if para.lstrip().startswith(("|", "#", "!")):
            continue
        for s in re.split(r"(?<=[.다])\s", para):
            if re.search(r"(었|았|였|했|됐|웠|켰|렸|났|썼|왔)다$", re.sub(r"\[[^\]]*\]", "", s).strip().rstrip(". ")):
                continue
            hits = []
            for m in DATE.finditer(s):
                y, mo, d = m.groups()
                key = f"{y}-{int(mo):02d}" + (f"-{int(d):02d}" if d else "")
                if key >= asof[:len(key)] if d else key >= asof[:7]:  # 월만 있으면 같은 달은 판정하지 않는다
                    hits = None
                    break
                after = s[m.end():m.end() + 4]
                if FUTURE.search(s[max(0, m.start() - 8):m.end() + 8]) or re.match(r"\s?(부터|까지)", after):
                    hits.append(m.group(0))
            if hits:
                out.append(f"기준일({asof}) 이전 날짜를 미래처럼 씀 '{hits[0]}' — 이미 지난 일이면 과거형으로, 남은 일정만 미래로 → {s.strip()[:60]}")
    return out


def warnings(code):
    import json
    base = DATA / code
    kp = base / "kpi_plan.json"
    names = []
    for k in json.loads(kp.read_text(encoding="utf-8")).get("kpis", []) if kp.exists() else []:
        names += [k.get("name", "")] + k.get("aliases", [])
    md = strip_side((base / "report.md").read_text(encoding="utf-8"))
    tech = base / "tech.json"
    asof = json.loads(tech.read_text(encoding="utf-8")).get("기준일", "") if tech.exists() else ""
    # 칸 채우기 검사 — 2026-12-08 사용자 승인으로 lint(실패)에서 내림: 제목 콜론·산업 깊이·용어 풀이·요약 판정·[핵심] 노트
    filled = (title_form(md) + chart_end(base, md) + industry_depth(md, industry_kind(base)) + glossary(md)
              + core_notes(base, md, hard=False))   # summary_verdict·핵심 K8·부문 매출은 lint(실패)
    return (filled + length(md) + readability(md) + reading_coverage(base) + number_conflicts(md, [n for n in names if n]) + jargon(md)
            + unseen_citations(base, md) + past_as_future(md, asof) + dense_sentences(md) + we_sentences(md)
            + unsourced_superlatives(md) + evidence_placement(md) + irc_style(md))


# IR협의회 문체·양식 중 셀 수 있는 것(2026-12-08 덕산 문체 대조 리뷰 chief_review_style.md에서 실제로 나온 것만, 경고)
MEMO = re.compile(r"\(작성자 (?:판단|계산)\)|증거로만 쓴다|추정하지 않았다")
MEMO_FRONT = re.compile(r"\((?:자체 (?:판단|추정|계산)|계산)\)")   # 앞 4절만(2026-12-21 SNT 패널 '작업 기록처럼 읽힌다' — 실적 이하 절은 그대로 쓴다)
SRC_BAN = re.compile(r"pykrx|dartlab|FinanceDataReader|우리 추정|당사 추정|\bCFS\b")


def irc_style(md):
    out = []
    for ln in md.splitlines():
        if SRC_LINE.match(ln) and SRC_BAN.search(ln):
            out.append(f"자료 줄에 내부 도구·1인칭(IR협의회는 기관명만: DART, KRX, 자체 추정) → {ln.strip()[:60]}")
    for m in re.finditer(r"(?<!라)는 뜻이다", md):
        out.append(f"메타 맺음 '는 뜻이다'(판단 문장으로: ~로 판단된다) → …{md[max(0, m.start() - 25):m.end()]}…".replace("\n", " "))
    # 작성 과정을 독자에게 말하는 문장(2026-12-08 덕산 report.md). '확인되지 않았다'는 negative_claims·company_claims가 본다
    front = _split4(md)[0]
    for t, m in [(md, m) for m in MEMO.finditer(md)] + [(front, m) for m in MEMO_FRONT.finditer(front)]:
        out.append(f"작성 메모 '{m.group(0)}'(IR협의회 문체 아님: 앞 4절은 '~로 판단된다'·'~로 추정된다'로, 계산 과정은 부록 '자체 추정'·표로, "
                   f"과정 설명이면 지운다) → …{t[max(0, m.start() - 25):m.end()]}…".replace("\n", " "))
    for head, body in _sections(md):
        if head.startswith("기업개요") and not re.search(r"^\|.*(?:매출|비중).*\|", body, re.M) and "charts/" not in body:
            out.append("기업개요에 매출 구성 표·그림 없음(IR협의회: 회사 소개 → 제품·원리 → 제품별 매출 → 연혁·주주)")
    return out


def _prose_sentences(md):
    """부록 앞 서술 문단·목록의 문장(출처 꼬리표 제거, 20자 이하 조각 제외)."""
    md = strip_side(md)
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    paras = [TAG.sub("", b.strip()) for b in re.split(r"\n\s*\n", main) if _plain(b) or b.strip().startswith(("- ", "* "))]
    return [s.strip() for p in paras for s in re.split(r"(?<=[.다])\s", p) if len(s.strip()) > 20]


def dense_sentences(md, limit=0.10):
    """한 문장 숫자 4개 이상이 서술 문장의 limit 넘게 — 경고. IR협의회 피엠티(2026-11-13) 본문은 7.5%, 권장은 문장당 2개 이하."""
    md = re.sub(r"^## 실적[^\n]*\n.*?(?=^#{1,2} |\Z)", "", md, flags=re.M | re.S)  # 실적 절은 '금액(+YoY)' 병기가 정상이다
    sents = _prose_sentences(md)
    dense = [s for s in sents if len(nums(s)) >= 4]
    if sents and len(dense) / len(sents) > limit:
        ex = " / ".join(s[:40] for s in dense[:3])
        return [f"숫자 4개 이상 문장 {len(dense)}/{len(sents)}개({limit:.0%} 이하 권장) — 원리·이유 → 숫자 1~2개 → 의미 순으로 나눈다 → {ex}"]
    return []


def we_sentences(md, cap=3):
    """'우리는' 판단 문장이 cap 넘게 — 경고. 본문은 '동사는 ~', '~전망이다·~판단된다' 설명체, 1인칭은 Valuation·결론에서만 드물게."""
    n = sum("우리는" in s for s in _prose_sentences(md))
    return [f"'우리는' 문장 {n}개({cap}개 이하) — '동사는 ~', '~로 판단된다', '~전망이다'로"] if n > cap else []


def verdict_words(md, N):
    """Valuation 판정어가 계산값과 맞나(2026-12-07). 피어 대비 '할인/할증'은 peer.discount_*의 부호, 밴드 '상단/하단'은 band_pct(67% 이상 상단, 33% 이하 하단).
    한 문장에 배수(PER/PBR) 하나만 나올 때만 본다 — 두 배수를 한 문장에 비교하면 판정 대상이 모호하다."""
    am = APPX.search(md)
    out = []
    get = lambda pre: next((v["v"] for k, v in N.items() if k.startswith(pre)), None)  # noqa: E731 — 기준일 붙은 키 하나
    for s in re.split(r"(?<=[.다])\s", md[:am.start()] if am else md):
        if BROKER_Q.search(s) or s.lstrip().startswith(("|", "#")):  # 증권사·컨센서스 인용만 뺀다(TTM·시나리오 문장은 본다)
            continue
        ms = set(re.findall(r"PER|PBR", s))
        if len(ms) != 1:
            continue
        m = ms.pop().lower()
        d = get(f"peer.discount_{m}@")
        if d is not None and re.search(r"피어|동종|(?i:peer)", s):
            if re.search(r"할인", s) and d < 0 or re.search(r"할증", s) and d > 0:
                out.append(f"판정어 불일치: 피어 대비 {m.upper()} {'할증' if d < 0 else '할인'} {abs(d):.1f}%인데 반대로 썼다 → {s.strip()[:50]}")
            elif abs(d) < 10 and re.search(r"할인|할증", s):  # ±10% 안은 피어 4~5개 중위값의 오차 범위 — '비슷한 수준'
                out.append(f"판정어 과장: 피어 대비 {m.upper()} 차이 {d:+.1f}%(10% 미만)는 '비슷한 수준'으로 쓴다 → {s.strip()[:50]}")
        p = get(f"{'per_ttm' if m == 'per' else 'pbr'}.band_pct@")
        mo = get(f"{'per_ttm' if m == 'per' else 'pbr'}.band_months@")
        if p is not None and re.search(r"밴드|(?i:band)", s):
            if re.search(r"상단", s) and p < 67 or re.search(r"하단", s) and p > 33:
                out.append(f"판정어 불일치: {m.upper()} 밴드 위치 {p:.0f}%(67% 이상 상단·33% 이하 하단) → {s.strip()[:50]}")
            if mo is not None and mo < 36 and re.search(r"상단|하단|중간", s) and not re.search(r"개월|상장 (이후|후)", s):
                out.append(f"밴드가 {mo:.0f}개월뿐(36개월 미만) — 판정 문장에 기간을 적고 참고로만 쓴다('상장 후 {mo:.0f}개월 밴드의 하단') → {s.strip()[:50]}")
    return out


def empty_headings(md):
    """2026-12-08: 본문 ### 소제목 아래가 비어 다음 소제목이 바로 왔다(더 깊은 ####가 오면 묶음 제목이라 괜찮다).
    (부록 '확인이 필요한 질문' 번호 목록 검사는 thesis_check.questions로 옮겼다)"""
    am = APPX.search(md)
    main = md[:am.start()] if am else md
    return [f"빈 소제목 — 아래 본문 없이 다음 소제목이 바로 온다(쓰거나 지운다) → {m.group(1)}"
            for m in re.finditer(r"^(### .*)\n(?:[ \t]*\n)*(?=#{1,3} |\Z)", main, re.M)]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        join_body(sys.argv[1])
    except ValueError as e:
        print(e)
        sys.exit(1)
    issues = lint(sys.argv[1])
    print("\n".join(issues) if issues else "문체·구성 검사 통과")
    try:
        ws = warnings(sys.argv[1])
    except Exception as e:  # 경고 검사 실패가 lint 결과를 막지 않는다
        ws = [f"경고 검사 실패: {e}"]
    for w in ws:  # 경고는 종료코드에 반영하지 않는다
        print("[경고]", w)
    sys.exit(1 if issues else 0)

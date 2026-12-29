"""논지·반박 관문(종목 공통): thesis.md(논지 메모) · challenge.md(반박·IR 질문) · report.md 부록(확인이 필요한 질문)을 검사한다.

    python thesis_check.py 062040   → 실패가 있으면 종료코드 1, 경고([경고])는 출력만

검사 — (경고)는 칸 채우기 검사라 막지 않는다(2026-12-08 사용자 승인: 형식보다 내용은 센터장이 본다)
  thesis.md   '## 돈 버는 방식', '## 가치 변수', '## 시장 쟁점', '## 우리 판단', '## 모르는 것' 다섯 소제목(실패), 각 본문 40자 이상(경고)
  수요 단위   '## 돈 버는 방식'에 '- 수요 단위: 매출 = A × B …'(곱 2항 이상, 다부문은 '- 수요 단위(부문):' 줄마다)와
              '- 산업 유형: 시장 확장형|채택 변수형|고객 연동형|통계 대체형|공급 제약형'(소절마다 다르면 여럿, 콜론은 ':'·'：' 둘 다)
  투자포인트  '## 투자포인트' 항목마다 유형·동력·증거([강도])·손익 연결(연도+숫자)·추정 반영(실패),
              원리·단계·확인 시점·그림 줄과 그 형식(유형별 필수 그림 낱말, 단계 '→ 시점', 확인 시점 숫자)은 경고.
              '## 투자포인트 후보' 표 후보 수, '- 재평가 변수:' 한 줄(또는 '- 경로: 멀티플' 포인트)도 경고.
              ### 개수(2~3)는 style_lint.point_count 한 곳 — 여기서는 --plan 때만 부른다(--finish는 style_lint.thesis_points)
  적자 기업   quarterly.csv 최근 4개 분기 영업적자면 후보 표 순위 근거에 흑자전환·손익분기(경고)
  challenge.md '### 반론'으로 시작하는 절 3~5개(각 숫자 1개 이상), '## IR 질문' 아래 번호 목록 3~10개
  report.md   '# 부록' 아래 '## 확인이 필요한 질문' 소제목 + 번호 줄 2개 이상(이 검사는 여기 한 곳 — style_lint는 보지 않는다)
  사라진 논리 훑기 노트(deep/skim_*.md) 제목이 '사라진 논리'인 절에 항목('없음' 줄 빼고)이 있으면 thesis.md 정확히 '## 사라진 논리'에 항목마다 한 줄(실패, skim 없으면 건너뜀)
  반박 반영   challenge.md '### 반론 n'마다 thesis.md 한 줄에 '반론 n' + 받아들임|반박|일부(본문 단계만)
  연결        '## 시장 쟁점'이 broker_views.json '갈림' 쟁점 중 하나 이상을 언급(쟁점 앞 4자, 경고). 파일이 없거나 '갈림'이 비면 건너뜀
  검수 반영   review_missing: data/{코드}/factcheck_r1a.md~factcheck_r1d.md(2라운드 factcheck_r2.md — 이름은 'factcheck'로 시작해야 센다)의
              심각·중간·표지 번호마다 fixes.md 한 줄. 빠지면 Word·PDF가 '_초안'. 논지 메모 뒤 chief_review.md가 없어도 '_초안'(pitch.md 없는 옛 종목은 경고만).
              검수·리뷰 파일은 thesis.md보다 나중이거나 '투자포인트 해시:' 줄(python thesis_check.py {코드} --hash — 유형·동력 줄 해시, 동력 줄의
              [출처]·숫자는 뺀다)이 지금 thesis와 같으면 산다. 파일이 있는데 죽었으면 '검수 무효(파일: 이유)'.
              투자포인트를 바꿨으면 factcheck_rp.md + chief_review.md '## 재리뷰'가 살아 있어야 옛 검수가 산다
  피치 관문   pitch_gate: pitch.md가 있으면 chief_pitch.md 마지막 판정 줄이 통과(조건부 포함)여야 본문 단계로(research.py --numbers가 막는다)
  직접 정독   _direct: 직접 정독 ID가 그 사람 카드에(산업 자료 담당은 cards_industry*.md 전부, --plan은 부문 편 빼고),
              direct_cover: 인용 쪽 + 버린 쪽이 전 쪽을 덮나(경고), --plan이면 issue_map_raw.md가 카드보다 오래되면 실패(_stale_map)
"""
import json
import os
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
SECTIONS = ["돈 버는 방식", "가치 변수", "시장 쟁점", "우리 판단", "모르는 것"]
MIN_BODY = 40
ITEM = re.compile(r"^\s*\d+[.)]\s", re.M)
WARN = "[경고] "   # 이 접두가 붙은 메시지는 경고(check는 빼고 warnings가 접두를 떼고 돌려준다)


def _read(p):
    return p.read_text(encoding="utf-8-sig") if p.exists() else None


def _split(md, level):
    """'#'*level 소제목 단위로 나눈다 → [(제목줄, 본문)]. 더 깊은 소제목은 본문에 남는다."""
    marks = list(re.finditer(rf"^{'#' * level} (.*)$", md, re.M))
    return [(m.group(1).strip(), md[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(md)])
            for i, m in enumerate(marks)]


def _find(parts, name):
    return next(((h, b) for h, b in parts if h.startswith(name)), None)


def _thesis(base):
    md = _read(base / "thesis.md")
    if md is None:
        return ["thesis.md 없음 — 논지 메모를 '## 돈 버는 방식'(- 수요 단위:·- 산업 유형: 줄 포함)·'## 가치 변수'·'## 시장 쟁점'·'## 우리 판단'·"
                "'## 모르는 것'·'## 투자포인트 후보'(표)·'## 투자포인트'(### 2~3개 + '- 재평가 변수:')로 쓴다 — 형식은 스킬 reading.md 3c"]
    parts = _split(md, 2)
    probs = []
    for s in SECTIONS:
        sec = _find(parts, s)
        if not sec:
            probs.append(f"thesis.md: '## {s}' 소제목 없음 — {'·'.join(SECTIONS)}을 모두 쓴다(투자포인트 후보·투자포인트는 따로 본다)")
        elif len(sec[1].strip()) < MIN_BODY:
            probs.append(f"{WARN}thesis.md: '## {s}' 본문이 {MIN_BODY}자 미만 — 근거와 숫자를 채운다")
    return probs


def _field(b, name):
    m = re.search(rf"^\s*[-*]\s*{name}\s*[:：](.*)$", b, re.M)   # 전각 콜론도(style_lint.industry_kind와 같게)
    return m.group(1).strip() if m else None


def demand(md):
    """수요 단위·산업 유형(2026-12-08 IR협의회 18편 정독 — 산업현황은 '시장 소개'가 아니라 '회사 매출이 무엇의 함수인가'를
    밝히는 절이다. 18편 모두 수요 단위를 먼저 정하고 거기서 거꾸로 시장 자료를 골랐다: HPSP '채택 고객 수 × 노드 수 × 웨이퍼
    투입', 서울반도체 '차량 대수 × 대당 탑재량', 브이티 '권역별 수출액'). '## 돈 버는 방식'에 두 줄을 쓴다."""
    from style_lint import IND_KINDS
    sec = _find(_split(md, 2), "돈 버는 방식")
    if not sec:
        return []  # 소제목 없음은 _thesis가 알린다
    probs = []
    # 다부문 회사는 부문마다 '- 수요 단위(부문): …' 한 줄씩(IR 검증 F CJ ENM) — 모든 줄이 식이어야 한다
    dus = re.findall(r"^\s*[-*]\s*수요 단위[^:：\n]{0,20}[:：](.*)$", sec[1], re.M)
    if not dus or any(not re.search(r"[×xX*]", du) or "=" not in du for du in dus):
        probs.append("thesis.md '## 돈 버는 방식': '- 수요 단위: 매출 = [전방 물량] × [단위당 사용량·가격] × [회사 몫]' 줄 없음 — "
                     "예 '고객 팹 투자 × 적용 공정 수', '차량 대수 × 대당 탑재량', '중간 고객 수주잔고 × 회사 몫'(2단 고객), "
                     "다부문이면 '- 수요 단위(부문): …' 부문마다(산업현황 소재를 이 식의 항에서 고른다)")
    kind = _field(sec[1], "산업 유형") or ""
    if not any(k in kind for k in IND_KINDS):
        probs.append(f"thesis.md '## 돈 버는 방식': '- 산업 유형:' 줄에 {' / '.join(IND_KINDS)} 중 하나와 이유 — 산업현황 검사가 이 유형으로 기준을 바꾼다")
    return probs


def _demand(base):
    md = _read(base / "thesis.md")
    return demand(md) if md is not None else []


# 투자포인트 사슬 유형(IR협의회 18편 — 증거를 쌓는 순서가 유형마다 다르고, 유형이 정해지면 필요한 그림이 정해진다)
CHAINS = {"기술 채택형": r"로드맵|고객 제품|세대",          # 구조도 + 고객 제품 로드맵 표(덕산 아이폰·아이패드 표, HPSP 세대별 제품 표)
          "고객 투자형": r"투자 계획|캐파|CAPA|CAPEX|가동 계획",  # 고객 투자 계획표(아이씨디 패널사 fab 표, 테스 팹별 CAPA)
          "수주형": r"수주",                                  # 수주 내역 표·수주잔고 추이(제너셈·선익·시공테크)
          "믹스·마진형": r"매출|비중|마진|OPM|ASP",            # 부문 매출+비중·제품별 마진(비츠로셀·서울반도체)
          "비용 구조형": r"OPM|EBITDA|비용|인건비|원가",        # 지표 괴리·비용 분해(신흥에스이씨·아가방·인텍플러스)
          "지역·채널 확장형": r"지역|권역|채널|국가",           # 권역 매출 비중 막대(브이티)
          "인수·계열형": r"인수|지분|내부거래|관계사|자회사",     # 인수 개요·지분법 기여(비츠로셀·시공테크·네오오토)
          "옵션형": r"단계|연표|비교|로드맵|공정",              # 공정 단계도·생태계 연표·성능 비교(서울반도체·아이씨디)
          "주주환원형": r"자사주|배당|환원|정책|ROE"}            # 정책 장표·자사주 지분율 추이(비츠로셀·아가방)
# 강한 순. 계약(초도) = 연매출 대비 작은 첫 계약 — 계약보다 한 칸 낮다(IR 검증 D 에스비비테크 6.6억 = 연매출 약 9%)
EVIDENCE = ("계약", "수주잔고", "계약(초도)", "고객 선정", "퀄 통과", "평가 중", "회사 계획", "시장 기대")
POINT_FIELDS = ["유형", "동력", "원리", "증거", "단계", "손익 연결", "확인 시점", "추정 반영", "그림"]
WARN_FIELDS = {"원리", "단계", "확인 시점", "그림"}   # 빠지면 경고(나머지는 실패)


def _table_rows(text):
    return [ln for ln in text.splitlines() if ln.strip().startswith("|") and not re.fullmatch(r"\|[\s:|-]+\|?", ln.strip())]


def points(md):
    """투자포인트 선정(2026-12-08 덕산네오룩스 — 쟁점 목록을 그대로 옮겨 하락·제약 요인이 투자포인트가 되고 핵심 동력이 빠졌다;
    같은 날 IR협의회 18편 정독으로 후보 → 순위 → 항목 형식을 정했다). '## 투자포인트 후보' 표에서 후보를 모아
    (12~24개월 이익 기여 × 증거 강도) 순으로 2~3개를 고르고, '## 투자포인트' ###마다 POINT_FIELDS를 쓴다."""
    from style_lint import POINT_NEG
    parts = _split(md, 2)
    sec = next(((h, b) for h, b in parts if h.startswith("투자포인트") and not h.startswith("투자포인트 후보")), None)
    if not sec:
        return ["thesis.md: '## 투자포인트' 없음 — 이익이 늘 동력 2~3개를 '### 결론형 명사구' + " + "·".join(f"'- {f}:'" for f in POINT_FIELDS)]
    items = _split(sec[1], 3)
    probs = []   # ### 개수는 style_lint.point_count 한 곳에서 본다
    # 재평가 변수(2026-12-08 IR 검증 D 그린광학: 이익 1위는 방산, 제목·요약 끝·Valuation은 소재 고마진을 '재평가 관건'으로)
    # 또는 멀티플 경로 포인트(검증 E 케이지에이·싸이닉: 피어 대비 할인의 원인 동력) — 제목·요약 끝·Valuation 재평가 조건이 받는다
    mult = [(h, b) for h, b in items if "멀티플" in (_field(b, "경로") or "")]
    if len(_field(md, "재평가 변수") or "") < 5 and not mult:
        probs.append(f"{WARN}thesis.md '## 투자포인트': '- 재평가 변수: [멀티플을 바꿀 동력 1개] — 이유(고마진 비중·피어 그룹 변경·할인 원인)' 줄 없음 "
                     "(또는 포인트 하나를 '- 경로: 멀티플'로) — 제목·요약 셋째 단락 끝·Valuation 재평가 조건이 이것을 받는다")
    if len(mult) > 1:
        probs.append(f"thesis.md: 멀티플 경로 포인트 {len(mult)}개 — 1개까지")
    for h, b in mult:
        if not re.search(r"\d", _field(b, "할인 폭") or ""):
            probs.append(f"thesis.md 투자포인트 '{h}': 멀티플 경로는 '- 할인 폭:' 줄(피어 대비 PBR·PER 숫자) 필요")
        if not re.search(r"미반영|일부", _field(b, "추정 반영") or ""):
            probs.append(f"thesis.md 투자포인트 '{h}': 멀티플 경로는 추정 미반영(또는 일부) + 확인 이벤트 — 표지·요약은 '확인되면' 조건문으로")
    cand = _find(parts, "투자포인트 후보")
    rows = len(_table_rows(cand[1])) - 1 if cand else 0   # 머리줄 1개 뺌
    if rows < max(3, len(items) + 1):
        probs.append(f"{WARN}thesis.md: '## 투자포인트 후보' 표 후보 {max(rows, 0)}개 — 회사 IR·공시·고객 발표·증권사 소제목·IR협의회 표지에서 "
                     f"3개 이상(고른 수보다 많게) 모아 | 후보 | 출처 | 유형 | 수요 단위 항 | 12~24개월 이익 기여 | 증거 강도 | 판정 | 으로")
    for h, b in items:
        miss = [f for f in POINT_FIELDS if _field(b, f) is None]
        for tag, fs in (("", [f for f in miss if f not in WARN_FIELDS]), (WARN, [f for f in miss if f in WARN_FIELDS])):
            if fs:
                probs.append(f"{tag}thesis.md 투자포인트 '{h}': {', '.join(fs)} 줄 없음")
        typ = _field(b, "유형") or ""
        chain = next((c for c in CHAINS if c in typ), None)
        if "저평가" in typ or "밸류" in typ:
            probs.append(f"thesis.md 투자포인트 '{h}': 저평가는 단독 포인트가 아니다 — 이익 동력 포인트 안이나 Valuation 절로")
        elif _field(b, "유형") is not None and not chain:
            probs.append(f"thesis.md 투자포인트 '{h}': 유형은 {' / '.join(CHAINS)} 중 하나")
        ev = _field(b, "증거")
        if ev is not None:
            tags = [t for t in EVIDENCE if f"[{t}]" in ev]
            if not tags:
                probs.append(f"thesis.md 투자포인트 '{h}': 증거에 강도 표시 없음 — [{']·['.join(EVIDENCE)}] 중 하나 이상")
            elif tags == ["시장 기대"]:
                probs.append(f"thesis.md 투자포인트 '{h}': 증거가 [시장 기대]뿐 — 회사 고유 증거(계약·잔고·고객 선정·퀄·평가·회사 계획) 없이는 포인트가 아니다")
        st = _field(b, "단계")
        if st is not None and not re.search(r"20\d\d|[1-4]Q|→|상반기|하반기", st):
            probs.append(f"{WARN}thesis.md 투자포인트 '{h}': 단계에 '현재 단계 → 다음 단계(시점)'가 없다 — 예 '퀄 통과 → 2027 1H 양산 공급'")
        lk = _field(b, "손익 연결")
        if lk is not None and not (re.search(r"\d", re.sub(r"20\d\d", "", lk)) and re.search(r"20\d\d", lk)):
            probs.append(f"thesis.md 투자포인트 '{h}': 손익 연결에 '어느 해 어느 지표가 얼마나'(연도 + 숫자, 자체 추정)가 없다")
        ck = _field(b, "확인 시점")
        if ck is not None and not re.search(r"\d", ck):
            probs.append(f"{WARN}thesis.md 투자포인트 '{h}': 확인 시점에 날짜·분기 없음 — '이벤트 + 손익 반영 분기'")
        es = _field(b, "추정 반영")
        if es is not None and not re.search(r"반영|일부", es):
            probs.append(f"thesis.md 투자포인트 '{h}': 추정 반영은 반영|일부|미반영 중 하나")
        if chain == "옵션형" and es is not None and "미반영" not in es and "일부" not in es:
            probs.append(f"thesis.md 투자포인트 '{h}': 옵션형은 추정에 넣지 않는다 — '추정 반영: 미반영'과 확인 이벤트")
        fig = _field(b, "그림")
        if chain and fig is not None and not re.search(CHAINS[chain], fig):
            probs.append(f"{WARN}thesis.md 투자포인트 '{h}': {chain} 필수 그림이 없다 — 그림 줄에 '{CHAINS[chain]}' 중 하나(예: 고객 로드맵 표·고객 투자 계획표·수주 내역 표)")
        if chain == "주주환원형" and not re.search(r"\d", _field(b, "정책 근거") or ""):
            probs.append(f"thesis.md 투자포인트 '{h}': 주주환원형은 '- 정책 근거:' 줄(공시한 정량 정책·반복 이행 실적·재원(순현금·FCF)·"
                         "소각 유도 제도 — 숫자와 함께) 없이는 Valuation 절로")
        ws = sorted({m.group(0) for m in POINT_NEG.finditer(h)})
        if ws:
            probs.append(f"thesis.md 투자포인트 '{h}': 하락·제약형({', '.join(ws)}) — 하락 요인은 리스크·Valuation으로")
    return probs


HASH_LINE = re.compile(r"투자포인트 해시\s*[:：]\s*`?([0-9a-f]{12})")


def point_hash(md):
    """thesis '## 투자포인트'의 포인트 정체 = ###마다 유형·동력 줄(공백 정규화) → sha1 앞 12자. ### 제목은 뺀다 — 제목 다듬기는
    포인트 교체가 아니다(본문 제목 대응은 outline.md 대응 줄이 본다). 검수·센터장 리뷰 파일 첫머리에 `python thesis_check.py {코드} --hash` 줄을 적는다."""
    import hashlib
    sec = next((b for h, b in _split(md or "", 2) if h.startswith("투자포인트") and not h.startswith("투자포인트 후보")), "")
    # 동력 줄은 [출처]·숫자를 빼고 본다(3차 감사: 출처 쪽을 하나 더 달거나 숫자를 고치기만 해도 검수가 무효가 됐다 — 포인트 교체가 아니다)
    norm = lambda f, s: re.sub(r"[\d.,%]+", "", re.sub(r"\[[^\]]*\]", "", s)) if f == "동력" else s   # noqa: E731
    ident = [" ".join(norm(f, _field(b, f) or "").split()) for _, b in _split(sec, 3) for f in ("유형", "동력")]
    return hashlib.sha1("\n".join(ident).encode("utf-8")).hexdigest()[:12]


def recorded_hash(text):
    """검수·리뷰 파일의 마지막 '투자포인트 해시: …' 값(재리뷰를 덧붙이면 그 뒤 값), 없으면 None."""
    hs = HASH_LINE.findall(text or "")
    return hs[-1] if hs else None


def _points(base):
    md = _read(base / "thesis.md")
    return points(md) if md is not None else []


def turnaround(md, loss):
    """적자 기업 순위(2026-12-08 IR 검증 D — 에스비비테크 OP -75억·LS티라유텍: '12~24개월 이익 기여'가 모두 0 이하라 순위가 안 갈린다).
    최근 4개 분기 영업적자면 '## 투자포인트 후보' 순위 근거에 흑자전환(손익분기)까지 필요한 개선 폭 중 메우는 비중을 쓴다."""
    cand = _find(_split(md, 2), "투자포인트 후보")
    if not loss or not cand or re.search(r"흑자\s?전환|손익분기|BEP", cand[1]):
        return []
    return [f"{WARN}thesis.md '## 투자포인트 후보': 최근 4개 분기 영업적자 — 순위 근거를 '흑자전환까지 필요한 개선 폭 중 이 후보가 메우는 비중'"
            "(고마진 부문 비중·고정비 레버리지)으로 쓴다. 저마진 매출 성장은 이익 경로 음수"]


def _loss(base):
    """quarterly.csv 마지막 행 op_ttm(빈칸이면 최근 4개 분기 op 합) < 0."""
    import csv
    f = base / "quarterly.csv"
    if not f.exists():
        return False
    rows = list(csv.DictReader(f.read_text(encoding="utf-8-sig").splitlines()))
    if not rows:
        return False
    try:
        ttm = rows[-1].get("op_ttm") or sum(float(r["op"]) for r in rows[-4:])
        return float(ttm) < 0
    except (KeyError, ValueError):
        return False


def _turnaround(base):
    md = _read(base / "thesis.md")
    return turnaround(md, _loss(base)) if md is not None else []


def _lost(base):
    """시니어 리뷰(2026-12-03): 훑기 노트의 '사라진 논리'가 논지·본문에 한 줄도 닿지 않았다(삼성SDI '2분기 흑자=관세 환급', 두산테스나 '배수 36~40배→19~28배').
    실패(과거 실수 되살리기 2026-12-08 — 경고로 내린 뒤 다시 빠졌다). skim_*.md가 없거나 사라진 논리 항목이 없으면 건너뛴다."""
    items = set()   # 훑기 몫 정독 RA 둘이 같은 논리를 적어도 한 번만(앞 20자), 하위 목록은 세지 않는다
    # 3차 감사: '- 없음' 줄을 항목으로 셌고, '사라진 논리'가 든 다른 제목('… 후보'·'논리의 흐름과 …')도 읽었다 — 제목이 '사라진 논리'인 절만
    # (훑기 노트는 '## 4. 사라진 논리'·'### 사라진 논리'처럼 번호·단계가 달라도 읽는다 — 못 읽으면 검사가 조용히 빠진다)
    for f in (base / "deep").glob("skim_*.md"):
        for m in re.finditer(r"^#{2,3} (?:\d+[.)]\s*)?사라진 논리[ \t]*\n(.*?)(?=^#|\Z)", f.read_text(encoding="utf-8"), re.S | re.M):
            items |= {x.strip()[:20] for x in _lost_items(m.group(1))}
    n = len(items)
    md = _read(base / "thesis.md")
    if not n or md is None:
        return []
    sec = next((b for h, b in _split(md, 2) if h == "사라진 논리"), None)   # thesis는 정확히 '## 사라진 논리'
    got = len(_lost_items(sec)) if sec else 0
    return [] if got >= n else [f"thesis.md: 훑기 노트의 사라진 논리 {n}개 중 {got}개만 판단 — '## 사라진 논리'에 항목마다 '- 논리: 지금도 유효/깨짐 — 근거' 한 줄"]


def _lost_items(text):
    """'- ' 첫 단계 항목 중 '없음'·'해당 없음' 줄을 뺀 것."""
    return [x for x in re.findall(r"^[-*]\s(\S.*)", text, re.M) if not re.match(r"(?:해당\s*)?없음(?:\W|$)", x.strip())]


def _challenge(base):
    md = _read(base / "challenge.md")
    if md is None:
        return ["challenge.md 없음 — 반박 위원(hg-challenger)이 반론 3~5개와 IR 질문을 쓴다"]
    probs = []
    # 피치 반려로 포인트가 바뀐 뒤의 '## 재반박' 반론은 상한에 세지 않는다(반영 줄 검사는 새 번호까지 받는다)
    rebuts = [b for h, b in _split(re.split(r"^## 재반박", md, maxsplit=1, flags=re.M)[0], 3) if h.startswith("반론")]
    if not 3 <= len(rebuts) <= 5:
        probs.append(f"challenge.md: '### 반론' 절이 {len(rebuts)}개 — 3~5개로 맞춘다")
    for i, b in enumerate(rebuts, 1):
        if not re.search(r"\d", b):
            probs.append(f"challenge.md: 반론 {i}에 숫자가 없다 — 숫자로 공격한다")
    ir = _find(_split(md, 2), "IR 질문")
    n = len(ITEM.findall(ir[1])) if ir else 0
    if not 3 <= n <= 10:
        probs.append(f"challenge.md: '## IR 질문' 번호 목록이 {n}개 — 3~10개로 맞춘다")
    return probs


def questions(md):
    """부록 '## 확인이 필요한 질문' — 이 검사는 여기 한 곳(style_lint structure·empty_headings에서 옮김, 2026-12-08).
    번호 줄 2개 이상: 한 문단에 '1) … 2) …'로 몰아 쓴 것은 번호 목록이 아니다."""
    ap = re.search(r"^# 부록", md, re.M)
    sec = _find(_split(md[ap.end():], 2), "확인이 필요한 질문") if ap else None
    if not sec:
        return ["report.md: 부록(# 부록)에 '## 확인이 필요한 질문' 소제목 없음 — IR 질문을 중요도 순으로 옮겨 적는다"]
    n = len(ITEM.findall(sec[1]))
    if n < 2:
        return [f"report.md: '확인이 필요한 질문'이 번호 목록이 아니다(번호 줄 {n}개) — 질문마다 한 줄씩 '1. …' '2. …'(중요도 순)"]
    return []


def _report(base):
    md = _read(base / "report.md")
    return ["report.md 없음"] if md is None else questions(md)


def _link(base):
    """시장 쟁점 ↔ 증권사 갈림. 소형주(파일 없음·갈림 비어 있음)는 건너뛴다."""
    f, md = base / "broker_views.json", _read(base / "thesis.md")
    if not f.exists() or md is None:
        return []
    issues = [str(x.get("쟁점", "")) for x in json.loads(f.read_text(encoding="utf-8")).get("갈림", [])]
    issues = [s for s in issues if s]
    sec = _find(_split(md, 2), "시장 쟁점")
    if not issues or not sec:
        return []
    text = sec[0] + sec[1]
    if any(s[:4] in text for s in issues):
        return []
    return [f"{WARN}thesis.md: '## 시장 쟁점'이 증권사 통합의 갈림 쟁점을 하나도 다루지 않는다 — 예: '{issues[0][:25]}'"]


def _answers(base):
    """반박 반영: challenge.md '### 반론 n'마다 thesis.md 한 줄에 '반론 n'과 받아들임|반박|일부가 같이 있어야 한다."""
    ch, md = _read(base / "challenge.md"), _read(base / "thesis.md")
    if ch is None or md is None:
        return []
    ns = re.findall(r"^### 반론\s*(\d+)", ch, re.M)
    return [f"thesis.md: 반론 {n} 처리 없음 — '반론 {n} — 받아들임|반박|일부 — 이유' 한 줄" for n in ns
            if not any(re.search(rf"반론\s*{n}(?!\d)", ln) and re.search("받아들임|반박|일부", ln) for ln in md.splitlines())]


def review_missing(code):
    """검수 반영 게이트(Word·PDF '_초안', --finish 공용). 빈 목록이면 '_초안'을 뗀다.
    이번 논지 메모 뒤에 쓴 factcheck*.md의 '## 심각'·'## 중간' 번호 항목마다 fixes.md에
    '- {factcheck stem}#{번호}: 고침|반박|보류 — 이유' 줄이 있어야 한다. 검수 파일이 없으면 ['검수 없음 …'].
    센터장 원고 리뷰 chief_review.md(2026-12-08, 같은 '## 심각'·'## 중간' 번호 형식)도 같은 방식으로 센다 — 검수를 대신하지는 않는다."""
    base = DATA / code
    th = base / "thesis.md"   # 옛 실행의 검수 파일이 남아 있어도 풀리지 않게 — 이번 논지 메모 뒤에 쓴 검수만 센다
    t0 = th.stat().st_mtime if th.exists() else 0
    cur = point_hash(_read(th) or "")
    # 산다 = thesis.md보다 나중에 썼거나, 파일의 마지막 '투자포인트 해시:' 줄이 지금 thesis의 투자포인트 해시와 같다(2차 감사: 재리뷰 뒤
    # 제목만 다듬거나 반론 반영 줄을 고쳐도 파일 시각 때문에 검수가 다시 무효가 됐다 — 해시는 ### 제목을 빼고 유형·동력 줄로 만든다)
    ok = lambda f: f.exists() and (f.stat().st_mtime > t0 or recorded_hash(_read(f)) == cur)   # noqa: E731
    allf = [f for f in [*base.glob("factcheck*.md"), base / "chief_review.md"] if f.exists()]
    # 원고 리뷰 뒤 투자포인트를 바꿨으면 옛 검수는 '재검토 한 쌍'이 살아 있을 때만 산다 — factcheck_rp.md(바뀐 절만 — 2라운드 factcheck_r2와
    # 이름을 나눈다) + chief_review.md 끝 '## 재리뷰'(2026-12-08 실행 전 감사: thesis를 고치면 검수·리뷰가 전부 무효가 되는데 재리뷰 절차가 없었다)
    cr = base / "chief_review.md"
    redo = ok(base / "factcheck_rp.md") and ok(cr) and re.search(r"^## 재리뷰", _read(cr), re.M)
    fcs = sorted(f for f in allf if redo or ok(f))
    stale = [f.name for f in allf if not ok(f)]
    if not any(f.name.startswith("factcheck") for f in fcs) or (stale and not redo):
        def reason(f):   # 3차 감사: 파일이 있는데 '검수 없음'으로 나와 원인을 못 찾았다 — 해시·시각 중 무엇이 틀렸나
            h = recorded_hash(_read(f))
            return f"{f.name}: " + (f"해시 {h} ≠ 지금 {cur}" if h else "해시 줄 없음") + "·thesis.md보다 먼저 씀"
        why = (f" — 투자포인트(유형·동력 줄)가 {', '.join(stale)} 때와 다르다: 투자포인트를 바꿨으면 바뀐 절만 다시 본 factcheck_rp.md와 센터장 chief_review.md 끝 "
               f"'## 재리뷰'(둘 다 첫머리에 `python thesis_check.py {code} --hash` 줄)가 있어야 옛 검수가 산다(이전 실행 파일이면 research.py --archive-run)") if stale else ""
        bad = "; ".join(reason(f) for f in allf if f.name in stale)
        if not any(f.name.startswith("factcheck") for f in fcs) and not any(f.name.startswith("factcheck") for f in allf):
            return [f"검수 없음 — 논지 메모 뒤에 쓴 factcheck*.md가 없다(이름: data/{code}/factcheck_r1a.md~factcheck_r1d.md, 2라운드 factcheck_r2.md){why}"]
        return [f"검수 무효({bad}){why}"]
    fixes = _read(base / "fixes.md") or ""
    done = set(re.findall(r"^-\s*(\S+#\d+):\s*(?:고침|반박|보류)\s*[—–-]+\s*\S", fixes, re.M))
    # '## 표지'(a 검수자가 표지를 2라운드로 짧게 본 절)도 센다 — 3차 감사: 표지 지적이 fixes.md 관문을 빠져나갔다
    need = [f"{f.stem}#{n}" for f in fcs for h, b in _split(_read(f), 2) if h.startswith(("심각", "중간", "표지"))
            for n in re.findall(r"^(\d+)\.\s", b, re.M)]
    dup = []  # 2026-12-08: 심각·중간·경미가 각각 1번부터 다시 매기면 fixes.md 한 줄이 두 항목을 처리한 것으로 셌다
    for f in fcs:
        ns = [n for h, b in _split(_read(f), 2) if h.startswith(("심각", "중간", "경미", "사소", "표지")) for n in re.findall(r"^(\d+)\.\s", b, re.M)]
        if d := sorted({n for n in ns if ns.count(n) > 1}, key=int):
            dup.append(f"{f.name}: 번호 {', '.join(d)} 중복 — 번호를 파일 전체에서 이어 매긴다(심각 1~ → 중간 → 경미 순으로 이어서)")
    return dup + [x for x in need if x not in done] + _chief_review_missing(base, fcs)


def _chief_review_missing(base, fcs):
    """센터장 원고 리뷰가 없으면 _초안(사용자 2026-12-08). pitch.md가 없는 옛 종목은 pitch_gate와 같은 기준으로 건너뛴다(_chief_review 경고)."""
    if not (base / "pitch.md").exists() or base / "chief_review.md" in fcs or lite():   # 가벼운 판은 원고 리뷰 단계가 없다
        return []
    return ["센터장 원고 리뷰 없음 — 논지 메모 뒤에 쓴 chief_review.md가 없다(hg-chief 원고 리뷰를 검수와 같은 때 받는다)"]


def lite():
    """가벼운 판 평가(research.py --finish --lite가 HG_LITE=1을 켠다): 원고 리뷰 요구를 빼고 결과물 이름에 '_lite'."""
    return os.environ.get("HG_LITE") == "1"


FIX_FORMAT = "- factcheck_r1a#1: 고침 — 이유"


def review_hint(code):
    """review_missing이 남은 항목이 있을 때 보여 줄 안내(빈 문자열이면 다 반영). 2026-12-08 덕산네오룩스: '#심각1'처럼 써서 안 읽혔다."""
    miss = review_missing(code)
    if not miss:
        return ""
    return (f"검수 반영(fixes.md) 빠짐 {len(miss)}개: {', '.join(miss)}\n"
            f"  형식: '{FIX_FORMAT}' 한 줄에 하나(처리어는 고침|반박|보류, 줄표 뒤에 이유). "
            "# 뒤에는 factcheck 파일 '## 심각'·'## 중간' 목록의 번호 숫자만 — '#심각1'·'#중간2'처럼 쓰면 읽히지 않는다")


def _chief_review(code):
    """pitch.md가 없는 옛 종목만: 센터장 원고 리뷰가 없으면 경고. 새 종목(pitch.md 있음)은 review_missing이 _초안으로 막는다."""
    base = DATA / code
    if (base / "pitch.md").exists() or (base / "chief_review.md").exists() or not any(base.glob("factcheck*.md")):
        return []
    return [f"{WARN}센터장 원고 리뷰(chief_review.md)가 없다 — 옛 종목(pitch.md 없음)이라 _초안 조건은 아니다"]


def pitch_gate(code):
    """피치 관문(코드 지도 A13) → (통과 여부, 메시지). pitch.md가 없는 옛 종목은 건너뛴다.
    본문 단계 직전에 research.py --numbers(--finish도 거친다)가 부른다 — thesis_check --plan은 피치보다 앞이라 여기서 못 막는다.
    chief_pitch.md의 마지막 '판정: 통과|반려' 줄을 본다. 1차 반려는 막고, 재심까지 반려면 '### 본문에서 고칠 것'을 안고 진행한다
    (hg-chief: 세 번째 심사는 없다)."""
    base = DATA / code
    if not (base / "pitch.md").exists():
        return True, ""
    cp = _read(base / "chief_pitch.md")
    if cp is None:
        return False, "pitch.md는 있는데 chief_pitch.md가 없다 — 센터장(hg-chief) 피치 심사 '통과' 뒤 본문으로"
    # '판정: 통과' · '**판정: 통과**' · '- 판정: 통과' · '판정: 반려 — 이유' · '판정: 통과(조건부)'(= 통과). 빈 양식 '판정: 통과 | 반려'는 판정이 아니다
    vs = re.findall(r"^\s*(?:[-*]\s+)?\**\s*판정\s*\**\s*[:：]\s*\**\s*(통과|반려)(?![^\n]*\|)", cp, re.M)
    if not vs:
        return False, "chief_pitch.md에 '판정: 통과' 또는 '판정: 반려' 줄이 없다 — 센터장 심사를 끝낸 뒤 본문으로"
    if vs[-1] == "통과":
        return True, ""
    if re.search(r"^##[^#\n]*재심", cp, re.M):   # '## 재심'·'## 2차 재심'·'## 재심(2차)'
        return True, "피치 재심도 반려 — chief_pitch.md '### 본문에서 고칠 것'을 본문 필수 수정으로 안고 진행(원고 리뷰에서 다시 본다)"
    return False, "센터장 피치 심사 반려 — chief_pitch.md 반려 지시대로 pitch.md·thesis.md를 고치고 재심('## 재심')을 받은 뒤 본문으로"


def _direct(code, plan):
    """직접 정독 표시 자료(정독 목록 A)를 쓰는 사람이 실제로 읽고 카드에 남겼나 — 애널리스트 몫과 산업 자료 담당 몫 모두.
    --plan(논지)에서도 산업 몫까지 본다(2026-12-08 실행 전 감사: 논지가 cards_industry.md를 재료로 쓰는데 마무리 때에야 잡혔다).
    부문 편([부문 … 산업])은 --plan에서 빼고 --finish에서 본다(2차 감사: 논지가 부문 편을 기다리면 임계 경로가 길어진다)."""
    from issue_cards import direct_unread
    from research import segment_ids
    rt = DATA / code / "reading_tasks.md"
    skip = segment_ids(rt.read_text(encoding="utf-8")) if plan and rt.exists() else set()
    miss = direct_unread(code, skip=skip)
    return [f"직접 정독 자료가 카드에 없음 {len(miss)}개: {', '.join(miss)} — 쓰는 사람이 전 쪽 읽고 그 카드 파일에 ID를 남긴다"
            "(읽고 쓸 게 없었으면 파일 끝 '## 안 쓴 자료'에 '- ID: 이유')"] if miss else []


def direct_cover(code):
    """직접 정독 편마다 카드(그 사람 몫 파일)의 인용 쪽 + '버린 쪽'(- 버린 쪽: R03-p12-20 — 이유)이 그 편의 맡은 쪽을 다 덮는가 — 경고만
    (2차 감사: ID 한 번만 적어도 '읽음'으로 통과했다. 직접 정독은 txt 전 쪽 + 고른 쪽 이미지라 쪽 이미지 커버리지에서 빠진다).
    맡은 쪽 = 정독 목록 줄의 '쪽 이미지 ID:쪽'(다른 회사 장을 뺀 산업 장), 없으면 전 쪽(txt 쪽 수, 없으면 source_ids 쪽 수)."""
    from page_images import pages_in, spec_pages
    from research import direct_card, direct_files, direct_ids, spans, txt_pages
    rt = DATA / code / "reading_tasks.md"
    if not rt.exists() or lite():   # 가벼운 판은 cards_analyst.md·cards_industry_*.md를 쓰지 않는다
        return []
    text = rt.read_text(encoding="utf-8")
    sid =DATA / code / "source_ids.json"   # 읽기만 — sources.source_ids는 파일을 다시 쓴다
    ids = json.loads(sid.read_text(encoding="utf-8")) if sid.exists() else {}
    out = []
    for k, m in direct_ids(text).items():
        cards = "".join(_read(f) or "" for f in direct_files(DATA / code / "deep", m))   # 산업 자료 담당은 cards_industry*.md 전부
        seen = {int(c.split("-p")[1]) for c in pages_in(cards) if c.split("-p")[0] == k}   # 인용 + 버린 쪽('R01-p3-5'·'I01-p3~5'도 쪽마다)
        ln = next((x for x in text.splitlines() if x.startswith(f"- [{k}]")), "")
        sp = re.search(rf"쪽 이미지 {k}:([\d,\-]+)", ln)
        tp = txt_pages(ids.get(k, {}).get("file", "")) if ids.get(k, {}).get("file") else None
        want = set(spec_pages(sp.group(1))) if sp else set(range(1, (tp[1] if tp else ids.get(k, {}).get("pages") or 0) + 1))
        if want - seen:
            gap = spans(sorted(want - seen))
            out.append(f"{WARN}직접 정독 {k}: {direct_card(m, k)}의 인용 쪽 + 버린 쪽이 {len(want)}쪽 중 {len(want - seen)}쪽을 덮지 않는다"
                       f"({gap}) — 읽고 쓴 쪽은 사실·숫자 줄 인용이 덮는다(버린 쪽에 적지 않는다). 쓸 게 없던 쪽만 카드 끝 '## 버린 쪽'에 "
                       f"'- 버린 쪽: {k}-p{gap.split(',')[0]} — 이유 한 줄'")
    return out


def _stale_map(base):
    """--plan: deep/issue_map_raw.md(카드를 모은 시각)가 카드 파일(deep/cards_*.md — 직접 정독 cards_analyst·cards_dart·cards_industry*와
    RA 카드)보다 오래되면 실패. 2차 감사: 카드가 늦게 나왔는데 옛 issue_map으로 논지를 썼다. 3차 감사: issue_map.md 시각으로 보니 --final만
    다시 돌려(모으기 없이) 넘었다 — 모은 시각(raw)으로 본다. raw가 아직 없으면 보지 않는다(카드 관문은 _direct)."""
    raw = base / "deep" / "issue_map_raw.md"
    newer = [f.name for f in sorted((base / "deep").glob("cards_*.md")) if raw.exists() and f.stat().st_mtime > raw.stat().st_mtime]
    return [f"deep/issue_map_raw.md가 {', '.join(newer)}보다 오래됐다 — `python issue_cards.py {base.name}` 다음 "
            f"`python issue_cards.py {base.name} --final`, 두 명령을 함께 다시 돌려라(--final만으로는 새 카드가 안 모인다)"] if newer else []


def _all(code, plan):
    """실패와 경고(WARN 접두)를 함께. plan=True(본문 전): report.md 부록 항목은 건너뛰고, challenge.md가 아직 없으면 반박 항목도 건너뛴다."""
    base = DATA / code
    if lite() and not plan:   # 가벼운 판 thesis는 형식이 다르다(덕산·두산테스나 --finish --lite 13개 잡음). 검수·리뷰 반영은 review_missing이 따로 센다
        return []
    ch = [] if plan and not (base / "challenge.md").exists() else _challenge(base)  # 논지 단계(②)에는 반박이 아직 없다
    th = _read(base / "thesis.md")
    from style_lint import point_count   # 투자포인트 개수는 style_lint 한 곳 — --finish에서는 style_lint.thesis_points가 본다
    cnt = point_count(th) if plan and th is not None else []
    return (_thesis(base) + _demand(base) + _points(base) + cnt + _turnaround(base) + _lost(base) + ch
            + ([] if plan else _report(base) + _answers(base) + _chief_review(code)) + _link(base) + _direct(code, plan)
            + (_stale_map(base) if plan else []) + direct_cover(code))


def check(code, plan=False):
    """실패만(종료코드 1). 경고는 warnings()."""
    return [p for p in _all(code, plan) if not p.startswith(WARN)]


def warnings(code, plan=False):
    """경고만(막지 않는다, 접두 뗀 글)."""
    return [p[len(WARN):] for p in _all(code, plan) if p.startswith(WARN)]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--hash" in sys.argv:   # 검수·센터장 리뷰 파일 첫머리에 이 줄을 그대로 적는다(review_missing이 읽는다)
        print(f"투자포인트 해시: {point_hash(_read(DATA / sys.argv[1] / 'thesis.md') or '')}")
        sys.exit(0)
    plan = "--plan" in sys.argv
    probs, warns = check(sys.argv[1], plan), warnings(sys.argv[1], plan)
    for p in probs:
        print("✗", p)
    for w in warns:   # 경고는 종료코드에 넣지 않는다(research --finish가 '[경고]' 줄을 모아 다시 보여 준다)
        print("[경고]", w)
    print(f"\n문제 {len(probs)}개" + ("" if probs else " — 통과") + (f", 경고 {len(warns)}개" if warns else ""))
    if "--plan" not in sys.argv and (hint := review_hint(sys.argv[1])):  # 알림만 — 종료코드에 넣지 않는다('_초안' 이름으로 이미 막는다)
        print("[알림]", hint)
    sys.exit(1 if probs else 0)

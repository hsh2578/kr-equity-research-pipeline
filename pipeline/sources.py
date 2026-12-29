"""출처 개념 한곳: 증권사 이름 목록, 리포트 잡음 필터, 리포트 파일명 해석, 종목 리포트 목록.

리포트 파일명 규칙: '{YYYY-MM-DD}_{증권사}_{제목}.pdf' (brokers/ 수집기가 만든다)
"""
import json
from collections import Counter
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"

# 본문·뉴스에서 증권사를 알아보는 짧은 이름(파일명의 '{이름}투자증권'·'{이름}증권'에서 접미사를 뗀 형태 포함)
BROKERS = ["하나", "리딩", "한양", "DS", "흥국", "NH", "스터닝", "현대차", "BNK", "부국", "삼성", "KB", "교보", "키움",
           "IBK", "iM", "아이엠", "한국투자", "한투", "신한", "LS", "유안타", "미래에셋", "SK", "한화", "대신", "메리츠", "유진",
           "상상인", "한국IR", "다올", "DB", "이베스트", "케이프", "유화", "카카오페이"]

# 정독 대상이 아닌 시황·데일리 자료(주간 산업 자료는 밸류 표가 있어 남긴다)
REPORT_NOISE = re.compile(r"데일리|Daily|시황|모닝|Morning|마감")


def broker(stem):
    """'2026-11-11_NH투자증권_제목' → ('2026-11-11', 'NH')"""
    d, b = (stem.split("_") + ["", ""])[:2]
    return d, re.sub(r"(투자)?증권$", "", b)


def company_pdfs(root):
    """root(data/reports/{종목}) 의 종목 리포트 PDF(산업 리포트·잡음·격리본 제외). index.json이 없으면 폴더의 PDF 전부."""
    root = Path(root)
    idx = root / "index.json"
    if idx.exists():
        files = [Path(r["file"]) for r in json.loads(idx.read_text(encoding="utf-8")) if r.get("kind") == "company"]
    else:
        files = sorted(root.glob("*.pdf"))
    return [f for f in files if f.exists() and not REPORT_NOISE.search(f.name)]


def source_ids(code):
    """자료마다 고정 ID → {"R03": {"file": 경로, "label": "KB증권 2026-10-13 「제목」", "pages": 쪽수|None}}.
    R=증권사 종목·산업 리포트, I=IR, S=증권신고서, D=DART 정기보고서. data/{코드}/source_ids.json에 저장하고,
    다시 부르면 기존 ID는 그대로 두고 새 자료만 다음 번호로 덧붙인다(노트·본문 인용이 깨지지 않게). 사라진 파일은 "missing": true."""
    base = DATA / code
    store = base / "source_ids.json"
    ids = json.loads(store.read_text(encoding="utf-8")) if store.exists() else {}
    name = json.loads((base / "meta.json").read_text(encoding="utf-8")).get("name", "") if (base / "meta.json").exists() else ""
    root = DATA / "reports" / name
    found = {"R": [], "I": [], "S": [], "D": []}
    idx = root / "index.json"
    for r in sorted(json.loads(idx.read_text(encoding="utf-8")) if idx.exists() else [], key=lambda r: (r.get("date", ""), r.get("file", ""))):
        f = Path(r["file"])
        if f.exists() and not REPORT_NOISE.search(f.name):
            found["R"].append((f, f"{r.get('broker', '')} {r.get('date', '')} 「{r.get('title', '')[:40]}」"))
    for f in sorted((root / "IR").glob("*.pdf")) if (root / "IR").exists() else []:
        found["I"].append((f, f"회사 IR {f.stem[:50]}"))
    for f in sorted((base / "sec").glob("*.md")):
        found["S"].append((f, f"증권신고서·투자설명서 {f.stem}"))
    for f in sorted((base / "doc_cache").glob("*.html")):
        found["D"].append((f, f"DART 정기보고서 {f.stem[:8]}"))
    known = {v["file"]: k for k, v in ids.items()}
    for pre, items in found.items():
        n = max([int(k[1:]) for k in ids if k[0] == pre], default=0)
        for f, label in items:
            if str(f) in known:
                continue
            n += 1
            pages = None
            if f.suffix.lower() == ".pdf":
                import fitz
                with fitz.open(f) as d:
                    pages = d.page_count
            ids[f"{pre}{n:02d}"] = {"file": str(f), "label": label, "pages": pages}
    for v in ids.values():
        v["missing"] = not Path(v["file"]).exists()
    if ids or store.exists():
        store.write_text(json.dumps(ids, ensure_ascii=False, indent=1), encoding="utf-8")
    return ids


DEEP_PAGES = 20   # 이 쪽수 이상인 종목 리포트는 심층(개시·연간 전망)으로 본다
LATEST_MAX = 10   # 정독 RA가 전 쪽 읽는 증권사 대표 리포트 상한(사용자 2026-12-03: 5→10 — 늘어나는 양은 RA 1명분, 증권사 통합 표가 전 쪽 카드로 채워진다) — 넘는 증권사는 정독 RA 훑기 몫이 의견·목표가·논리를 적는다
PERIODIC = re.compile(r"monthly|weekly|bi-weekly|월간|주간|데일리|daily|news ?flow|\bdata\s*$|데이터 ?업데이트", re.I)  # 정기 통계·뉴스 묶음은 산업 분석이 아니다
# 정기물 머리말(첫 쪽 앞 300자) — index 제목에 시리즈 머리말이 빠진 월보·주간지(대신 '2026.10월 월보'·하나 '반도체 및 소부장 Weekly')를
# ⑤ 앞 2편 순위에서 뒤로 미는 데만 쓴다. '지난 한 주간'·'2주간'은 기간 표현이라 뺀다
SERIAL_HEAD = re.compile(r"월보|주보|monthly|weekly|월간|(?<![\d한])(?<![\d한] )주간", re.I)
INDUSTRY_MIN_PAGES = 20  # 산업 정독 후보: 이 쪽수 이상(데이터 노트·짧은 코멘트가 아닌 업종 분석)
INDUSTRY_FULL_MAX = 150   # 이보다 긴 산업 리포트는 전 쪽 대신 목차·언급 쪽만(산일전기에서 언급 2쪽인 신한 745쪽이 전 쪽 정독에 뽑혔다 — 2026-12-03)
INDUSTRY_ANY_MIN_PAGES = 15   # 산업 리포트는 15쪽 이상만 후보(사용자 2026-12-03 — 짧은 코멘트·스팟은 산업 분석이 아니다)
INDUSTRY_SKIM_MAX = 10
EVENT_MAX, EVENT_BROKERS = 2, 3   # 업종 사건: 같은 주에 이 수 이상의 증권사가 제목에 새 낱말을 함께 쓴 짧은 산업 편
HIST_PER_BROKER = 3   # 같은 증권사 이전 리포트 첫 쪽 훑기 상한(최근 순) — 분기마다 1편이면 1년치   # 산업 훑기 상한('볼 쪽'만 읽는다)
STALE_MAX = 6   # 정독 기간 밖 증권사의 최신 리포트 훑기 상한
SHORT_PAGES = 3         # 이 쪽수 이하 종목 리포트는 코멘트 — 정독 대표로 고르지 않는다
# 이벤트 리포트: 실적 리뷰가 아니라 그 시점 회사에 일어난 일 — 같은 증권사 최신 리포트가 대신하지 못해 훑기에 남긴다(2026-12-03)
EVENT = re.compile(r"investor ?day|인베스터|NDR|탐방|지분|매각|인수|합병|증자|전환사채|\bCB\b|공급 ?계약|증설|분할|자사주|배당|상장|IPO", re.I)  # '수주'는 뺀다 — 수주 산업은 모든 리포트가 수주 이야기(산일전기)
VISIT = re.compile(r"탐방|NDR|기업방문|방문(?!객)", re.I)   # 탐방노트 — '방문객'(소비재 지표)은 아니다
REVIEW = re.compile(r"review|리뷰|preview|프리뷰|실적|[1-4]Q|분기", re.I)
# 정독 A의 종목 리포트 = 최신 숫자용 실적 코멘트 EARN_MAX편 + 12개월 안 주제 리포트(심층·테마·개시·자회사) THEME_MAX편 + 아직 없는 증권사 대표,
# 합쳐 LATEST_MAX 안(덕산네오룩스 2026-12-08: 날짜 위주로 8월 실적 코멘트 3편만 뽑히고 자회사·Black PDL·NR 심층이 빠졌다)
EARN_MAX = 2
THEME_MAX = 6
COMMENT = re.compile(REVIEW.pattern + r"|저평가|비중 ?확대|하방|주가|밸류|valuation|목표 ?주?가|컨센서스|코멘트|comment|data|데이터|동향|update",
                     re.I)   # 실적·주가·월간 데이터 코멘트형 제목
DEEP_TITLE = re.compile(r"\bNR\b|not ?rated|개시|initiat|심층|in-?depth|deep ?dive", re.I)
SEASON_DAYS = 7   # 다른 증권사 종목 리포트가 이 날수 안에 있으면 실적 시즌 리포트 — 시즌 밖에 낸 리포트가 주제 리포트일 가능성이 높다


def listed(q):
    """q가 국내 상장 종목인지 확인하는 자리. 공개판은 외부 사이트 조회를 뺐다 — None(확인 못 함)이면 언급 쪽 비율로 판단한다."""
    return None


def other_company(r, name, code=""):
    """다른 회사 리포트에 이 종목이 스친 것인가. ① 제목에 다른 상장사 코드(KB '2차전지 (251050)' 같은 업종 코드는 상장사가 아니라 통과)
    ② '[2차전지] 포스코퓨처엠 - …'·'[포스코퓨처엠/매수]'·'… : [2차전지] 엘앤에프 Investor Day'처럼 꼬리표 뒤 첫 낱말이 다른 상장사
    ③ (확인 못 할 때) 제목이 '다른회사: …' 꼴이고 본문 언급 쪽이 절반 미만."""
    t = r.get("title", "")
    own = name.replace(" ", "") in t.replace(" ", "")
    n = r.get("n_pages")
    if not n and r.get("file") and Path(r["file"]).exists():  # 쪽수가 없는 행(증권사 통합 검사가 index.json을 바로 읽을 때)은 PDF에서 센다
        import fitz
        with fitz.open(r["file"]) as d:
            n = len(d)
    minor = len(r.get("pages") or []) < 0.5 * max(n or 0, 1)   # 이 종목 언급 쪽이 절반 미만
    # 해외 종목('CATL(3750.HK)', 'Fluence Energy(FLNC.US)')·상장 전 회사('[IPO/스몰캡]제이앤티지')·ETF 소개('[New K-ETF]')
    if not own and re.search(r"\(\w+\.(?:US|HK|JP|T|TW|SS|SZ|O|N|L|DE|PA)\)|\bIPO\b|K-ETF|비상장", t):
        return True
    for c in re.findall(r"[(\[]\s*A?(\d{6})", t):
        if c != code and listed(c):
            return True
    for w in re.findall(r"\[([^\]/]+)/|\]\s*([^\s\[\]:：/(-]+)", t):
        w = (w[0] or w[1]).strip()
        if w and minor and name.replace(" ", "") not in w.replace(" ", "") and w not in name and listed(w):   # 비교 리포트가 이 종목을 절반 넘게 다루면 남긴다
            return True
    m = re.match(r"\s*(?:\[[^\]]*\]\s*)?([^\s:：(\[]+)\s*(?:[:：(]|\s[-–]\s)", t)
    head = m.group(1) if m else ""
    if not head or head[0].isdigit() or name.replace(" ", "") in head.replace(" ", "") or head in name:
        return False
    if listed(head) is False:   # 상장사가 아님이 확인된 낱말('미디어(Overweight) :' 같은 업종 이름)
        return False
    return minor


# 같은 리포트의 판 표시 — 신한 「병목은 남고 가격은 리셋」 (상세 Ver.)·(요약 Ver.)이 산업 정독 두 자리를 차지했다(동성화인텍 2026-12-19)
VERSION = re.compile(r"[(\[]\s*(?:상세|요약|핵심|전체|풀|full|short)\s*(?:ver(?:sion)?\.?|버전|판|본)?\s*[)\]]", re.I)
CHAPTER_MIN = 3   # 이 종목 절이 이 쪽수 이상이면 '이 종목 장이 따로 있는' 산업 편
KW_MIN = 3        # 부문 키워드가 본문에 이만큼 나와야 그 부문을 다룬 편(한두 번은 스친 것)
KW_PAGES = 8      # 수백 쪽 편의 '읽을 쪽'에 더하는 부문 키워드 쪽 상한(종목 언급 쪽 상한 cap과 따로)


SEG_MIN = 20   # 매출 비중(%) — 이 부문은 산업 리포트 1편을 따로 읽는다
SEG_LINE = re.compile(r"^\s*[-*]\s*부문\s*[:：]\s*(.+?)\s*\|\s*매출 비중\s*([\d.]+)\s*%\s*\|\s*키워드\s*[:：]\s*(.+?)\s*$", re.M)


def segments(code):
    """주 애널리스트 ①-a deep/analyst_primary.md '## 사업 구성'의 '- 부문: {이름} | 매출 비중 {n}% | 키워드: {업종 이름들}' 줄
    → [(부문, 비중, [키워드…])]. 부문 비중은 사업보고서 매출 표마다 꼴이 달라 코드로 못 읽는다 — 애널리스트가 이 한 줄로 넘긴다."""
    f = DATA / code / "deep" / "analyst_primary.md"
    if not f.exists():
        return []
    return [(m.group(1), float(m.group(2)), m.group(3).replace(",", " ").replace("·", " ").split())
            for m in SEG_LINE.finditer(f.read_text(encoding="utf-8-sig"))]


def prefiltered_heads(name, since, asof):
    """find_reports.prefilter가 받기 전에 뺀 산업 후보(data/reports/{종목}/prefiltered.json)의 시리즈 머리(증권사, 제목 앞머리)."""
    f = DATA / "reports" / name / "prefiltered.json"
    rows = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    return [(r["broker"], re.split(r"[:：]|\s[-–]\s", r.get("title", ""))[0].strip())
            for r in rows if r.get("kind") == "industry" and since <= r.get("date", "") <= asof]


def industry_events(rows, hot, since):
    """[(낱말, [리포트…])] — since 뒤 5일 안에 증권사 EVENT_BROKERS곳 이상이 제목에 함께 쓴 낱말 중 그전 리포트 제목에 없던 것.
    쪽수가 짧아 산업 정독에서 빠지는 업종의 큰 사건(한중 FTA 타결)을 찾는다. rows = 산업 편 전부, hot = 이 종목·업종을 다룬 편인가."""
    from datetime import date
    day = lambda r: date.fromisoformat(r["date"])  # noqa: E731
    words = {}
    for r in sorted(rows, key=day):
        for w in set(re.findall(r"[A-Z]{3,}|[가-힣]{3,}", r.get("title", "").upper())):
            words.setdefault(w, []).append(r)
    out = []
    for w, rs in words.items():   # rs는 날짜순 — 첫 등장부터 5일
        g = [r for r in rs if (day(r) - day(rs[0])).days <= 4 and hot(r)]
        if rs[0]["date"] >= since and len({r["broker"] for r in g}) >= EVENT_BROKERS:
            out.append((w, g))
    return sorted(out, key=lambda x: (len({r["broker"] for r in x[1]}), x[1][-1]["date"]), reverse=True)


def reading_split(code, asof, release, latest_max=None):
    """읽을 리포트 선정(스킬 3절, 사용자 결정 2026-12-03: 필요한 것만 — 정독·훑기 모두 불필요한 리포트를 읽지 않는다).
    release = 최근 실적 발표일(YYYY-MM-DD). 반환 키:
      "latest": 증권사 대표 리포트 정독(발표 뒤 4쪽 이상 중 가장 긴 것 — 짧은 코멘트가 실적 분석을 밀어내지 않게), 발표 뒤·긴 순 상한 LATEST_MAX
      "deep": 1년 안 20쪽 이상 종목 리포트 최대 2편, "ircouncil": IR협의회 최신 1편
      "industry": 산업 정독 3편(20쪽 이상, 후보는 15쪽 이상·정기 시리즈 제외) — 이 종목이 2쪽 이상 나오는 것만,
        12개월 안 2편 미만이면 업종 키워드 리포트로 대체(fallback). 앞 2편은 증권사별 최신 편끼리 이 종목 언급 쪽이 많은 순·증권사 분산(150쪽 넘으면 research.py가 목차·언급 쪽만 읽게), 3번째는 이 종목을 가장 깊이 다룬 1편,
        그 뒤 매출 20% 넘는 부문(segments)마다 아직 그 부문 키워드 편이 없으면 최신 1편(segment — 언급 수와 상관없이)
      "helpers": 훑기 — 정독 밖 증권사의 대표, 대표 뒤 최신 코멘트, 이벤트 리포트, 같은 증권사 12개월 안 이전 리포트(증권사당 HIST_PER_BROKER편,
        첫 쪽에 이 종목 — 첫 쪽만), 산업 훑기(2쪽 이상 언급, fallback이면 업종 키워드도; 상한 INDUSTRY_SKIM_MAX) — why로 표시
      "old": 목록만(why = 뺀 이유), "notes": 기간을 넓힌 기록.
    기간은 최소 편수를 채울 때까지 넓힌다: 종목 6→12→18개월(증권사 3곳), 산업 정독 6→12→18개월(2편), 산업 훑기 3→6→12개월(3편)."""
    from datetime import date, timedelta
    base = DATA / code
    name = json.loads((base / "meta.json").read_text(encoding="utf-8")).get("name", "")
    rep = DATA / "reports" / name
    idx = rep / "index.json"
    rows = [r for r in (json.loads(idx.read_text(encoding="utf-8")) if idx.exists() else [])
            if r.get("date", "") <= asof and Path(r["file"]).exists() and not REPORT_NOISE.search(Path(r["file"]).name)]
    seen_t = set()  # 같은 리포트가 종목 폴더와 공용 폴더(_pool)에 두 번 수집된 경우
    key = lambda r: (r["date"], r.get("broker", ""), r.get("title", ""))   # 증권사까지 — 다른 증권사가 같은 날 같은 제목(예: 실적 리뷰)을 낼 수 있다
    rows = [r for r in rows if not (key(r) in seen_t or seen_t.add(key(r)))]
    ids = {v["file"]: (k, v.get("pages") or 0) for k, v in source_ids(code).items()}
    for r in rows:
        r["id"], r["n_pages"] = ids.get(r["file"], ("", 0))
        # 업종 꼬리표로 시작하고 제목에 종목명이 없는 15쪽 이상 '종목' 리포트는 산업 리포트(NH 「[로보틱스] THE HUMANOIDS」 176쪽이 삼현 심층으로 들어갔다)
        if r["kind"] == "company" and r["n_pages"] >= 15 and name not in r.get("title", "") and r.get("title", "").startswith("[") \
                and len(r.get("pages") or []) < 0.5 * r["n_pages"]:   # 약칭('현대차')으로 쓴 종목 심층은 종목 리포트로 남긴다
            r["kind"] = "industry"
    same_doc = lambda r: (r["date"], r.get("broker", ""), re.sub(r"\W", "", VERSION.sub("", r.get("title", ""))))
    full = {}   # 같은 날·같은 증권사·같은 제목(판 표시만 다름)은 가장 긴 편 하나
    for r in rows:
        if r["n_pages"] > full.setdefault(same_doc(r), r)["n_pages"]:
            full[same_doc(r)] = r
    short = [dict(r, why="같은 리포트의 짧은 판") for r in rows if full[same_doc(r)] is not r]
    rows = [r for r in rows if full[same_doc(r)] is r]
    kwf = rep / "keywords.json"
    kws = json.loads(kwf.read_text(encoding="utf-8")).get("kw", []) if kwf.exists() else []
    sector = re.compile("|".join(map(re.escape, kws)), re.I) if kws else None
    d = date.fromisoformat(asof)
    ago = lambda days: str(d - timedelta(days=days))
    m3, m6, y1 = ago(92), ago(183), ago(365)
    notes = []

    def widen(label, steps, enough):  # 최소 편수를 채우는 가장 짧은 기간
        for k, (lab, since) in enumerate(steps):
            if enough(since) or k == len(steps) - 1:
                if k:
                    notes.append(f"{label}: {steps[0][0]} 안 자료가 모자라 {lab}로 넓힘 — 오래된 것은 구조·논리 근거로, 숫자는 최신 확인")
                return since

    other = {id(r): other_company(r, name, code) for r in rows}
    comp_all = sorted((r for r in rows if r["kind"] == "company"), key=lambda r: r["date"], reverse=True)
    irc = sorted((r for r in comp_all if "IR협의회" in r.get("broker", "")), key=ai_report)   # 사람이 쓴 편 먼저(최신순 유지)
    comp_all = [r for r in comp_all if r not in irc and not other[id(r)]]
    since_c = widen("종목 리포트", [("6개월", m6), ("12개월", y1), ("18개월", ago(548))],
                    lambda s: len({r["broker"] for r in comp_all if r["date"] >= s}) >= 3)
    comp = [r for r in comp_all if r["date"] >= since_c]
    out = {"ircouncil": irc[:1], "latest": [], "deep": [], "industry": [], "helpers": [], "old": [], "notes": notes}
    by = {}
    for r in comp:
        by.setdefault(r["broker"], []).append(r)   # 증권사별 최신순

    def main_of(rs):
        post = [r for r in rs if r["date"] >= release and r["n_pages"] > SHORT_PAGES]
        long_ = [r for r in rs if r["n_pages"] > SHORT_PAGES]
        return max(post, key=lambda r: r["n_pages"]) if post else (long_ or rs)[0]
    mains = {b: main_of(rs) for b, rs in by.items()}
    order = sorted(mains, key=lambda b: (mains[b]["date"] >= release, mains[b]["n_pages"], mains[b]["date"]), reverse=True)
    latest_max = latest_max or LATEST_MAX
    out["latest"] = [mains[b] for b in order[:min(EARN_MAX, latest_max)]]   # 최신 숫자용 실적 코멘트
    taken = {r["file"] for r in out["latest"]}
    out["deep"] = [r for r in sorted(comp_all, key=lambda r: -r["n_pages"]) if r["n_pages"] >= DEEP_PAGES and r["date"] >= y1 and r["file"] not in taken][:2]
    taken |= {r["file"] for r in out["deep"] + out["ircouncil"]}

    # 주제 리포트: 12개월 안, 4쪽 이상, 제목이 실적·주가 코멘트형이 아닌 것. 실적 시즌 밖(또는 NR·개시·심층) → 쪽수 많은 순 → 최신,
    # 앞서 고른 것과 제목이 겹치면(같은 주제) 빼고 증권사당 2편까지. 증권사 대표(실적 시즌 리포트)는 위·아래 몫이라 후보가 아니다
    def season(r):
        d0 = date.fromisoformat(r["date"])
        return any(x["broker"] != r["broker"] and abs((date.fromisoformat(x["date"]) - d0).days) <= SEASON_DAYS for x in comp_all)
    mains_f = {m["file"] for m in mains.values()}
    cand = sorted((r for r in comp_all if r["date"] >= y1 and r["n_pages"] > SHORT_PAGES and r["file"] not in taken | mains_f
                   and not COMMENT.search(r.get("title", ""))),
                  key=lambda r: (season(r) and not DEEP_TITLE.search(r.get("title", "")), -r["n_pages"]))   # comp_all은 최신순 — 안정 정렬
    seen = [_bg(r.get("title", ""), name, code) for r in out["latest"] + out["deep"]]
    theme, per = [], Counter()
    for r in cand:
        if len(theme) >= min(THEME_MAX, latest_max - len(out["latest"])):
            break
        t = _bg(r.get("title", ""), name, code)
        # 제목에 회사 이름 말고 글자가 없으면 주제를 모른다. 겹침 기준은 same_story와 같다
        if not t or per[r["broker"]] >= 2 or any(len(t & s) / max(1, len(t | s)) >= 0.35 for s in seen):
            continue
        r["theme"] = True
        theme.append(r)
        seen.append(t)
        per[r["broker"]] += 1
    taken |= {r["file"] for r in theme}
    have = {r["broker"] for r in out["latest"] + out["deep"] + theme}
    for b in order:   # 남는 몫은 아직 정독에 없는 증권사의 대표(증권사 통합 표의 전 쪽 카드)
        if len(out["latest"]) + len(theme) >= latest_max:
            break
        if b not in have and mains[b]["file"] not in taken:
            out["latest"].append(mains[b])
            taken.add(mains[b]["file"])
    for r in out["latest"]:
        r["after_release"] = r["date"] >= release
    out["deep"] += theme
    # ⑥의 탐방·NDR·방문 리포트는 애널리스트 직접 정독(visit) — 탐방을 못 하는 우리에게 '새로 들어가는 것'의 원천(스킬 reading.md 3c-2).
    # 애널리스트 몫이 늘지 않게 ④ 상한(심층 2 + THEME_MAX)의 남은 칸 안에서만
    room = 2 + THEME_MAX - len(out["deep"])
    for r in out["latest"]:
        if room > 0 and VISIT.search(r.get("title", "")):
            r["visit"] = True
            room -= 1
    # ④가 2편 미만이면 ⑥에서 긴 편부터 애널리스트 몫으로(fill) — 애널리스트 종목 리포트 정독이 ④ + 탐방 + 보충으로 2편이 되게(메인 지정을 코드로)
    need = 2 - len(out["deep"]) - sum(bool(r.get("visit")) for r in out["latest"])
    for r in sorted((r for r in out["latest"] if not r.get("visit")), key=lambda r: -r["n_pages"])[:max(0, need)]:
        r["fill"] = True
    skim = []
    for b in order:
        rs = by[b]
        if mains[b]["file"] not in taken:
            mains[b]["over_cap"] = True   # 정독 상한 밖 증권사의 대표 — 정독 RA 훑기 몫이 추정까지 적는다(증권사 통합 재료)
            skim.append(mains[b])
        if rs[0] is not mains[b] and rs[0]["date"] > mains[b]["date"] and rs[0]["file"] not in taken:   # 심층으로 뽑힌 것은 두 번 읽지 않는다
            rs[0]["why"] = "대표 뒤 최신 코멘트"
            skim.append(rs[0])
        for r in rs:   # 이벤트 리포트는 같은 증권사라도 남긴다 — 이 종목 이야기인지 확인(제목에 이름 또는 첫 쪽 언급)
            if r["file"] not in taken and r not in skim and EVENT.search(r.get("title", "")) and not REVIEW.search(r.get("title", "")) \
                    and (name in r.get("title", "") or 1 in (r.get("pages") or [])):
                r["why"] = "이벤트"
                skim.append(r)
    taken |= {r["file"] for r in skim}

    # 산업: 산업 자체를 분석하려고 읽는다(사용자 2026-12-03). 업종 키워드(keywords.json — 메인 세션이 --kw로 정함)가 제목에 있거나
    # 이 종목이 2쪽 이상 나오는 것만. 정기물·다른 회사 리포트는 뺀다
    # 정기 시리즈: 같은 증권사가 같은 앞머리('반도체/소부장(Overweight):')로 3번 이상 — 제목에 Weekly가 없어도 주간 자료다(하나증권, 두산테스나).
    # 정독 후보에서 빼고, 훑기에는 시리즈의 최신 1편만
    head = lambda r: (r["broker"], re.split(r"[:：]|\s[-–]\s", r.get("title", ""))[0].strip())
    cnt = Counter(head(r) for r in rows if r["kind"] == "industry" and r["date"] >= m6)
    cnt.update(prefiltered_heads(name, m6, asof))   # 받기 전에 뺀 시리즈 편도 센다 — 안 세면 남긴 최신 1편이 정독 후보로 올라간다
    series_new = {}
    for r in sorted(rows, key=lambda r: r["date"], reverse=True):
        if r["kind"] == "industry" and cnt[head(r)] >= 3:
            series_new.setdefault(head(r), r["file"])

    def periodic(r):
        return bool(PERIODIC.search(r.get("title", ""))) or (cnt[head(r)] >= 3 and series_new.get(head(r)) != r["file"])

    def serial(r):   # 첫 쪽 머리(빈 쪽 건너뜀)에 정기물 표시 — 제목 PERIODIC으로 못 잡은 편
        first = next((t for t in _body(r) if t.strip()), "")
        return bool(SERIAL_HEAD.search(re.sub(r"\s+", " ", first).strip()[:300]))

    def relevant(r):
        return r["kind"] == "industry" and not other[id(r)] and not periodic(r) and r["n_pages"] >= INDUSTRY_ANY_MIN_PAGES \
            and (len(r.get("pages") or []) >= 2 or bool(sector and sector.search(r.get("title", ""))))
    ind = sorted((r for r in rows if relevant(r) and r["file"] not in taken), key=lambda r: r["date"], reverse=True)
    # 정독 후보 순서: 이 종목이 2쪽 이상 나오는 것(이 종목이 속한 산업 부분을 실제로 다룬 증거) → 최신,
    # 모자라면 업종 키워드 우선순위(메인 세션이 구체적인 것부터: 두산테스나 '후공정 OSAT 비메모리 소부장') → 최신.
    # 제목 키워드만으로 고르면 산일전기에서 '[반도체/전력기기] ASIC 수요'(언급 0쪽)가 'DS 전력 공급의 조건'(언급 11쪽)을 밀어냈다
    rank = lambda r: (len(r.get("pages") or []) < 2, 0 if len(r.get("pages") or []) >= 2 else
                      next((k for k, w in enumerate(kws) if w.lower() in r.get("title", "").lower()), len(kws)))
    big = sorted((r for r in ind if r["n_pages"] >= INDUSTRY_MIN_PAGES and cnt[head(r)] < 3), key=rank)   # ind는 최신순 — 안정 정렬
    # 이 종목을 다룬(2쪽 이상 나오는) 산업 리포트가 12개월 안에 2편 이상이면 그것만 읽는다(사용자 2026-12-03 — 업종 키워드를 잘못 정해도
    # 엉뚱한 리포트가 안 들어온다: CJ ENM에 K-pop 리포트가 섞였다). 그래도 모자랄 때만 업종 키워드 리포트로 채운다(라온로보틱스)
    cover = lambda r: len(r.get("pages") or []) >= 2
    # 쪽마다 한 번씩만 나오면(언급 수 hits ≤ 언급 쪽 수) 표·목록 한 줄 — 순위를 맨 뒤로(덕산네오룩스: 반도체 리포트 신한 「Upgrade!(폼팩터, 메모리 CapEx)」
    # 54쪽에 2쪽·2번이 증권사 최신이라 정독 맨 앞에 왔다). hits가 없으면 판단하지 않는다
    weak = lambda r: r.get("hits") is not None and r["hits"] <= len(r.get("pages") or [])
    fallback = sum(cover(r) and r["date"] >= y1 for r in big) < 2
    if fallback:
        notes.append("산업 리포트: 이 종목을 다룬 산업 리포트가 12개월 안에 2편 미만 — 업종 리포트로 대체(산업 장 위주로 읽는다)")
        since_i = widen("산업 정독", [("6개월", m6), ("12개월", y1), ("18개월", ago(548))], lambda s: sum(r["date"] >= s for r in big) >= 2)
    else:
        ind = [r for r in ind if cover(r)]
        big = [r for r in big if cover(r)]
        newest = {}
        for r in sorted(big, key=lambda r: (serial(r), weak(r))):   # 정기물은 그 증권사의 '새 전망'이 아니다 — big은 최신순 — 증권사마다 가장 최근 산업 리포트(같은 증권사의 옛 전망은 새 전망이 대체), 표 한 줄 언급은 뒤로
            newest.setdefault(r["broker"], r)
        # 증권사별 최신 편끼리 이 종목을 많이 다룬 순(같으면 최신 — 안정 정렬). 최신순만 보면 언급 2쪽인 신한 745쪽이 뽑혔다(산일전기 2026-12-03)
        big.sort(key=lambda r: (weak(r), r is not newest[r["broker"]], -len(r.get("pages") or [])))
        since_i = widen("산업 정독", [("6개월", m6), ("12개월", y1)], lambda s: sum(r["date"] >= s for r in big) >= 2)
    big.sort(key=serial)   # 정기물(월보·주간)은 앞 2편 순위에서 뒤로 — 정기물밖에 없으면 그대로 들어간다(SNT모티브 R473·원익머트리얼즈 R790)
    pick, brokers = [], set()
    for r in big:   # 앞 2편: 위 순서(언급 많은 순, 대체면 업종 키워드 순)대로, 서로 다른 증권사
        if r["date"] >= since_i and r["broker"] not in brokers and len(pick) < 2:
            pick.append(r)
            brokers.add(r["broker"])
    cand = [r for r in big if r not in pick and r["date"] >= since_i]
    rest = [r for r in cand if not weak(r) and r["date"] >= m3] or [r for r in cand if not weak(r)] or [r for r in cand if r["date"] >= m3] or cand
    rest = [r for r in rest if not any(r["broker"] == p["broker"] and r["date"] < p["date"] for p in pick)] or rest  # 같은 증권사의 옛 전망은 새 전망이 대체
    rest = [r for r in rest if not serial(r)] or rest   # 정기물(월보·주간)은 아닌 편이 없을 때만(원익머트리얼즈 R755·R790 하나 Weekly)
    if rest:
        pick.append(max(rest, key=lambda r: (len(r.get("pages") or []), r["date"])))  # 3번째: 이 종목을 가장 깊이 다룬 1편
    # 전 쪽 정독(앞 2편 중 150쪽 이하)이 이 종목을 제대로 다루지 않으면(종목 장도 없고 언급 쪽도 1/5 미만) 이 종목 장이 따로 있는 12개월 안
    # 편 중 그 장의 비중이 가장 큰 것을 셋째 자리에 — 동성화인텍: 보냉재만 다룬 DS 43쪽(종목 장 6쪽)이 6개월 밖이라 훑기로 밀렸다.
    # 편수를 늘리지 않게 셋째 자리를 바꾸고, 철 지난 실적 리뷰·프리뷰는 쓰지 않는다
    chapter = lambda r: sum(w == code for w in _who(_body(r), name, code)) if r["n_pages"] <= INDUSTRY_FULL_MAX else 0  # noqa: E731
    if not any(chapter(r) >= CHAPTER_MIN or len(r.get("pages") or []) >= r["n_pages"] / 5 for r in pick[:2] if r["n_pages"] <= INDUSTRY_FULL_MAX):
        own = [(n, r) for r in ind if cover(r) and r["date"] >= y1 and not REVIEW.search(r.get("title", "")) and (n := chapter(r)) >= CHAPTER_MIN]
        if own:
            n, r = max(own, key=lambda x: (x[0] / x[1]["n_pages"], x[1]["date"]))
            r["chapter"] = n
            pick[2:] = [r]
    # 매출 SEG_MIN% 넘는 부문마다 그 부문 키워드의 최신 산업 리포트 1편 — 이 종목 언급 수와 상관없이(2026-12-08 사례: 둘째 부문이 매출 38%인데
    # 그 업종 리포트에 회사 이름이 없어 산업 정독이 첫 부문 리포트뿐이었다). 이미 고른 편 제목에 그 키워드가 있으면 더하지 않는다
    for seg, share, words in segments(code):
        hit = lambda r: any(w.lower() in r.get("title", "").lower() for w in words)  # noqa: E731
        if share < SEG_MIN or not words or any(hit(r) for r in pick):
            continue
        cs = [r for r in rows if r["kind"] == "industry" and not other[id(r)] and not periodic(r)
              and INDUSTRY_ANY_MIN_PAGES <= r["n_pages"] <= INDUSTRY_FULL_MAX   # 수백 쪽 연간 전망은 키워드 쪽도 흩어진다(2차 감사)
              and r["date"] >= y1 and r["file"] not in taken and r not in pick and hit(r)]
        if cs:
            # 본문이 부문 키워드를 가장 여럿 다루는 편만 — 제목의 '조선'만 맞은 해운 전망(대신, 보냉재 언급 0)이 보냉재 부문 편으로 뽑혔다
            found = {id(r): [w for w in words if "\f".join(_body(r)).lower().count(w.lower()) >= KW_MIN] for r in cs}
            best = max(map(len, found.values()))
            cs = [r for r in cs if len(found[id(r)]) == best]
            # 3개월 안 우선 → 그 부문 키워드가 제목·앞쪽(txt 첫 5쪽)에 많이 나오는 편 → 최신. 제목에 키워드 한 번 스친 종합 전망이 전문 리포트를 밀어내지 않게
            r = max(cs, key=lambda r: (r["date"] >= m3, _kw_score(r, words), r["date"]))
            r["segment"] = seg
            pick.append(r)
            if miss := [w for w in words if w not in found[id(r)]]:
                notes.append(f"산업 리포트: 부문 '{seg}' 편({r['broker']} {r['date']}) 본문에 키워드 '{' '.join(miss)}'가 거의 없다(제목으로만 맞음) — find_reports.py --kw로 더 받고 --tasks")
        else:
            notes.append(f"산업 리포트: 매출 {share:g}% 부문 '{seg}'(키워드 {' '.join(words)})의 12개월 안 산업 리포트 없음 — find_reports.py --kw로 받고 --tasks")
    out["industry"] = pick
    taken |= {r["file"] for r in pick}
    # 종목 리포트보다 늦게 나온 같은 증권사 산업 편에 이 종목 의견(목표주가·투자의견)이 있으면 증권사마다 최신 1편을 ⑥에 — 쪽수 하한 없이
    # (신한 2026-11-23 10쪽에 새 목표가가 있는데 8월 리포트 값을 최신으로 썼다 — 동성화인텍 2026-12-19)
    last = {}
    for r in comp_all:   # 최신순
        last.setdefault(r["broker"], r["date"])
    later = {}
    for r in sorted((r for r in rows if r["kind"] == "industry" and r.get("pages") and not other[id(r)]), key=lambda r: r["date"], reverse=True):
        if r["date"] > last.get(r["broker"], "9") and r["broker"] not in later and _opinion(r, name, code):
            later[r["broker"]] = r
    for r in later.values():
        if r["file"] not in taken:
            r["opinion"], r["after_release"] = True, r["date"] >= release
            out["latest"].append(r)
            taken.add(r["file"])
    since_s = widen("산업 훑기", [("3개월", m3), ("6개월", m6), ("12개월", y1)],
                    lambda s: sum(r["date"] >= s and r["file"] not in taken for r in ind) >= 3)
    # 훑기는 이 종목이 1쪽 이상 나오거나, 4쪽 이상 업종 리포트(제목에 업종 키워드)만 — 1~3쪽 스팟 코멘트·캘린더는 뺀다.
    # 이 종목 언급만 보면 업종 리포트에 이름이 잘 안 나오는 중소형주(두산테스나)의 소부장 연간전망이 빠진다
    def skim_ok(r):
        return cover(r) or (fallback and (bool(r.get("pages")) or bool(sector and sector.search(r.get("title", "")))))
    seen_k, ind_skim = set(), []
    for r in ind:
        if not skim_ok(r):
            continue
        k = (r["broker"], re.sub(r"\W", "", r.get("title", ""))[-20:])   # 같은 증권사·같은 제목(요약판·전체판)은 1편
        if r["file"] in taken or r["date"] < since_s or k in seen_k or any(r["broker"] == p["broker"] and k[1] == re.sub(r"\W", "", p.get("title", ""))[-20:] for p in pick):
            continue
        seen_k.add(k)
        ind_skim.append(r)
    ind_skim = ind_skim[:INDUSTRY_SKIM_MAX]
    # 정독 기간(since_c) 밖 증권사의 12개월 안 최신 1편 — 발표 뒤 리포트가 없으면 A⑥이 8월 3편뿐이고 BNK·SK·키움·교보·하나가 어디에도 없었다(덕산네오룩스)
    stale = {}
    for r in comp_all:   # 최신순
        if r["broker"] not in by and r["date"] >= y1:
            stale.setdefault(r["broker"], r)
    stale = [r for r in stale.values() if r["file"] not in taken][:STALE_MAX]   # 최신 편이 심층으로 뽑힌 증권사는 빼기
    for r in stale:
        r["why"] = "상한 밖 증권사 최신"
    taken |= {r["file"] for r in ind_skim + stale}
    hot = lambda r: not other[id(r)] and not periodic(r) and bool(r.get("pages") or (sector and sector.search(r.get("title", ""))))  # noqa: E731
    events, covered = [], set()
    for w, g in industry_events([r for r in rows if r["kind"] == "industry"], hot, m3):
        files = {r["file"] for r in g}
        if len(events) == EVENT_MAX or files & (taken | covered):   # 이미 읽는 편이 다룬 사건·같은 사건의 다른 낱말
            continue
        r = max(g, key=lambda r: (len(r.get("pages") or []), r["n_pages"]))
        r["why"] = f"업종 사건 '{w}'"
        events.append(r)
        covered |= files
    taken |= {r["file"] for r in events}
    out["helpers"] = events + sorted(skim, key=lambda r: r["date"], reverse=True) + stale + ind_skim

    def why(r):
        if other[id(r)]:
            return "다른 회사 리포트"
        if r["kind"] == "industry":
            if periodic(r):
                return "정기 통계·뉴스 묶음"
            if r["n_pages"] < INDUSTRY_ANY_MIN_PAGES:
                return f"{INDUSTRY_ANY_MIN_PAGES}쪽 미만 산업 리포트"
            if not relevant(r):
                return "업종 키워드 아님·이 종목 1쪽 이하"
            if not fallback and not cover(r):
                return "이 종목을 다루지 않음(1쪽 이하 언급)"
            return "기간 밖·훑기 상한·중복"
        if r["date"] < since_c:
            return "기간 밖"
        return "같은 증권사 이전 리포트(대표·최신이 대신함)"
    n_hist = Counter()
    for r in sorted((r for r in rows if r["file"] not in taken and r not in irc[1:]), key=lambda r: r["date"], reverse=True):
        r["why"] = why(r)
        # 같은 증권사의 12개월 안 이전 리포트는 첫 쪽(요약·목표가·추정)만 훑기에 — 정독 RA 훑기 몫의 '논리의 흐름·사라진 논리' 재료.
        # 목록만으로 돌렸더니 '예전엔 무엇을 기대했고 무엇이 빗나갔나'를 아무도 읽지 않게 됐다(2026-12-03)
        if r["why"].startswith("같은 증권사 이전 리포트") and r["date"] >= y1 and (r.get("pages") is None or 1 in r["pages"]) and n_hist[r["broker"]] < HIST_PER_BROKER:   # 첫 쪽에 이 종목이 없으면 다른 주제(DS 「베어허그 — 에스원」)
            n_hist[r["broker"]] += 1
            r["why"] = "이전 리포트 — 첫 쪽만(논리의 흐름)"
            out["helpers"].append(r)
            continue
        out["old"].append(r)
    out["old"] += irc[1:] + short
    return out


def _body(r):
    """리포트 본문 쪽 목록(수집기가 만든 같은 이름 .txt, 쪽은 \\f로 나뉨). 없으면 빈 목록."""
    t = Path(r["file"]).with_suffix(".txt")
    return t.read_text(encoding="utf-8", errors="ignore").split("\f") if t.exists() else []


def ai_report(r):
    """첫 쪽이 'AI Report'인 편(IR협의회 AI 작성 — 원익머트리얼즈 2026-04-13 편은 주력 제품을 공시와 다르게 적었다)."""
    return "AI Report" in (_body(r)[:1] or [""])[0][:300]


def _opinion(r, name, code):
    """산업 편 본문에 이 종목의 투자의견·목표주가가 실렸는가('동성화인텍 목표주가 산정', '동성화인텍 매수 29,000', 쪽 머리에 이 종목 코드만 있는 종목 장).
    고지 쪽의 변동 추이 표는 빼고 본다."""
    n = re.escape(name)
    pat = re.compile(n + r"[^가-힣]{0,20}(?:목표\s?주가|투자의견|적정\s?주가)|" + n + r"[^가-힣]{0,25}(?:매수|중립|BUY|HOLD)[^가-힣]{0,12}\d{1,3},\d{3}", re.I)
    history = re.compile(r"목표\s?주가\s*(?:변동|추이|변경)|괴리율")
    own = lambda t: name in t[:600] and set(re.findall(r"(?<!\d)\d{6}(?!\d)", t[:600])) == {code} and re.search(r"목표\s?주가|투자의견", t)  # noqa: E731
    return any((pat.search(t) or own(t)) and not history.search(t) for t in _body(r))


def _kw_score(r, words, head_pages=5):
    """부문 편 후보 점수: 제목과 본문 앞 head_pages쪽에 부문 키워드가 나온 횟수."""
    low = (r.get("title", "") + " " + "\f".join(_body(r)[:head_pages])).lower()
    return sum(low.count(w.lower()) for w in words)


def _kw_pages(texts, who, code, words, picked):
    """부문 키워드 쪽(KW_PAGES까지): ① 읽을 쪽 사이에 낀 한 쪽 ② 키워드가 가장 몰린 이어진 두 쪽씩(절은 보통 여러 쪽이다).
    낱말은 드물게 나올수록 크게 센다 — 모든 쪽 머리글에 있는 낱말('조선')은 0점. 다른 회사 절은 뺀다."""
    from math import log
    low = [t.lower() for t in texts]
    score = {i: 0.0 for i in range(1, len(low) + 1)}
    for w in {w.lower() for w in words}:
        cnt = [t.count(w) for t in low]
        df = sum(c > 0 for c in cnt)
        for i, c in enumerate(cnt, 1):
            if c and who[i - 1] in (None, code):
                score[i] += c * log(len(low) / df)
    out = [i for i in score if i not in picked and score[i] > 0 and i - 1 in picked and i + 1 in picked][:KW_PAGES]
    for i in sorted((i for i in score if score[i] > 0 and score.get(i + 1, 0) > 0), key=lambda i: -(score[i] + score[i + 1])):
        if len(out) + 2 > KW_PAGES:
            break
        if not {i, i + 1} & ({*picked} | {*out}):
            out += [i, i + 1]
    return out


def industry_pages(file, name, code, cap=25, pat=None, words=()):
    """산업 리포트(언급 3번째 편과 훑기 '볼 쪽')에서 읽을 쪽 — 상위 2편은 이 함수를 쓰지 않고 전 쪽 정독한다
    (사용자 결정 2026-12-03 "2편을 정독하자"; 다른 종목 절 빼기는 폐기).
    pat: 회사 이름 언급 정규식(find_reports.mention_counter — '삼현'이 '삼현철강'에 걸리지 않게), 없으면 이름 그대로.
    words(부문 키워드)를 주면 그 낱말이 몰린 쪽도 KW_PAGES까지 더한다(_kw_pages — 745쪽 편에서 LNG 수요 절 141~142쪽이 빠졌다).
    ① 종목 절(쪽 머리에 '회사명(코드)'가 나온 쪽부터 다른 종목 머리가 나올 때까지, 재무제표 쪽 포함)
    ② 회사 이름이 3번 이상 나온 쪽 ③ 나머지 언급 쪽은 언급 많은 순. 종목 절은 보통 뒤에 있어 앞에서 자르면 통째로 빠진다
    (삼성SDI: 키움 98쪽의 종목 절 81~84쪽, 대신 70쪽 안의 커버리지 개시 50~55쪽을 '언급 쪽 앞 10개'가 놓쳤다)."""
    import fitz
    with fitz.open(file) as d:
        texts = [p.get_text() for p in d]
    who = _who(texts, name, code)
    sec = [i for i, w in enumerate(who, 1) if w == code][:10]  # 종목 절이 끝없이 이어지는 오인을 막는다
    pat = pat or re.compile(re.escape(name))
    cnt = {i: n for i, t in enumerate(texts, 1) if (n := len(pat.findall(t)))}
    pick = list(dict.fromkeys(sec + sorted(cnt, key=lambda i: -cnt[i])))[:cap]  # 종목 절 → 언급 많은 쪽(3번 이상이 맨 앞)
    return sorted(pick + (_kw_pages(texts, who, code, words, pick) if words else []))


# 장 간지 쪽: 'Part IV'·'Chapter 2'·'제3장'·'III. ' — 글이 짧은 쪽에서만 본다(본문 속 'Part I에서 본 것처럼'은 경계가 아니다)
DIVIDER = re.compile(r"Part\s*[IVXⅠ-Ⅻ\d]+|Chapter\s*\d+|제\s*\d+\s*장|^\s*[IVXⅠ-Ⅻ]+\.\s", re.M | re.I)


def plan_pages(texts, name, code, pat=None, per=40, split_over=60):
    """산업 리포트 정독 범위(쪽 글자 목록 → read·skip·chunks). 읽을 쪽 = 산업 장(어느 회사 절도 아닌 쪽) + 이 종목 절 + 이 종목 언급 쪽,
    다른 회사 절은 버린다(하나 130쪽 중 66~130쪽이 전부 다른 회사 장인데 쪽수로 4명을 붙였다 — 피엠티 2026-12-07).
    읽을 쪽이 split_over를 넘으면 장 경계(짧은 간지 쪽·버린 구간 뒤)에서 per쪽 안팎씩 나눈다
    (LS 74쪽: 테스트 장 Part IV가 45쪽부터인데 쪽수로 반 갈라 핵심 장이 한쪽에 몰렸다)."""
    who = _who(texts, name, code)
    pat = pat or re.compile(re.escape(name))
    read = [i for i, w in enumerate(who, 1) if w in (None, code) or pat.search(texts[i - 1])]
    rs = set(read)
    skip = [i for i in range(1, len(texts) + 1) if i not in rs]
    runs = []
    for i in read:
        t = texts[i - 1].strip()
        if not runs or i - 1 not in rs or (len(t) < 300 and DIVIDER.search(t)):
            runs.append([])
        runs[-1].append(i)
    chunks = [read] if len(read) <= split_over else []
    for run in runs if not chunks else []:   # ponytail: 앞에서부터 채우는 단순 묶기 — 장이 per×1.5보다 길면 per쪽에서 자른다
        if chunks and len(chunks[-1]) + len(run) <= per:
            chunks[-1] += run
            continue
        chunks += [run[k:k + per] for k in range(0, len(run), per)] if len(run) > per * 1.5 else [list(run)]
    if len(chunks) > 1 and len(chunks[-1]) < 15:   # 꼬리 조각에 정독자 1명을 쓰지 않는다(덕산네오룩스 R97 90쪽 → 81-90에 1명)
        tail = chunks.pop()   # 'chunks[-2] += chunks.pop()'은 pop 뒤 -2가 맨 앞을 가리켜 덮어쓴다
        chunks[-1] += tail
    return {"read": read, "skip": skip, "chunks": chunks}


def read_plan(file, name, code, pat=None):
    import fitz
    with fitz.open(file) as d:
        return plan_pages([p.get_text() for p in d], name, code, pat)


def _who(texts, name, code):
    """쪽마다 어느 종목 절인가(None = 산업 장, code = 이 종목 절, 다른 코드 = 다른 회사 절)."""
    # 종목 코드 표기는 증권사마다 다르다: 삼성SDI(006400) · 하이브(352820.KS) · 하이브 [352820] · [ 로보티즈 108490 ]
    me = re.compile(re.escape(name) + r"\s*[(\[]?\s*A?" + code)
    # 해외 종목은 (GEV.US) 꼴
    other = re.compile(r"(?:[(\[]\s*A?|[가-힣A-Za-z.]\s)(\d{6})(?:\.K[SQ])?(?![\d,])|\(([A-Z]{1,6}\.[A-Z]{2})\)")
    # '기업분석'·'기업개요': 하나 「증설의 시대」 종목 절 머리('기업분석_스몰캡_Report SFA반도체 (036540)')에 평가 문구가 없다(피엠티 2026-12-07)
    rating = re.compile(r"BUY|Buy|HOLD|Hold|매수|중립|Outperform|목표주가|투자의견|Initiat|Not Rated|기업분석|기업개요")
    # 종목 절 꼬리 쪽(재무제표·투자의견 변동·고지): 회사 이름이 안 나와도 그 절에 붙는다
    tail = re.compile(r"손익계산서|재무상태표|재무제표|투자지표|실적\s*추[이정]|목표주가\s*산출|Valuation|STATEMENT OF COMPREHENSIVE|Statement of comprehensive|투자의견\s*및\s*목표주가|투자의견\s*변동")
    tops = [t[:400] for t in texts]

    def codes_in(s):
        return {a or b for a, b in other.findall(s)}

    def token(c, top):  # 코드 바로 앞 낱말 = 회사 이름(의 끝 토막) — 절이 이어지는지 볼 때 쓴다
        m = re.search(r"([^\s\[\(\]\)]+)\s*[(\[]?\s*A?" + re.escape(c), top)
        return m.group(1) if m else c

    sec, who, tok, miss = [], None, "", 0  # who: 지금 쪽이 속한 종목 절(None = 산업 장), tok: 그 회사 이름 토막, miss: 이어짐 증거 없는 쪽 연속 수
    for i, top in enumerate(tops, 1):
        t = texts[i - 1]
        others = codes_in(top) - {code}
        mine = bool(me.search(top))
        if mine and not others:  # 목차·Top picks 쪽(코드가 여러 개)은 절 시작이 아니다
            who, tok, miss = code, name, 0
        elif len(others) == 1 and not mine:
            c = next(iter(others))
            nxt = tops[i] if i < len(tops) else ""
            # 산업 장 본문이 다른 회사를 스친 것과 구분: 평가 문구·코드 뒤 날짜·다음 쪽 머리 반복 중 하나가 있어야 절 머리
            dated = re.search(re.escape(c) + r"(?:\.K[SQ])?[)\]]?\s*20\d\d\.\d{1,2}\.\d{1,2}", top)  # iM: '로보티즈 (108490) 2026.08.19'
            if c == who or dated or rating.search(t[:1500]) or c in codes_in(nxt):
                if c != who:
                    who, tok = c, token(c, top)
                miss = 0
            elif who:
                who = None
        elif len(others) > 1:
            who = None
        elif who:
            miss = 0 if (tok in t or tail.search(t[:600])) else miss + 1
            if miss >= 3:  # 이어짐 증거(회사 이름·실적표·재무표·투자의견 변동) 없는 쪽이 3쪽 연속이면 산업 장으로 돌아온 것
                who = None
        sec.append(who)
    return sec


def recent_titles(code, asof, days=90):
    """최근 days일 리포트(종목·산업)와 뉴스 제목만 날짜순으로 — 교차 확인 보조가 본문을 읽지 않고 최근 쟁점을 잡는 용도."""
    from datetime import date, timedelta
    base = DATA / code
    since = str(date.fromisoformat(asof) - timedelta(days=days))
    name = json.loads((base / "meta.json").read_text(encoding="utf-8")).get("name", "")
    idx = DATA / "reports" / name / "index.json"
    out = [f"{r['date']} [리포트·{r.get('kind', '')}] {r.get('broker', '')} {r.get('title', '')}"
           for r in (json.loads(idx.read_text(encoding="utf-8")) if idx.exists() else []) if since <= r.get("date", "") <= asof]
    news = base / "news" / "clusters.json"
    items = [n for n in (json.loads(news.read_text(encoding="utf-8")) if news.exists() else []) if since <= n.get("date", "")[:10] <= asof]
    out += [f"{r['date']} [뉴스] {r['title']}" + (f" (비슷한 보도 {r['n'] - 1}건 더)" if r["n"] > 1 else "") for r in same_story(items, name)]
    return sorted(set(out), reverse=True)


def _bg(t, *drop):
    """제목 글자 두 개씩(바이그램) — drop(회사 이름·코드)은 빼고 비교한다."""
    for x in drop:
        t = t.replace(x, "") if x else t
    t = re.sub(r"[^가-힣A-Za-z0-9]", "", t)
    return {t[i:i + 2] for i in range(len(t) - 1)}


def same_story(items, name="", days=3, th=0.35):
    """제목 글자 두 개씩(바이그램) 겹침이 th 이상이고 3일 안이면 같은 사건으로 묶는다(삼성SDI 뉴스 483건 → 239건,
    'LFP ESS 첫 출하' 50건·'소듐 배터리 수명' 69건이 각각 한 줄). 최신 기사 제목을 대표로 남긴다.
    회사 이름은 빼고 비교한다 — 남겨 두면 '헝가리 공장 가동 중단'과 '증설 발표'처럼 반대 사건이 묶인다(코드 리뷰 2026-12-03)."""
    from datetime import date

    reps = []
    for n in sorted(items, key=lambda n: n["date"], reverse=True):
        b, d = _bg(n["title"], name), date.fromisoformat(n["date"][:10])
        for r in reps:  # ponytail: O(n²) 비교 — 뉴스 수백 건이면 충분
            if abs((r["d"] - d).days) <= days and len(b & r["b"]) / max(1, len(b | r["b"])) >= th:
                r["n"] += 1
                break
        else:
            reps.append({"d": d, "b": b, "date": n["date"][:10], "title": n["title"], "n": 1})
    return reps

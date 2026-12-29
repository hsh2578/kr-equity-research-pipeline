"""본문 숫자 추적 검증: report.md의 숫자마다 출처 파일을 찾아 기록한다.

    python verify_numbers.py 290550   → data/{코드}/verify_trace.csv + 요약
판정
  원문일치 : 같은 숫자 문자열이 출처 파일에 그대로 있음 (어느 파일인지 기록)
  환산일치 : 단위 환산(천원·백만원·원→억원, 반올림)으로만 맞음 — 사람이 한 번 볼 것
  출처없음 : 어디에도 없음 — 고쳐야 함
날짜·기간·순서(2026년, 3분기, 10거래일, 첫째)는 검사에서 뺀다.
"""
import csv
import json
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
SKIP = r"\s*(년|월|일|분기|거래일|개월|개 분기|째|기\b|대|명|곳|건|배수|단계)"


def sources(code):
    base = DATA / code
    files = ["annual.csv", "tech.json", "consensus_est.json", "consensus_naver.json", "quarterly.csv", "biz_quarterly.csv", "numbers.json", "flow.json", "valuation.json", "facts.json",
             "report_digest.json", "valuation_v3.json", "calc_v3.json", "filings_detail.json", "consensus.json",
             "sub_quarterly.csv", "ppe_quarterly.csv", "peers.md", "estimates.json", "estimate_tables.md",
             "estimate_plan.json", "model.json", "model_plan.json"] + [f"deep/{p.name}" for p in (base / "deep").glob("*.md")] \
        + [f"tables/{p.name}" for p in (base / "tables").glob("*.csv")] \
        + [f"news/{p.name}" for p in (base / "news").glob("*.md")] \
        + [f"research/{p.name}" for g in ("W*.md", "sources_check*.md") for p in (base / "research").glob(g)]  # 1차 자료 조사(공시·원문 숫자)
    out = {f: (base / f).read_text(encoding="utf-8-sig").replace("−", "-") for f in files if (base / f).exists()}
    # 원문: 정독 노트(에이전트 작성)만 믿지 않도록 리포트·IR PDF 본문을 직접 출처로 넣는다
    import json as _j
    import fitz
    name = _j.loads((base / "meta.json").read_text(encoding="utf-8"))["name"]
    for pdf in sorted(p for p in (DATA / "reports" / name).rglob("*.pdf") if "_misfiled" not in p.parts):
        try:
            out[f"원문/{pdf.name}"] = "".join(pg.get_text() for pg in fitz.open(pdf)).replace("−", "-")
        except Exception:
            pass
    import re as _re
    for h in sorted((base / "doc_cache").glob("*.html"))[-4:]:  # 최근 정기보고서 원문(DART)
        out[f"원문/DART_{h.stem}"] = _re.sub(r"<[^>]+>", " ", h.read_text(encoding="utf-8")).replace("−", "-")
    for s in sorted((base / "sec").glob("*.md")):  # 증권신고서·투자설명서: 발행사 서술·전망이 섞여 kind()는 "회사"로 분류
        out[f"원문/[IPO]sec_{s.stem}"] = s.read_text(encoding="utf-8").replace("−", "-")
    return out


from sources import BROKERS  # noqa: E402


FACT = {"quarterly.csv", "annual.csv", "biz_quarterly.csv", "sub_quarterly.csv", "ppe_quarterly.csv", "flow.json", "facts.json",
        "filings_detail.json", "tech.json"}
EST = {"report_digest.json", "consensus.json", "consensus_est.json", "consensus_naver.json"}          # 증권사 추정·컨센서스를 모은 파일
CALC = {"valuation.json", "valuation_v3.json", "calc_v3.json", "numbers.json", "estimates.json", "estimate_tables.md", "estimate_plan.json", "peers.md", "model.json", "model_plan.json"}  # 우리 계산(가정 포함)


def kind(src):
    """출처 종류: 사실(DART·재무·시세) / 증권사(리포트·컨센서스) / 회사(IR) / 계산(우리) / 노트·뉴스."""
    if src in FACT or src.startswith(("원문/DART", "tables/")):  # tables/*.csv: note_tables.py가 DART 주석에서 뽑은 표
        return "사실"
    if src in EST:
        return "증권사"
    if src in CALC:
        return "계산"
    if src.startswith("원문/"):
        return "회사" if ("/IR" in src or "[IR]" in src or "[IPO]" in src) else "증권사"
    return "뉴스" if src.startswith("news/") else "노트"


def plain(s):
    """쉼표 없는 숫자 문자열 집합(6,630 과 6630 을 같게)."""
    return {m.replace(",", "") for m in re.findall(r"-?\d[\d,]*\.?\d*", s)}


def numeric_index(texts):
    idx = {}
    for name, t in texts.items():
        for m in re.findall(r"-?\d[\d,]*\.?\d*", t):
            try:
                v = float(m.replace(",", ""))
            except ValueError:
                continue
            for x in (v, v / 1e5, v / 100, v / 1e8, v / 10, v * 10):  # 천원·백만원·원·십억원 ↔ 억원
                for r in (round(x, 1), round(x)):
                    idx.setdefault(r, set()).add(name)
    return idx


def closes(code):
    """prices.csv {(연, 월, 일): 종가}."""
    p = DATA / code / "prices.csv"
    if not p.exists():
        return {}
    with p.open(encoding="utf-8-sig", newline="") as f:
        return {tuple(int(x) for x in r["날짜"].split("-")): float(r["종가"]) for r in csv.DictReader(f) if r.get("종가")}


def dated_close(before, v, px):
    """숫자 바로 앞(같은 문장)의 가장 가까운 날짜('11월 9일', '2025년 11월 28일', 앞 날짜의 월을 잇는 '11일')의 종가가 v인가.
    가장 가까운 날짜 하나만 본다 — 문장 안 아무 날짜나 맞으면 통과시키면 다른 날 종가를 잘못 붙인 문장이 샌다.
    연도를 쓰면 그 해만, 안 쓰면 prices.csv에서 그 월·일의 가장 최근 해로 본다(2026-12-12 삼현: '11월 9일 34,700원'이 출처없음으로 막혔다)."""
    y = mo = d = None
    for g in re.finditer(r"(?:(20\d\d)년\s*)?(?:(\d{1,2})월\s*)?(\d{1,2})일", before):
        y, mo, d = (int(g.group(1)) if g.group(1) else None), (int(g.group(2)) if g.group(2) else mo), int(g.group(3))
    if d is None or mo is None:
        return False
    yy = y or max((k[0] for k in px if k[1:] == (mo, d)), default=None)
    return px.get((yy, mo, d)) == v


def strip_filled(body, vals):
    """치환 값을 긴 것부터 지운다. 숫자 경계를 지켜 '3억원'이 작성자가 쓴 '13억원' 속을 지우지 않게."""
    for s in sorted(vals, key=len, reverse=True):
        body = re.sub(r"(?<![\d.,])" + re.escape(s) + r"(?![\d])", " ", body)
    return body


def check(code):
    body = (DATA / code / "report.md").read_text(encoding="utf-8").replace("−", "-")  # 원천처럼 수학 마이너스를 하이픈으로
    # 코드가 만든 것은 원문 대조에서 먼저 뺀다(날짜를 지우기 전에 — 지운 뒤에는 줄이 원본과 안 맞는다)
    gen = {f for f in ("broker_views.md", "peers.md", "estimate_tables.md") if (DATA / code / f).exists()}
    gen = {ln.strip() for f in gen for ln in (DATA / code / f).read_text(encoding="utf-8").splitlines() if ln.startswith("|")}
    body = "\n".join("" if ln.strip() in gen else ln for ln in body.splitlines())  # 코드가 원천에서 만든 표 줄
    fv = DATA / code / "filled_values.json"  # join_body가 치환한 값·표 줄 = 코드 계산(긴 것부터 지워 부분 겹침을 피한다)
    body = strip_filled(body, json.loads(fv.read_text(encoding="utf-8")) if fv.exists() else [])
    body = re.sub(r"!\[.*?\]\(.*?\)", "", body)
    body = re.sub(r"\d{4}[-.]\d{1,2}[-.]\d{1,2}", "", body)
    body = re.sub(r"HS\s?\d+", "", body)  # 관세 품목번호
    texts = sources(code)
    idx = numeric_index(texts)
    plains = {n: plain(t) for n, t in texts.items()}
    px = closes(code)
    rows = []
    for m in re.finditer(r"(?<![\w.,])(-?\d[\d,]*(?:\.\d+)?)", body):
        tok = m.group(1).rstrip(",")
        after = body[m.end():m.end() + 6]
        if re.match(SKIP, after):
            continue
        v = float(tok.replace(",", ""))
        if abs(v) <= 5 and not re.match(r"\s*(%|억|원|배|달러)", after):
            continue
        p = tok.replace(",", "")
        exact = [n for n, s in plains.items() if p in s or p.lstrip("-") in s]
        conv = sorted(set().union(*(idx.get(round(x, 1), set()) | idx.get(round(x), set()) for x in {v, abs(v)})))  # 부호 없는 원천도
        ek = {kind(n) for n in exact}
        ck = {kind(n) for n in conv}
        near = body[max(0, m.start() - 160):m.end() + 60]
        sent = body[max(body.rfind(chr(10), 0, m.start()), body.rfind(". ", 0, m.start())) + 1:m.end() + 40]
        named = [x for x in BROKERS if x in sent]
        structured = {n for n in set(exact) | set(conv) if n in FACT}
        if re.match(r"\s*원", after) and dated_close(body[max(body.rfind(chr(10), 0, m.start()), body.rfind(". ", 0, m.start())) + 1:m.start()], v, px):   # 날짜와 함께 쓴 종가 = 시세(사실)
            verdict, exact = "사실", ["prices.csv"]
        elif named and len(p.lstrip("-").replace(".", "")) >= 3:
            # 문장의 '증권사(월/일)'로 리포트 파일 하나를 찾아 그 파일에서만 숫자를 확인(우연 일치·옛 리포트 방지)
            dm = re.search(r"[(（]\s*(?:20\d\d[./-])?(\d{1,2})[./](\d{1,2})\s*[)）]", sent)  # (11/30)·(2026.11.30) 형태만 날짜로
            files = [n for n in texts if n.startswith("원문/") and kind(n) == "증권사" and any(x in n.split("_")[1] for x in named)]
            if dm:
                md = f"-{int(dm.group(1)):02d}-{int(dm.group(2)):02d}"
                files = [n for n in files if n[3:13].endswith(md)]
            hit = [n for n in files if p in plains[n] or p.lstrip("-") in plains[n]]
            if hit:
                verdict = f"증권사 추정 ({hit[-1][3:13]} {hit[-1].split('_')[1]})" + ("" if dm else " [날짜 미표기]")
            elif structured or "사실" in ek:
                verdict = "사실"
            elif "계산" in ek | ck:
                verdict = "우리 계산"
            else:
                verdict = f"확인 필요: {named[0]}" + (f"({dm.group(0)})" if dm else "") + " 리포트에 이 숫자 없음"
        elif not exact and not conv:
            verdict = "출처없음"
        elif structured or "사실" in ek:
            verdict = "사실" if any(kind(n) == "사실" for n in exact) else "사실(환산)"
        elif "계산" in ek | ck:
            verdict = "우리 계산"
        elif ek & {"증권사", "회사"} and len(p.lstrip("-").replace(".", "")) >= 4:  # 짧은 숫자는 우연 일치가 많아 제외
            verdict = ("증권사 추정" if "증권사" in ek else "회사 주장") + "-출처미표기"
        elif "사실" in ck:
            verdict = "사실(환산)"
        else:
            verdict = "노트에만"
        ctx = body[max(0, m.start() - 20):m.end() + 10].replace("\n", " ")
        rows.append({"숫자": tok, "판정": verdict, "출처": "; ".join(exact or conv)[:120], "문맥": ctx})
    with (DATA / code / "verify_trace.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["숫자", "판정", "출처", "문맥"])  # 숫자 0개여도 머리글은 쓴다(rows[0]에서 죽지 않게)
        w.writeheader()
        w.writerows(rows)
    return rows


def main(argv):
    """종료코드: 1 = '출처없음'이 하나라도 있음(관문 실패), 0 = 그 밖(숫자 0개 포함). '확인 필요'는 PDF 글자 추출 한계로 오탐이 많아 검수에 넘긴다."""
    rows = check(argv[0])
    from collections import Counter
    c = Counter(r["판정"] for r in rows)
    print(f"숫자 {len(rows)}개: " + ", ".join(f"{k} {v}" for k, v in c.items()))
    for r in rows:
        if r["판정"] != "원문일치":
            print(f"[{r['판정']}] {r['숫자']:>8} ← {r['출처'][:50]:50} …{r['문맥']}…")
    return 1 if any(r["판정"] == "출처없음" for r in rows) else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

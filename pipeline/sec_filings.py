"""증권신고서(지분증권)·투자설명서 → 투자위험요소·사업의 내용 절만 마크다운으로.

    python sec_filings.py 437730 2026-12-01   → data/437730/sec/{rcept}.md, sec/index.json
상장 직후 소형주는 IPO 서류가 산업·경쟁사·상장 시 추정치의 가장 풍부한 무료 출처다.
"""
import json
import os
import re
import sys
from datetime import date

import requests

from dart_doc import DATA, document_html, to_markdown

SKIP = re.compile(r"채무증권|발행실적")  # 회사채 신고서·증권발행실적보고서 제외
N = r"(?:[IVX]+|[Ⅰ-Ⅹ]+|\d+|제\s*\d+\s*부)\s*[.．]?\s*"  # 로마숫자(ASCII·유니코드)·"3."·"제2부" 머리표
RISK = (N + r"투자위험요소", N + r"(?:인수인의\s*(?:의견|평가)|자금의\s*사용목적)")
BIZ = (N + r"사업의\s*내용", N + r"재무에\s*관한\s*사항")
# 자금의 사용목적: 증설 일정·생산능력·매출 가정이 여기 있다(2026-12-07 피엠티 — 빠져서 보충 조사가 HTML 원문을 다시 열었다)
FUND = (N + r"자금의\s*사용\s*목적", N + r"(?:(?:그\s*밖에|기타)\s*투자자\s*보호|제\s*2\s*부)")


HEAD_PRE = re.compile(r"(?:>|^)(?:\s|&nbsp;|&#160;)*$")  # 제목 앞: 태그 끝 또는 문서 처음(+공백·nbsp)


def _longest(html, start, end):
    """목차에도 같은 제목이 있어 시작~다음 끝 제목 중 가장 긴 구간을 고른다. 끝 제목이 없는 후보(본문 속 참조)는 버린다."""
    ends = [m.start() for m in re.finditer(end, html)]
    best = ""
    for a in re.finditer(start, html):
        b = next((e for e in ends if e > a.end()), None)
        if not HEAD_PRE.search(html[max(0, a.start() - 30):a.start()]) and a.start() > 30:  # 제목은 태그 바로 뒤, 문장 중간의 참조("Ⅱ.사업의 내용 참조")는 제외
            continue
        if b is not None and b - a.start() > len(best):
            best = html[a.start():b]
    return best


def pick_sections(html):
    return _longest(html, *RISK), _longest(html, *BIZ)


def filings(corp, asof):
    out, page = [], 1
    bgn = f"{int(asof[:4]) - 7}{asof[4:].replace('-', '')}"
    while True:
        r = requests.get("https://opendart.fss.or.kr/api/list.json", timeout=30, params={
            "crtfc_key": os.environ["DART_API_KEY"], "corp_code": corp, "bgn_de": bgn, "end_de": asof.replace("-", ""),
            "pblntf_ty": "C", "last_reprt_at": "Y", "page_no": page, "page_count": 100}).json()
        out += [it for it in r.get("list", []) if re.search(r"증권신고서|투자설명서", it["report_nm"]) and not SKIP.search(it["report_nm"])]
        if page >= int(r.get("total_page", 1)):
            return out
        page += 1


def fetch(code, asof):
    meta = json.loads((DATA / code / "meta.json").read_text(encoding="utf-8"))
    cache = DATA / code / "sec_cache"  # 정기보고서 doc_cache와 분리(최신 정기보고서 판단이 섞이지 않게)
    sec = DATA / code / "sec"
    cache.mkdir(parents=True, exist_ok=True)
    sec.mkdir(exist_ok=True)
    rows = []
    for it in filings(meta["corp_code"], asof):
        rcept, d = it["rcept_no"], it["rcept_dt"]
        try:
            html = document_html(rcept, cache)
            risk, biz = pick_sections(html)
            fund = to_markdown(_longest(html, *FUND), limit=0)
            f = sec / f"{rcept}.md"
            rmd, bmd = to_markdown(risk, limit=0), to_markdown(biz, limit=0)  # 문단 자르지 않음(애널리스트가 읽는 서술)
            f.write_text(f"# {meta['name']} {it['report_nm'].strip()} ({d}, rcept {rcept})\n\n## 투자위험요소\n\n{rmd}\n\n"
                         f"## 사업의 내용\n\n{bmd}" + (f"\n\n## 자금의 사용목적\n\n{fund}" if fund else ""), encoding="utf-8")
        except Exception as e:  # 한 건 실패가 나머지를 막지 않게
            rows.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "title": it["report_nm"].strip(), "rcept": rcept,
                         "error": re.sub(r"(crtfc_key|serviceKey|api_key|apikey)=[^&\s]+", r"\1=***",
                                         f"{type(e).__name__}: {e}", flags=re.I)[:300]})  # 예외 URL 속 키가 index.json에 남지 않게
            print(f"[실패] {rcept} {rows[-1]['error']}")
            continue
        rows.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "title": it["report_nm"].strip(), "rcept": rcept, "file": str(f),
                     "risk_len": len(rmd), "biz_len": len(bmd)})
        print(rows[-1]["date"], rows[-1]["title"], len(rmd), len(bmd))
        if "발행조건확정" not in it["report_nm"] and not (rmd and bmd):
            print(f"[경고] {rcept} 구간 비어 있음(제목·서식 확인)")
    (sec / "index.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return rows


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    fetch(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else str(date.today()))

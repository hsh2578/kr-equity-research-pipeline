"""블로거가 '기업개요·주주·재무구조'에 쓰는 DART 사실: 최대주주 현황 + 주요 공시 목록.

    python dart_facts.py 290550 [2024]   → data/{코드}/facts.json
"""
import json
import os
import re
import sys
from pathlib import Path

import requests

from env_loader import load_env  # noqa: E402

load_env()
DATA = Path(__file__).resolve().parent / "data"
API = "https://opendart.fss.or.kr/api"
# 글에 쓰이는 공시 종류(제목 키워드)
KEYS = ["신규시설투자", "유형자산취득", "채무보증", "전환사채", "신주인수권", "유상증자", "자기주식", "단일판매", "공급계약", "영업(잠정)실적",
        "타법인주식", "최대주주", "합병", "분할", "현금ㆍ현물배당", "주식등의대량보유"]


def get(path, **p):
    return requests.get(f"{API}/{path}", params={"crtfc_key": os.environ["DART_API_KEY"], **p}, timeout=30).json()


def build(code, since=2024):
    meta = json.loads((DATA / code / "meta.json").read_text(encoding="utf-8"))
    corp = meta["corp_code"]
    idx = [l.split(",") for l in (DATA / code / "biz" / "index.csv").read_text(encoding="utf-8-sig").splitlines()[1:]]
    last_q = idx[-1][0]  # 예: 2026Q3
    rc = {"1": "11013", "2": "11012", "3": "11014", "4": "11011"}[last_q[-1]]
    holders = get("hyslrSttus.json", corp_code=corp, bsns_year=last_q[:4], reprt_code=rc).get("list", [])
    holders = [{"name": h.get("nm"), "relation": h.get("relate", ""), "shares": h.get("trmend_posesn_stock_co"),
                "pct": h.get("trmend_posesn_stock_qota_rt")} for h in holders if str(h.get("stock_knd", "")).startswith("보통")]
    filings, page = [], 1
    while True:
        r = get("list.json", corp_code=corp, bgn_de=f"{since}0101", page_no=page, page_count=100)
        for it in r.get("list", []):
            if any(k in it["report_nm"] for k in KEYS):
                filings.append({"date": it["rcept_dt"], "title": re.sub(r"\s+", " ", it["report_nm"]).strip(),
                                "rcept_no": it["rcept_no"], "filer": it["flr_nm"]})
        if page >= int(r.get("total_page", 1)):
            break
        page += 1
    facts = {"asof_report": last_q, "holders": holders, "filings": filings}
    (DATA / code / "facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
    return facts


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    f = build(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2024)
    for h in f["holders"]:
        print("주주", h)
    for x in f["filings"]:
        print(x["date"], x["title"], "|", x["filer"])

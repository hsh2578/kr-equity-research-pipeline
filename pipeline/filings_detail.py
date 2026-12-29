"""주요 공시 본문에서 핵심 항목을 뽑는다(종목 공통): 신규시설투자·유형자산취득·단일판매공급계약·유상증자·CB/BW.

    python filings_detail.py 290550 [2019]   → data/{코드}/filings_detail.json
CB·BW는 OpenDART 구조화 API(cvbdIsDecsn·bdwtIsDecsn)로, 나머지는 공시 원문(document.xml) 텍스트에서 항목명 뒤 값을 읽는다.
원문에 없는 항목은 비워 둔다(추정하지 않음).
"""
import io
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path

import requests

from env_loader import load_env  # noqa: E402

load_env()
DATA = Path(__file__).resolve().parent / "data"
API = "https://opendart.fss.or.kr/api"
KINDS = {"신규시설투자": "시설투자", "유형자산취득": "시설투자", "단일판매": "공급계약", "공급계약": "공급계약",
         "유상증자": "유상증자", "전환사채": "CB", "신주인수권": "BW", "전환청구": "CB전환"}
FIELDS = {  # 항목명 → 값 정규식(원문 텍스트 기준). 공시 양식마다 이름이 조금씩 달라 별칭을 함께 둔다
    "금액": r"(?:계약금액\s*총액|투자금액|계약금액|취득금액|모집\s*또는\s*매출\s*총액)\s*\(원\)\s*([\d,]+)",
    "자기자본대비%": r"자기자본대비\s*\(%\)\s*([\d.]+)|매출액\s*대비\s*\(%\)\s*([\d.]+)",
    "목적": r"(?:판매ㆍ공급계약\s*내용|투자목적|계약내용|자금조달의\s*목적|취득목적)\s*(.{4,80}?)\s*(?:2\.\s*계약내역|\d\.\s)",
    "상대방": r"\d\.\s*계약상대(?:방)?\s+([^\s-][^\s]{1,40})",  # 번호 붙은 항목(3. 계약상대방)만: 정정 문구 오인 방지
    "시작일": r"시작일\s*(\d{4}-\d{2}-\d{2})",
    "종료일": r"종료일\s*(\d{4}-\d{2}-\d{2})",
    "지역": r"(?:투자예정지역\s*:|판매ㆍ공급지역)\s*([^0-9]{2,60}?)(?:\s*-|\s*\d\.|$)",
    "정정사유": r"정정사유\s*(.{4,80}?)\s*4\.\s*정정사항",
}


def text(rcept):
    z = requests.get(f"{API}/document.xml", params={"crtfc_key": os.environ["DART_API_KEY"], "rcept_no": rcept}, timeout=30)
    try:
        zf = zipfile.ZipFile(io.BytesIO(z.content))
    except zipfile.BadZipFile:
        return ""
    t = " ".join(zf.read(n).decode("utf-8", "ignore") for n in zf.namelist())
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))


def corrected(t, title):
    """정정 공시에서 '정정 후' 본문만(정정신고 표에는 정정 전 값이 먼저 나온다). 본문 = 공시 제목이 '1.' 항목 앞에 마지막으로 나온 곳부터. 못 찾으면 None."""
    name = re.sub(r"\[.*?\]|\(자율공시\)|\s", "", title)
    m = re.search(r"주요사항보고서\((.+)\)", name)
    name = m.group(1) if m else name
    hit = list(re.finditer(r"\s*".join(map(re.escape, name)) + r"\s*(?:\(자율공시\))?\s*1\.\s", t))
    return t[hit[-1].start():] if hit else None


def parse(t, title=""):
    out, why = {}, None
    if "정정]" in title:
        why = re.search(FIELDS["정정사유"], t)
        body = corrected(t, title)
        if body is None:
            print(f"[경고] {title}: 정정 후 본문을 못 찾아 금액·기간을 비운다 — 원문 확인")
        t = body or ""
    for k, pat in FIELDS.items():
        m = re.search(pat, t)
        if m:
            out[k] = next(g for g in m.groups() if g).strip()
    if why:
        out["정정사유"] = why.group(1).strip()
    if "(원)" in out.get("상대방", ""):  # 양식이 달라 이름 대신 항목명이 잡힌 경우는 비워 둔다
        out.pop("상대방")
    if "금액" in out:
        out["금액_억"] = round(int(out["금액"].replace(",", "")) / 1e8, 1)
    return out


def build(code, since=2019):
    base = DATA / code
    facts = json.loads((base / "facts.json").read_text(encoding="utf-8"))
    corp = json.loads((base / "meta.json").read_text(encoding="utf-8"))["corp_code"]
    rows = []
    for f in facts["filings"]:
        kind = next((v for k, v in KINDS.items() if k in f["title"]), None)
        if not kind or f["date"] < f"{since}0101" or kind in ("CB", "BW"):
            continue
        rows.append({"date": f["date"], "kind": kind, "title": f["title"], "rcept_no": f["rcept_no"], **parse(text(f["rcept_no"]), f["title"])})
        time.sleep(0.4)
    for api, kind in (("cvbdIsDecsn", "CB"), ("bdwtIsDecsn", "BW")):
        r = requests.get(f"{API}/{api}.json", timeout=30, params={"crtfc_key": os.environ["DART_API_KEY"], "corp_code": corp,
                                                                   "bgn_de": f"{since}0101", "end_de": "20991231"}).json()
        for it in r.get("list", []):
            amt = re.sub(r"\D", "", str(it.get("bd_fta") or ""))   # DART가 '-'로 비워 준 칸은 모름(0이 아니다)
            rows.append({"date": it["rcept_no"][:8], "kind": kind, "title": f"{kind} 발행결정", "rcept_no": it["rcept_no"],
                         "금액_억": round(int(amt) / 1e8, 1) if amt else None, "전환가": it.get("cv_prc") or it.get("ex_prc"),
                         "만기": it.get("bd_mtd")})
    rows.sort(key=lambda x: x["date"], reverse=True)
    (base / "filings_detail.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return rows


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for r in build(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2019):
        print(r["date"], r["kind"], r.get("금액_억"), r.get("상대방", ""), r.get("목적", ""), r.get("정정사유", ""), r.get("전환가", ""))

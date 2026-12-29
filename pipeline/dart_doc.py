"""정기보고서 'II. 사업의 내용' → 분기별 표 묶음(마크다운). Claude가 읽고 시계열 JSON으로 옮기는 재료.

    python dart_doc.py 290550 [2022]   → data/{코드}/biz/{2026Q3}.md, biz/index.csv
각 .md = 사업의 내용 안의 소제목 + 표(마크다운). 같은 기간 정정공시가 있으면 마지막 것만.
"""
import io
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path

import pandas as pd
import requests

from env_loader import load_env  # noqa: E402

load_env()
DATA = Path(__file__).resolve().parent / "data"
KIND = {"03": 1, "06": 2, "09": 3, "12": 4}  # 보고서 기준월 → 분기
# 블로거 차트 재료가 되는 표를 찾는 키워드
KEYS = ["생산능력", "생산실적", "가동률", "매출실적", "수출", "내수", "수주", "원재료", "가격변동", "매출처", "고객"]


def periodic_reports(corp, since):
    """{분기: 접수번호}. since는 접수일 기준이라 옛 보고서를 한꺼번에 정정한 회사는 그 사이 분기가 빠진다(동성화인텍: 2022-02 정정분은 있고
    2021Q1~Q3은 없음) — 구멍이 있으면 가장 이른 분기의 해부터 다시 받아 채운다."""
    out = _reports(corp, since)
    n = [int(q[:4]) * 4 + int(q[-1]) for q in out]
    if n and n[-1] - n[0] + 1 > len(n) and int(min(out)[:4]) < since:
        out = {q: r for q, r in _reports(corp, int(min(out)[:4])).items() if q >= min(out)}
    return out


def _reports(corp, since):
    out, page = {}, 1
    while True:
        r = requests.get("https://opendart.fss.or.kr/api/list.json", timeout=30, params={
            "crtfc_key": os.environ["DART_API_KEY"], "corp_code": corp, "bgn_de": f"{since}0101",
            "pblntf_ty": "A", "page_no": page, "page_count": 100}).json()
        for it in r.get("list", []):
            m = re.search(r"(분기|반기|사업)보고서\s*\((\d{4})\.(\d{2})\)", it["report_nm"])
            if m and "첨부" not in it["report_nm"]:  # [첨부정정]·[첨부추가]는 본문이 없다(document.xml 014) — 피엠티 2025 사업보고서
                key = f"{m.group(2)}Q{KIND[m.group(3)]}"
                if key not in out or it["rcept_no"] > out[key]:  # 정정공시면 최신 접수번호
                    out[key] = it["rcept_no"]
        if page >= int(r.get("total_page", 1)):
            return dict(sorted(out.items()))
        page += 1


def document_html(rcept, cache):
    f = cache / f"{rcept}.html"
    if not f.exists():
        r = requests.get("https://opendart.fss.or.kr/api/document.xml", timeout=60,
                         params={"crtfc_key": os.environ["DART_API_KEY"], "rcept_no": rcept})
        if not zipfile.is_zipfile(io.BytesIO(r.content)):  # OpenDART 오류(status·message) — 이 보고서만 건너뛰어 뒤 단계 연쇄 실패를 막는다(피엠티 014)
            txt = r.content[:500].decode("utf-8", "replace")
            st, msg = re.search(r"status\W+(\w+)", txt), re.search(r"message\W+([^\"<]+)", txt)
            print(f"[경고] 공시 원문 {rcept} 못 받음 — OpenDART status {st.group(1) if st else '?'}: "
                  f"{msg.group(1).strip() if msg else txt[:120]} (이 보고서만 건너뜀)", flush=True)
            return ""
        z = zipfile.ZipFile(io.BytesIO(r.content))
        parts = []
        for name in sorted(z.namelist()):  # 사업의 내용이 본문이 아닌 별도 파일에 든 회사가 있어 전부 잇는다
            raw = z.read(name)
            for enc in ("utf-8", "euc-kr", "cp949"):
                try:
                    parts.append(raw.decode(enc))
                    break
                except UnicodeDecodeError:
                    continue
        f.write_text("\n".join(parts), encoding="utf-8")
        time.sleep(0.5)
    return f.read_text(encoding="utf-8")


def business_section(html):
    """'II. 사업의 내용' ~ 'III. 재무에 관한 사항'. 목차에도 같은 제목이 있어 가장 긴 구간을 고른다."""
    # 'III. 재무에 관한 사항 - 3. 연결재무제표 주석 …'(하이브), "'III. 재무에 관한 사항' 중 …"(와이지엔터) 같은 본문 안 참조는 끝이 아니다
    ends = [m.start() for m in re.finditer(r"III\.\s*재무에\s*관한\s*사항(?!\s*[-'’\"」])", html)]
    best = ""
    # 본문의 "'II. 사업의 내용'의 5. 위험관리…" 같은 참조 문구는 뒤에 III.이 없어 문서 끝까지 이어진다 — 제목만 본다
    for a in re.finditer(r"II\.\s*사업의\s*내용(?!\s*['’\"」]|\s*의)", html):
        b = next((e for e in ends if e > a.start()), None)
        if b is not None and b - a.start() > len(best):
            best = html[a.start():b]
    return best


def to_markdown(sec, limit=300):
    """소제목/문단 텍스트는 짧게, 표는 마크다운으로."""
    parts = re.split(r"(<TABLE.*?</TABLE>)", sec, flags=re.S | re.I)
    out = []
    for p in parts:
        if p[:6].upper() == "<TABLE":
            try:
                df = pd.read_html(io.StringIO(p))[0]
                df = df.dropna(how="all").dropna(axis=1, how="all").fillna("")
                out.append(df.to_markdown(index=False))
            except (ValueError, ImportError, IndexError):  # 빈 표·깨진 표는 텍스트로
                out.append(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", p)))
        else:
            txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", p)).strip()
            # 표 앞 제목·단위 줄만 남김(긴 서술은 300자로)
            if txt:
                out.append(f"(앞 글 {len(txt) - limit:,}자 생략 — doc_cache 원문) " + txt[-limit:] if limit and len(txt) > limit else txt)
    return "\n\n".join(out)


def build(code, since=2022):
    meta = json.loads((DATA / code / "meta.json").read_text(encoding="utf-8"))
    cache = DATA / code / "doc_cache"
    cache.mkdir(parents=True, exist_ok=True)
    out = DATA / code / "biz"
    out.mkdir(exist_ok=True)
    rows = []
    for q, rcept in periodic_reports(meta["corp_code"], since).items():
        html = document_html(rcept, cache)
        if not html:
            continue
        md = to_markdown(business_section(html))
        (out / f"{q}.md").write_text(f"# {meta['name']} {q} 사업의 내용 (rcept {rcept})\n\n{md}", encoding="utf-8")
        rows.append({"q": q, "rcept": rcept, "chars": len(md), **{k: md.count(k) for k in KEYS}})
        print(q, rcept, len(md))
    pd.DataFrame(rows).to_csv(out / "index.csv", index=False, encoding="utf-8-sig")
    return rows


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    build(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2022)

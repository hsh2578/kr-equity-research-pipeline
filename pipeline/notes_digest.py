"""사업보고서 원문(수십만 자)에서 주 애널리스트가 읽어야 할 주석 서술만 잘라 낸다(종목 공통).

    python notes_digest.py 035760   → data/{코드}/notes_digest.md

대상: 최신 정기보고서(doc_cache/ 마지막 파일)의 연결재무제표 주석 중 영업부문, 차입금·사채, 우발부채·약정·소송,
특수관계자, 종속·관계기업(비지배지분 포함), 파생상품, 보고기간 후 사건 + '주주에 관한 사항'의 최대주주 현황.
표는 '|'로 이어 붙인 줄로 남긴다. 숫자는 tables/*.csv·quarterly.csv가 따로 갖고 있으니 여기서는 서술과 표를 원문 그대로 둔다.
"""
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
WANT = re.compile(r"영업부문|부문정보|사업부문|부문별|차입금|사채|우발|약정|소송|특수관계자|종속기업|관계기업|비지배|파생상품|보고기간\s?후")
HEAD = re.compile(r"^(\d{1,2})\.\s?([가-힣A-Za-z(][^|]{0,40})$")


def to_lines(html):
    t = re.sub(r"<(?:td|th)[^>]*>", " | ", html, flags=re.I)
    t = re.sub(r"<(?:br|p|tr|div|h\d|li|title)[^>]*>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    out = []
    for ln in t.split("\n"):
        ln = re.sub(r"\s+", " ", ln).strip().strip("|").strip()
        if ln:
            out.append(ln)
    return out


def consolidated_notes(lines):
    """'연결재무제표 주석' 시작부터 별도 '재무제표' 장 시작 전까지(없으면 처음 나오는 '재무제표 주석'부터 끝까지)."""
    start = next((i for i, ln in enumerate(lines) if re.search(r"연결재무제표\s?주석", ln) and len(ln) < 30), None)
    if start is None:
        start = next((i for i, ln in enumerate(lines) if re.search(r"재무제표\s?주석", ln) and len(ln) < 30), 0)
    end = next((i for i in range(start + 1, len(lines)) if re.fullmatch(r"\d\.\s?재무제표", lines[i]) or re.fullmatch(r"\d\.\s?재무제표\s?주석", lines[i])), len(lines))
    if end - start < 50:  # 연결 주석 본문이 없는 보고서(소형사): 뒤에 오는 별도 재무제표 주석을 쓴다
        return lines[start:]
    return lines[start:end]


def subsidiaries(block, n=120):
    """일반사항 주석 안의 '주요 종속기업 요약 재무정보'(종속회사별 자산·매출·순이익) — 지주·복합 기업 분석의 핵심."""
    i = next((k for k, ln in enumerate(block) if re.search(r"종속기업.{0,6}요약\s?(연결)?\s?재무", ln)), None)
    if i is None:
        return []
    end = next((k for k in range(i + 1, min(len(block), i + n)) if HEAD.match(block[k])), min(len(block), i + n))
    return block[i:end]  # 다음 주석 번호 제목 전까지


def sections(block):
    """주석 번호 소제목 단위로 자른다 → [(제목, 줄들)]. 번호가 1부터 다시 시작하는 등 뒤섞여도 제목 줄만 기준."""
    out, cur = [], None
    for ln in block:
        m = HEAD.match(ln)
        if m:
            cur = (ln, [])
            out.append(cur)
        elif cur:
            cur[1].append(ln)
    return out


def holders(lines, n=40):
    i = next((k for k, ln in enumerate(lines) if "최대주주 및 특수관계인의 주식소유 현황" in ln), None)
    return [] if i is None else lines[i:i + n]


def digest(code):
    base = DATA / code
    docs = sorted((base / "doc_cache").glob("*.html"))
    if not docs:
        return None
    src = docs[-1]
    lines = to_lines(src.read_text(encoding="utf-8"))
    block = consolidated_notes(lines)
    picked = [(h, body) for h, body in sections(block) if WANT.search(h)]
    subs = subsidiaries(block)
    if subs and not any("종속기업" in h for h, _ in picked):
        picked.insert(0, ("종속기업 요약 재무정보(일반사항 주석에서)", subs[1:]))
    out = [f"# 사업보고서 주석 발췌 (원문 {src.name}, 글자 {sum(map(len, lines)):,}자 중 필요한 주석만)", "",
           "출처 ID는 source_ids.json의 D 번호(이 파일 이름의 접수번호). 숫자 시계열은 quarterly.csv·tables/*.csv에 있다.", ""]
    for h, body in picked:
        out += [f"## {h}", *body, ""]
    hs = holders(lines)
    if hs:
        out += ["## 최대주주 및 특수관계인 주식소유 현황", *hs, ""]
    f = base / "notes_digest.md"
    f.write_text("\n".join(out), encoding="utf-8")
    return f, len(picked), sum(len(x) for x in out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    r = digest(sys.argv[1])
    print("정기보고서 원문 없음" if r is None else f"→ {r[0]} (주석 {r[1]}개, {r[2]:,}자)")

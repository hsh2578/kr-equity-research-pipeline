"""인용 검사(종목 공통): 본문·정독 노트의 출처 ID가 실제 자료를 가리키는지 확인한다.

    python citations.py 035760   → 문제가 있으면 종료코드 1 (research.py --finish가 Word 전에 막는다)

표기: [R03-p12] (여러 쪽 [R03-p12-14], 쪽 개념이 없는 공시·신고서는 [D02], [S01], 1차 자료 조사는 [W01])
ID 목록은 sources.source_ids(code) → data/{코드}/source_ids.json (R=증권사 리포트, I=IR, S=증권신고서, D=DART 정기보고서),
W=1차 자료 조사 RA의 data/{코드}/research/W*.md(파일이 있으면 유효, 쪽은 보지 않는다).
인용 정규식은 여기 한 곳에 둔다(ID·CITE·TAG) — style_lint·issue_cards가 가져다 쓴다.
검사: (a) 모르는 ID (b) PDF 쪽수 밖 인용 (c) 투자포인트(### 하나하나, 옛 양식은 증권사 시각과 밸류에이션 사이 절)마다 인용 2개 이상
      (d) 정독 노트(deep/*.md)에 ID 표기가 하나도 없음
옛 방식 종목(source_ids.json이 없고 노트에도 ID가 없음)은 경고만 하고 통과시킨다 — 새로 수집한 종목은 수집 단계가 목록을 만든다.
"""
import json
import re
import sys
from pathlib import Path

from sources import source_ids

DATA = Path(__file__).resolve().parent / "data"
ID = r"[RISDW]\d{2,4}"                                     # 출처 ID 한 개
CITE = re.compile(rf"\[({ID})(?:-p(\d+)(?:-(\d+))?)?\]")    # 검사용 엄격한 꼴 [R03-p12-14]
TAG = re.compile(rf"\[{ID}[^\]]*\]")                        # 본문 꼬리표 전부([R911-p1·p2, 3Q26 발표 전] 포함)
MIN_PER_POINT = 2


def cite_text(s):
    """Word용: '[R03-p12-14]' → '(R03 p.12-14)', '[D02]' → '(D02)'"""
    return CITE.sub(lambda m: f"({m.group(1)}" + (f" p.{m.group(2)}" + (f"-{m.group(3)}" if m.group(3) else "") if m.group(2) else "") + ")", s)


def used(md):
    return [m.group(1) for m in CITE.finditer(md)]


def source_list(code, md):
    """본문에 쓰인 ID만, ID 순서로 'R03 KB증권 2026-10-13 「제목」'"""
    if not used(md):  # 인용이 없으면 목록 파일을 만들지 않는다(옛 방식 종목을 새 방식으로 오인하지 않게)
        return []
    ids = source_ids(code)
    out = []
    for k in sorted(set(used(md))):
        if k in ids:
            out.append(f"{k} {ids[k]['label']}")
        elif k[0] == "W" and (f := next((DATA / code / "research").glob(f"{k}*.md"), None)):   # 1차 자료 조사 노트 — 첫 제목
            head = next((ln for ln in f.read_text(encoding="utf-8").splitlines() if ln.startswith("# ")), f"# {f.stem}")
            out.append(f"{k} {re.sub(rf'^#\s*{k}[\s—–:-]*', '', head).strip() or f.stem}")   # '# W03 — 제목'의 줄표까지 뗀다(2026-12-12 삼현: 출처 목록이 '— 공시: …'로 시작)
    return out


DART_KIND = {"03": ("사업보고서", -1), "05": ("1분기보고서", 0), "08": ("반기보고서", 0), "11": ("3분기보고서", 0)}   # 12월 결산 접수 월 → 보고서


def reader_list(code, md, name=""):
    """독자용 출처 목록(PDF·Word 끝): 내부 ID 없이 'DART 공시 → 증권사 리포트(날짜순) → 기타'. 증권사 제목은 index.json 전체 제목
    (source_ids 라벨은 40자에서 잘린다 — 2026-12-09 최종 심사), 파일 이름 탓에 되풀이된 제목('A B A B …')은 첫 번만."""
    ids = source_ids(code) if used(md) else {}
    full = {}
    for idx in (DATA / "reports").glob("*/index.json"):
        try:
            full.update({str(Path(r["file"])): r for r in json.loads(idx.read_text(encoding="utf-8"))})
        except (ValueError, KeyError):
            continue
    dart, reps, other = [], [], []
    for k in sorted(set(used(md))):
        v = ids.get(k)
        if k[0] == "D" and v and (m := re.match(r"(\d{4})(\d{2})(\d{2})", Path(v["file"]).stem)):
            kind, dy = DART_KIND.get(m.group(2), ("정기보고서", 0))
            dart.append((m.group(0), f"{name}, {int(m.group(1)) + dy}년 {kind}({m.group(1)}-{m.group(2)}-{m.group(3)} 공시), DART"))
        elif k[0] in "RIS" and v:
            r = full.get(str(Path(v["file"])))
            if r:
                t = r.get("title", "")
                head = t[:12]
                if len(t) > 24 and (j := t.find(head, 1)) > 0:
                    t = t[:j]
                reps.append((r.get("date", ""), f"{r.get('broker', '')}, {r.get('date', '')}, 「{t.strip()}」"))
            else:
                reps.append(("", re.sub(r"^(\S+) (\d{4}-\d\d-\d\d) ", r"\1, \2, ", v["label"])))
        else:
            f = next((DATA / code / "research").glob(f"{k}*.md"), None) if k[0] == "W" else None
            t = f.read_text(encoding="utf-8") if f else ""
            if "주 애널리스트" in t.split("\n", 1)[0]:   # 우리가 계산한 메모는 출처가 아니다 — 원자료는 '자료:' 줄에 있다(동성화인텍 29쪽에 '검수 b 반영 계산')
                continue
            m = re.search(r"^- 발행처:\s*([^\n]+)", t, re.M)
            who = re.sub(r"\s*https?://[^\s)]+", "", m.group(1).split(" · ")[0]).strip() if m else ""
            who = re.sub(r"\s*\[W\d+\]", "", who)
            other.extend((f"{who}, " if who and len(who) <= 40 else "") + x.split(" ", 1)[1] for x in source_list(code, f"[{k}]") if " " in x)
    return [s for _, s in sorted(dart)] + [s for _, s in sorted(reps)] + other


def bad_cite(m, ids, code):
    """CITE 매치 하나가 없는 출처·쪽 범위 밖이면 이유, 괜찮으면 None."""
    k, a, b = m.group(1), m.group(2), m.group(3)
    if k[0] == "W":   # 1차 자료 조사 노트 — source_ids에 없고 파일로 확인한다
        return None if any((DATA / code / "research").glob(f"{k}*.md")) else f"모르는 출처 ID {m.group(0)} — data/{code}/research/{k}.md가 없다"
    if k not in ids:
        return f"모르는 출처 ID {m.group(0)} — source_ids.json에 없다"
    pages = ids[k].get("pages")
    if a and pages and max(int(a), int(b or a)) > pages:
        return f"쪽 범위 밖 {m.group(0)} — {ids[k]['label']}는 {pages}쪽"


def check(code, ids=None):
    base = DATA / code
    md = (base / "report.md").read_text(encoding="utf-8")
    ids = source_ids(code) if ids is None else ids
    out = []
    for m in CITE.finditer(md):
        if why := bad_cite(m, ids, code):
            out.append(why)
    am = re.search(r"^#\s*부록", md, re.M)
    main = md[:am.start()] if am else md
    secs = re.split(r"^## ", main, flags=re.M)[1:]
    heads = [s.split("\n", 1)[0] for s in secs]
    pts = []  # 쟁점 = '## 투자포인트' 아래 ### 하나하나(2026-12-07 IR 양식). 옛 양식은 증권사 시각과 밸류에이션 사이 절
    for s, h in zip(secs, heads):
        if re.search(r"투자\s?포인트", h):
            pts += [(x.split("\n", 1)[0], x) for x in re.split(r"^### ", s, flags=re.M)[1:]] or [(h, s)]
    if not pts:
        a = next((i for i, h in enumerate(heads) if re.search(r"증권사|컨센서스", h)), None)
        b = next((i for i, h in enumerate(heads) if re.search(r"(?i)밸류에이션|valuation|적정\s?가치", h)), None)
        pts = [(heads[i], secs[i]) for i in (range(a + 1, b) if a is not None and b is not None else [])]
    for h, s in pts:
        if len(used(s)) < MIN_PER_POINT:
            out.append(f"'{h[:30]}': 인용 {len(used(s))}개({MIN_PER_POINT}개 이상) — 근거 문장 끝에 [R03-p12]처럼 단다")
    notes = sorted((base / "deep").glob("*.md"))
    if notes and not any(CITE.search(f.read_text(encoding="utf-8")) for f in notes):
        out.append("정독 노트(deep/*.md)에 출처 ID가 없다 — reading_rules.md 표기대로 사실 줄 끝에 [R03-p12]")
    return out


FIG = re.compile(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\d.,])\d+\.\d+|(?<![\d.,])\d{3,}(?![\d년])")  # 금액·비율 — 연도·월·작은 정수는 뺀다


def page_mismatch(code, ids=None):
    """인용 쪽 확인 목록(막지 않음): [R03-p12]가 달린 문장의 금액·비율 숫자가 그 쪽 텍스트에 하나도 없으면 적는다.
    2026-12-03 리뷰: 검사를 다 통과한 뒤에도 '출처 오기'가 약 25건 — 인용 쪽이 주장을 안 받쳤다. 계산값·단위 환산이면 오탐이니 검수가 확인한다."""
    base = DATA / code
    md = (base / "report.md").read_text(encoding="utf-8")
    ids = source_ids(code) if ids is None else ids
    pages = {}

    def text(k, a, b):
        if k not in pages:
            f = Path(ids[k].get("file") or "").with_suffix(".txt")
            pages[k] = f.read_text(encoding="utf-8").split("\f") if f.exists() else None
        p = pages[k]
        return None if p is None else "".join(p[i - 1] for i in range(int(a), int(b or a) + 1) if 0 < i <= len(p)).replace(",", "")

    out = []
    for n, ln in enumerate(md.splitlines(), 1):
        for s in re.split(r"(?<=[.])\s+", ln):
            cites = [m for m in CITE.finditer(s) if m.group(2) and m.group(1) in ids]
            figs = {f.replace(",", "") for f in FIG.findall(re.sub(r"20\d\d", " ", CITE.sub(" ", s)))}
            if not cites or not figs:
                continue
            got = [t for m in cites if (t := text(*m.groups())) is not None]
            if got and not any(f in t for f in figs for t in got):
                out.append(f"- {n}줄 {' '.join(m.group(0) for m in cites)}: {', '.join(sorted(figs))} 이 그 쪽에 없음 → {CITE.sub('', s).strip()[:80]}")
    return out


def legacy(code):
    """수집 단계가 ID 목록을 만들기 전에 쓴 종목: 목록 파일도, 노트·본문 인용도 없다."""
    base = DATA / code
    texts = [f.read_text(encoding="utf-8") for f in [*sorted((base / "deep").glob("*.md")), base / "report.md"] if f.exists()]
    return not (base / "source_ids.json").exists() and not any(CITE.search(t) for t in texts)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    code = sys.argv[1]
    if legacy(code):
        print("[경고] 출처 ID 없이 쓴 옛 방식 종목 — 인용 검사를 건너뛴다(다시 수집·정독하면 적용된다)")
        sys.exit(0)
    probs = check(code)
    miss = page_mismatch(code)
    (DATA / code / "cite_check.md").write_text("# 인용 쪽 확인 목록(코드가 뽑음 — 계산값·단위 환산이면 오탐, 검수가 쪽 이미지로 확인)\n\n" + "\n".join(miss) + "\n", encoding="utf-8")
    if miss:
        print(f"[경고] 인용 쪽에 숫자가 없는 문장 {len(miss)}개 → data/{code}/cite_check.md (검수가 확인)")
    for p in probs:
        print("✗", p)
    print(f"문제 {len(probs)}개" + ("" if probs else " — 통과"))
    sys.exit(1 if probs else 0)

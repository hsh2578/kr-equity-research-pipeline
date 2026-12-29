"""주 애널리스트 정독 자료(reading_tasks.md의 A 목록)의 모든 쪽을 미리 PNG로 만들어 둔다(종목 공통).

    python page_images.py 035760 R116 R115 I04 ...   → data/{코드}/pages/{ID}-p{쪽}.png, 쪽수 출력
그림 정독 에이전트와 주 애널리스트가 PDF를 열어 변환하는 시간 없이 이미지를 바로 본다. 이미 있는 파일은 건너뛴다.
"""
import json
import sys
from pathlib import Path

import fitz

DATA = Path(__file__).resolve().parent / "data"
ZOOM = 1.6  # 작은 표 숫자가 읽히는 정도(가로 약 950px)


def render(code, ids, pages=None):
    reg = json.loads((DATA / code / "source_ids.json").read_text(encoding="utf-8"))
    out = DATA / code / "pages"
    out.mkdir(exist_ok=True)
    made = {}
    for k in ids:
        f = Path(reg[k]["file"])
        if f.suffix.lower() != ".pdf" or not f.exists():
            continue
        with fitz.open(f) as d:
            want = range(1, len(d) + 1) if not pages or k not in pages else pages[k]
            for n in want:
                png = out / f"{k}-p{n}.png"
                if not png.exists():
                    d[n - 1].get_pixmap(matrix=fitz.Matrix(ZOOM, ZOOM)).save(png)
            made[k] = len(list(want))
    return made


def spec_pages(spec):
    """'3-9,14' → [3, 4, …, 9, 14]"""
    return sorted({n for part in spec.split(",") for n in range(int(part.split("-")[0]), int(part.split("-")[-1]) + 1)})


def pages_in(text):
    """'R115-p1·p2', 'R124-p1-28', 'I01-p3~5', 'I01-p1, I01-p2' 같은 쪽 표기를 {ID-p쪽}으로 편다."""
    import re
    got = set()
    # 이어지는 쪽은 '·p2'/'·2', ',p2'(쉼표 뒤는 p 필수 — '3Q26' 같은 숫자를 쪽으로 오인하지 않게), 범위는 '-28'/'~5'(공백·줄바꿈 없이)
    for sid, tail in re.findall(r"([RISD]\d{2,4})-p(\d+(?:(?:·p?|,[ \t]*p|[~\-]p?)\d+)*)", text):
        nums = re.findall(r"\d+|[~\-]", tail)
        for i, t in enumerate(nums):
            if t.isdigit():
                if i == 0 or nums[i - 1] not in "~-":  # 범위 끝은 아래에서 범위로만 더한다
                    got.add(f"{sid}-p{int(t)}")
            elif 0 < i < len(nums) - 1:  # 범위
                a, b = int(nums[i - 1]), int(nums[i + 1])
                if a <= b <= a + 300:  # 날짜·금액이 붙은 것은 범위로 보지 않는다
                    got.update(f"{sid}-p{n}" for n in range(a, b + 1))
    return got


def coverage(code):
    """정독 목록 A의 쪽 이미지(={ID}-p{쪽})가 카드(deep/cards_*.md — 인용 쪽 + '버린 쪽')나 옛 그림 노트(figures_*.md)에 나오는지 — 빠진 쪽 목록.
    B(훑기)의 '볼 쪽' 이미지는 세지 않는다(덕산네오룩스 R118-p112). reading_tasks.md가 없으면 pages/ 전부."""
    base = DATA / code
    want = {p.stem for p in (base / "pages").glob("*.png")}
    rt = base / "reading_tasks.md"
    if rt.exists():
        from research import direct_ids, image_specs
        a = {}
        txt = rt.read_text(encoding="utf-8")
        skip = direct_ids(txt)   # 쓰는 사람이 직접 읽는 자료는 쪽 일기를 요구하지 않는다(카드 파일에 ID만 — issue_cards.direct_unread)
        for s in image_specs(txt):   # 'R05:3-7,9' = 그 쪽만, 'R01' = 전 쪽
            if s.partition(":")[0] in skip:
                continue
            k, _, spec = s.partition(":")
            a[k] = set(spec_pages(spec)) if spec else None
        want = {w for w in want if (k := w.split("-p")[0]) in a and (a[k] is None or int(w.split("-p")[1]) in a[k])}
    text = "".join(f.read_text(encoding="utf-8") for pat in ("cards_*.md", "figures_*.md") for f in (base / "deep").glob(pat))
    return sorted(want - pages_in(text), key=lambda s: (s.split("-p")[0], int(s.split("-p")[1])))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ids, pages = [], {}
    for a in sys.argv[2:]:  # 'R110:3-9,14' = 그 쪽만(산업 리포트), 'R110' = 전 쪽
        k, _, spec = a.partition(":")
        ids.append(k)
        if spec:
            pages[k] = spec_pages(spec)
    r = render(sys.argv[1], ids, pages)
    print(r, "합계", sum(r.values()), "쪽")

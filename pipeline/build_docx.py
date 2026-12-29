"""본문 마크다운 → Word(.docx). 참고 리포트 글 서식: 면책 3줄, '주제 : 한 줄 결론' 소제목, 그림+캡션.

    python build_docx.py 290550   (data/{코드}/report.md → output/{종목}/{종목}_{날짜}.docx)

마크다운 문법(이것만 지원):
  # 제목            → 문서 제목
  ## 소제목         → 섹션 제목
  ### 소소제목      → 절 안 번호 소제목
  ![캡션](경로)     → 그림(본문 폭) + 회색 캡션. 경로는 data/{코드}/ 기준
  - 항목            → 글머리표
  | 표 |            → 표(첫 줄 머리글, 둘째 줄 --- 구분선)
  **굵게**          → 굵게
  빈 줄            → 문단 구분
"""
import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

DATA = Path(__file__).resolve().parent / "data"
OUT = Path(__file__).resolve().parent / "output"
FONT = "맑은 고딕"
ACCENT = RGBColor(0xE4, 0x57, 0x2E)
GRAY = RGBColor(0x80, 0x80, 0x80)
TAGS = re.compile(r"\s?(\[[RISDWI]\d{2,4}(?:-p\d+[^\]]*)?\]|\([RISDWI]\d{2,4}(?: p\.\d+(?:-\d+)?)?\))")


def font(run, size=10.5, bold=False, color=None):
    run.font.name = FONT
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)  # 한글 글꼴
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color


def rule(p, where="bottom"):
    """단락 위/아래 0.5pt 회색 선(증권사 캡션·출처 구분선)."""
    from docx.oxml import OxmlElement
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    e = OxmlElement(f"w:{where}")
    for k, v in (("w:val", "single"), ("w:sz", "4"), ("w:space", "1"), ("w:color", "808080")):
        e.set(qn(k), v)
    bdr.append(e)
    pPr.append(bdr)


def inline(p, text, size=10.5, color=None):
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if part:
            font(p.add_run(part), size, bold=i % 2 == 1, color=color)


def table(doc, rows):
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows if not re.match(r"^\|?\s*:?-{3}", r)]
    t = doc.add_table(rows=len(cells), cols=len(cells[0]))
    t.style = "Table Grid"  # 증권사 표: 머리글 옅은 파랑(#DEEAF6), 줄무늬 없음, 얇은 회색 선
    # 열 폭 = 열별 최대 글자 수 비례(4~60자로 자름) — 같은 폭이면 '핵심 논리' 같은 긴 글 열이 한 글자씩 세로로 찍힌다(피엠티 부록)
    sec = doc.sections[0]
    lens = [max(4, min(60, max(len(r[j]) if j < len(r) else 0 for r in cells))) for j in range(len(cells[0]))]
    t.autofit = False
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    for i, row in enumerate(cells):
        for j in range(len(cells[0])):
            t.cell(i, j).width = int((sec.page_width - sec.left_margin - sec.right_margin) * lens[j] / sum(lens))
        for j, c in enumerate(row[:len(cells[0])]):
            cell = t.cell(i, j)
            p = cell.paragraphs[0]
            inline(p, c, 9)
            if i == 0:
                for r in p.runs:
                    r.font.bold = True
                sh = OxmlElement("w:shd")
                sh.set(qn("w:val"), "clear"), sh.set(qn("w:color"), "auto"), sh.set(qn("w:fill"), "DEEAF6")
                cell._tc.get_or_add_tcPr().append(sh)
    borders = OxmlElement("w:tblBorders")
    for edge, sz in (("top", 8), ("bottom", 8), ("insideH", 4), ("left", 0), ("right", 0), ("insideV", 4)):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single" if sz else "nil"), e.set(qn("w:sz"), str(sz)), e.set(qn("w:color"), "7F7F7F")
        borders.append(e)
    t._tbl.tblPr.append(borders)
    if len(cells) <= 12:  # 작은 표는 쪽 사이에서 나뉘지 않게(머리글만 쪽 끝에 남는 것 방지)
        for row in t.rows[:-1]:
            for cell in row.cells:
                for para in cell.paragraphs:
                    para.paragraph_format.keep_with_next = True
    doc.add_paragraph()


AUTHOR = ""   # 표지 작성자. 비우면 표기 안 함
NOTICE = ["고지", "작성 기준일: {asof}. 이 자료는 공시·증권사 리포트·회사 IR 자료 등 공개 자료를 바탕으로 작성했다.",
          "투자 권유가 아니며 매수·매도 의견과 목표주가를 제시하지 않는다. 증권사 숫자는 각 사 추정이고, '자체 추정'은 본문에 밝힌 가정에 따른 계산이다.",
          "모든 투자 판단과 그 결과는 투자자 본인에게 있다."]


def notice(code):
    """고지 문구. 목표주가가 실린 리포트(numbers.json에 target.)만 목표주가 문장을 바꾼다."""
    nj = DATA / code / "numbers.json"
    if not (nj.exists() and '"target.기본@' in nj.read_text(encoding="utf-8")):
        return NOTICE
    return [x.replace("매수·매도 의견과 목표주가를 제시하지 않는다.", "매수·매도 의견을 제시하지 않는다. 목표주가는 본문에 밝힌 이익과 배수로 계산한 값이며 실제 주가를 보장하지 않는다.") for x in NOTICE]


def build(code, src="report.md"):  # src="blog.md"면 블로그용 요약판(파일명 끝에 _블로그)
    meta = json.loads((DATA / code / "meta.json").read_text(encoding="utf-8"))
    md = (DATA / code / src).read_text(encoding="utf-8")
    if src == "blog.md":   # 공개 게시용 — 증권사 캡처·긴 원문 인용·고지 누락이 있으면 만들지 않는다(저작권·법적 위험, 2026-12-03)
        import blog_check
        if probs := blog_check.check(code):
            raise SystemExit("블로그 게시 검사 실패 — python blog_check.py " + code + "\n" + "\n".join(probs))
    from citations import reader_list
    refs = reader_list(code, md, meta["name"])  # 본문에 쓴 출처 → 끝에 목록(내부 ID 없이, 전체 제목 — 2026-12-09 최종 심사)
    # Word 본문에서는 출처 꼬리표([R911-p3]·[D20]·[W01-p14]·(R911 p.3))를 숨긴다 — report.md에는 남아 검사·출처 목록에 쓰인다.
    # 표·그림 아래 '자료:' 줄은 그대로 둔다
    md = "\n".join(ln if ln.lstrip().startswith("자료") else TAGS.sub("", ln) for ln in md.splitlines())
    if refs:
        md += "\n\n## 출처 목록\n\n" + "\n".join(f"- {r}" for r in refs) + "\n"
    doc = Document()
    for s in doc.sections:
        s.left_margin = s.right_margin = Cm(2.2)
        s.top_margin = s.bottom_margin = Cm(2.0)
    width = doc.sections[0].page_width - doc.sections[0].left_margin - doc.sections[0].right_margin
    lines, i, title = md.splitlines(), 0, None
    para = []
    fig_no = 0
    logo = DATA / code / "logo.png"
    if logo.exists():  # 첫머리 회사 로고 — 읽을 수 없는 파일이면 표지를 깨지 않고 뺀다
        try:
            doc.add_picture(str(logo), width=Cm(2.0))
        except Exception as e:
            print(f"[경고] 로고 생략({logo.name}): {type(e).__name__}")

    def flush():
        if para:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.4
            inline(p, " ".join(para))
            para.clear()

    cover = src == "report.md"  # IR협의회 표지: 제목 → ■ 체크포인트 3줄 → Key Data 표 → 쪽 넘김

    def key_data():
        from facts_calc import _num, cover_skip
        skip = cover_skip(DATA / code)
        nj = DATA / code / "numbers.json"
        N = json.loads(nj.read_text(encoding="utf-8")) if nj.exists() else {}
        pick = lambda pre: next(((k, v) for k, v in N.items() if k.startswith(pre)), (None, None))  # noqa: E731
        rows = []
        for pre, lab in (("target.기본@", "목표주가(원)"), ("target_gap.기본@", "현재가 대비(%)"), ("price@", "주가(원)"), ("mcap@", "시가총액(억원)"), ("per.TTM@", "PER(최근 4분기, 배)"), ("per_fwd12@", "PER(12개월 선행·시장 예상, 배)"), ("pbr@", "PBR(배)"), ("div_yield@", "배당수익률(%)"),
                         ("pbr.band_pct@", "PBR 밴드 위치(%, 월말 {m}개월)"), ("peer.discount_pbr@", "피어 대비 PBR 할인(+)·할증(−)(%)")):
            k, v = pick(pre)
            lab = lab.format(m=int((pick("pbr.band_months@")[1] or {"v": 0})["v"])) if "{m}" in lab else lab
            if v and pre in ("per_fwd12@", "div_yield@") and k.split("@")[1] != (pick("price@")[0] or k).split("@")[1]:   # FnGuide 화면 날짜가 주가 기준일과 다르면 밝힌다
                lab = f"{lab[:-1]}, {k[-5:]})"
            if v and pre not in skip:
                rows.append(f"| {lab} | {_num(v['v'], 0 if v['unit'] in ('원', '억원') else 1)} |")
        if rows:
            d = next((k.split("@")[1] for k in N if k.startswith("price@")), "")
            h = doc.add_paragraph()
            font(h.add_run(f"Key Data ({d} 기준)"), 11, bold=True, color=ACCENT)
            table(doc, ["| 항목 | 값 |", "|---|---:|"] + rows)
            src_p = doc.add_paragraph()
            font(src_p.add_run("자료: DART, KRX, FnGuide, 자체 계산"), 8, color=RGBColor(0x59, 0x59, 0x59))

    while i < len(lines):
        ln = lines[i].rstrip()
        if cover and ln.startswith("## "):  # 첫 절 앞에서 표지를 닫는다
            flush()
            key_data()
            if AUTHOR:  # 표지 작성자 표기(사용자 지시 2026-12-08)
                a = doc.add_paragraph()
                a.paragraph_format.space_before = Pt(18)
                font(a.add_run(f"작성: {AUTHOR}"), 11, bold=True)
            doc.add_page_break()
            cover = False
        if ln.startswith("■ "):  # 표지·요약 체크포인트(개조식)
            flush()
            b = doc.add_paragraph()
            b.paragraph_format.space_after = Pt(4)
            inline(b, ln, 11)
        elif ln.startswith("# "):
            flush()
            title = ln[2:]
            if src == "report.md" and title != "부록":
                top = doc.add_paragraph()
                font(top.add_run(f"{meta['name']}({meta['code']}) | 기업분석"), 9, color=RGBColor(0x59, 0x59, 0x59))
            h = doc.add_paragraph()
            font(h.add_run(title), 18, bold=True)
        elif ln.startswith("### "):  # 절 안 번호 소제목(IR협의회 '1) …' 꼴)
            flush()
            h = doc.add_paragraph()
            h.paragraph_format.space_before = Pt(10)
            h.paragraph_format.space_after = Pt(4)
            h.paragraph_format.keep_with_next = True
            font(h.add_run(ln[4:]), 11.5, bold=True)
        elif ln.startswith("## "):
            flush()
            h = doc.add_paragraph()
            h.paragraph_format.space_before = Pt(16)
            h.paragraph_format.space_after = Pt(6)
            font(h.add_run(ln[3:]), 14, bold=True, color=ACCENT)
        elif len(pair := re.findall(r"!\[(.*?)\]\((.+?)\)", ln)) == 2:  # 한 줄에 그림 2개 → 나란히(증권사 2단 배치)
            flush()
            t = doc.add_table(rows=2, cols=2)
            for j, (cap_txt, rel) in enumerate(pair):
                cell = t.cell(0, j)
                img = DATA / code / rel
                if img.exists():
                    cell.paragraphs[0].add_run().add_picture(str(img), width=int(width * 0.48))
                cp = t.cell(1, j).paragraphs[0]
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                font(cp.add_run(cap_txt), 8, color=GRAY)
            doc.add_paragraph()
        elif m := re.match(r"!\[(.*?)\]\((.+?)\)", ln):
            flush()
            img = DATA / code / m.group(2)
            own = m.group(2).startswith("charts/")
            if own:  # 직접 그린 도표: 증권사처럼 위에 '도표 N. 회사, 제목' + 아래 선
                fig_no += 1
                cap = doc.add_paragraph()
                cap.paragraph_format.space_before = Pt(8)
                cap.paragraph_format.space_after = Pt(3)
                cap.paragraph_format.keep_with_next = True
                font(cap.add_run(f"도표 {fig_no}. {meta['name']}, {m.group(1)}"), 9, bold=True)
                rule(cap, "bottom")
            if img.exists():  # 직접 그린 도표는 그린 크기 그대로(배율 1.0), 증권사 캡처는 70% 폭
                side = img.with_suffix(".json")
                spec = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}
                if own and spec.get("size"):
                    wd = Cm(spec["size"][0])
                else:  # 캡처: 가로로 긴 표·도표는 본문 폭 전체(글자가 읽히게), 쪽 전체(IR 장표)는 80%
                    from PIL import Image
                    iw, ih = Image.open(img).size
                    wd = int(width * (1.0 if iw / ih > 1.6 else 0.8))
                doc.add_picture(str(img), width=wd)
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.LEFT if own else WD_ALIGN_PARAGRAPH.CENTER
                if own and spec.get("src"):  # 출처는 그림 밖 6.5pt, 위 선
                    sp = doc.add_paragraph()
                    sp.paragraph_format.space_before = Pt(2)
                    sp.paragraph_format.space_after = Pt(6)
                    font(sp.add_run(spec["src"]), 6.5)
                    rule(sp, "top")
            else:
                inline(doc.add_paragraph(), f"[그림 없음: {m.group(2)}]", color=ACCENT)
            if not own:  # 증권사 캡처는 아래에 출처 캡션
                c = doc.add_paragraph()
                c.alignment = WD_ALIGN_PARAGRAPH.CENTER
                font(c.add_run(m.group(1)), 9, color=GRAY)
        elif ln.startswith(">"):  # '> 측주: …'(PDF는 왼쪽 측주 열)·인용 → Word는 작은 회색 단락
            flush()
            inline(doc.add_paragraph(), re.sub(r"^>\s*(측주\s*[:：]\s*)?", "", ln), 9, color=GRAY)
        elif ln.startswith("- "):
            flush()
            inline(doc.add_paragraph(style="List Bullet"), ln[2:])
        elif ln.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            table(doc, rows)
            continue
        elif not ln.strip():
            flush()
        else:
            para.append(ln.strip())
        i += 1
    flush()
    asof = re.search(r"기준일[:：]?\s*(\d{4}-\d{2}-\d{2})", md)
    tj = DATA / code / "tech.json"
    if not asof and tj.exists():  # IR 양식 제목에는 기준일이 없다 — tech.json 기준일
        asof = re.search(r"(\d{4}-\d{2}-\d{2})", json.loads(tj.read_text(encoding="utf-8")).get("기준일", ""))
    if src == "report.md":  # 마지막 쪽 고지(IR협의회 리포트처럼) — 본문에는 쓰지 않는다
        doc.add_page_break()
        for k, s in enumerate(notice(code)):
            p = doc.add_paragraph()
            font(p.add_run(s.format(asof=asof.group(1) if asof else "미표기")), 9, bold=k == 0, color=GRAY)
    OUT.mkdir(exist_ok=True)
    # 검수(factcheck*.md)를 거치지 않은 Word는 '_초안' — 2026-12-03 리뷰: 산일전기·삼현은 검수 없이 확정본처럼 나갔다
    from thesis_check import lite, review_missing  # 검수 지적(심각·중간)마다 fixes.md 처리 줄이 있어야 뗀다
    draft = ("_lite" if lite() else "") + ("_초안" if review_missing(code) else "")   # _lite = 가벼운 판(--finish --lite)
    f = OUT / meta['name'] / f"{meta['name']}_{asof.group(1) if asof else 'draft'}{'' if src == 'report.md' else '_' + Path(src).stem}{draft}.docx"
    f.parent.mkdir(parents=True, exist_ok=True)  # output/{회사}/ — 종목별 폴더
    keep_previous(f)  # 2026-12-07: 피엠티 2회차가 1회차 Word를 같은 이름으로 덮어써 비교본이 사라졌다
    try:
        doc.save(f)
    except PermissionError:  # Word에서 열려 있으면 새 이름으로
        n = 2
        while (g := f.with_name(f"{f.stem}_v{n}{f.suffix}")).exists():
            n += 1
        doc.save(g)
        f = g
    return f


def keep_previous(f):
    """같은 이름 결과물이 있으면 {이름}_이전으로 옮겨 한 벌 남긴다(직전 실행과 비교용)."""
    try:
        if f.exists():
            f.replace(f.with_name(f"{f.stem}_이전{f.suffix}"))
    except OSError:  # 뷰어에서 열려 있으면 아래 저장이 새 이름(_v2)으로 간다
        pass


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(build(*sys.argv[1:3]))

"""본문 마크다운 → PDF(한국IR협의회 기업분석 리포트 배치). Word(build_docx.py)보다 읽기 좋은 최종 산출물.

    python build_pdf.py 147760   (data/{코드}/report.md → output/{종목}/{종목}_{기준일}.pdf)

해석 규칙은 build_docx.py와 같다(그림 경로는 data/{코드}/ 기준, 출처 꼬리표는 숨기고 '자료:' 줄과 부록 '출처 목록'은 둔다,
마지막 쪽 고지 문구는 build_docx.NOTICE, 파일 이름·기준일·'_초안' 규칙도 같다). 배치는 이렇게 나눈다:

  표지(1쪽)   # 제목(‘회사 : 제목’이면 콜론 뒤가 제목) · ■ 체크포인트 · Key Data 표(numbers.json·tech.json·facts.json)
              · 주가 도표(charts/10_price*.png)
  요약(2쪽)   첫 ## 앞의 나머지 글(한 줄 전체가 **굵게**인 줄은 빨간 요약 소제목) + 아래에 첫 ## 앞의 표와
              그 '자료:'·'주:' 줄(Forecast 표). IR협의회도 Forecast 표는 2쪽에 둔다 — 표지에 넣으면 한 쪽을 넘는다
  본문        ## → 장 띠(색 띠). ‘A : B’면 A는 띠 위 작은 머리표, B가 띠 글자
              ### → 번호 붙은 절 제목(빨간 네모 번호). 콜론 처리는 ##와 같다
              왼쪽 좁은 열 = 측주, 오른쪽 넓은 열 = 본문
  부록        # 부록 뒤 — 측주 열 없이 본문 폭 전체(넓은 표용)

측주 규칙:
  - 소제목(## 또는 ###) 바로 아래 '> 측주: 문장' 줄(1~4줄, 줄마다 한 항목)을 측주로 쓴다. 본문 흐름에서 빠진다.
  - 절 중간에 '> 측주:' 블록이 나오면 그 자리부터 새 측주 칸이 시작된다(IR협의회처럼 문단 묶음마다 측주).
  - 측주 블록이 없는 소절은 소제목 문구(콜론이 있으면 콜론 뒤)를 자동 측주로 쓴다.
  - '측주:'가 아닌 '> ' 줄은 인용 상자로 그린다.

그 밖: 한 줄 전체 **굵게** → 본문에서는 표·그림 제목 꼴, '자료:'·'주:'로 시작하는 줄 → 작은 회색 출처 줄,
표는 위아래 굵은 선·얇은 행 선·숫자 열 오른쪽 정렬·열 폭은 열별 최대 글자 수 비례(4~60자로 자름, build_docx와 같음).
HTML → Playwright chromium page.pdf(A4, 머리글·바닥글 쪽번호). 표지 쪽 머리글·바닥글은 PyMuPDF로 지운다.
"""
import base64
import html
import json
import re
import sys
from pathlib import Path

from build_docx import DATA, OUT, notice

FONT = "'Pretendard', 'Malgun Gothic', '맑은 고딕', sans-serif"
RED = "#C00000"
# 출처 꼬리표: [R911-p3] [D20] [W01-p14] [R911-p1·p2, 3Q26 발표 전] [S02 사업위험 아] (R911 p.3) — build_docx.TAGS보다 넓게
TAGS = re.compile(r"\s?(\[[RISDWI]\d{2,4}(?:[-\s][^\]]*)?\]|\([RISDWI]\d{2,4}(?: p\.\d+(?:-\d+)?)?\))")
NUM = re.compile(r"^약?[+\-−]?\(?[\d,]*\.?\d+\)?(%|배|억원|조원|원)?$|^(적자|적지|적전|흑전|흑지|N/?A|-|–|—)$")
SIDE = re.compile(r"^>\s*측주\s*[:：]\s*(.+)$")


def strip_tags(line):
    """출처 꼬리표를 지운다. build_docx와 달리 '자료:' 줄의 꼬리표([R911-p3])도 지운다 — 독자에게는 내부 ID일 뿐이고 출처는 부록 목록에 있다."""
    return TAGS.sub("", line)


def split_heading(text):
    """'A : B' → ('A', 'B'), 콜론 없으면 ('', text)."""
    a, sep, b = text.partition(" : ")
    return (a.strip(), b.strip()) if sep and b.strip() else ("", text.strip())


def inline(text):
    t = html.escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)


def cells_of(rows):
    return [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows if not re.match(r"^\|?\s*:?-{3}", r)]


def vis(s):
    """보이는 폭(한글 1, 영문·숫자·기호 0.55)."""
    return sum(1 if ord(c) > 0x2E7F else 0.55 for c in s)


def col_widths(cells, avail=70):
    """열 폭(%) = 열별 최대 글자 폭 비례(4~60자로 자름 — build_docx와 같은 생각). 머리글은 두 줄로 접힐 수 있어 반만 센다.
    폭 합이 한 줄(avail, 본문 폭·7~8pt 기준 한글 글자 수)을 넘으면 짧은 열(12 이하)은 제 폭을 지키고
    긴 글 열끼리 남은 폭을 나눈다 — 비례만 쓰면 '증권사' 같은 짧은 열이 한 글자씩 세로로 찍힌다."""
    n = len(cells[0])
    lens = []
    for j in range(n):
        body = max((vis(r[j]) for r in cells[1:] if j < len(r)), default=0)
        word = max((vis(w) for w in cells[0][j].split()), default=0)  # 머리글 낱말은 쪼개지지 않게
        lens.append(max(3, min(60, max(body, word, vis(cells[0][j]) * 0.6))) + 1)  # +1 = 칸 안 여백
    if sum(lens) > avail:
        short = sum(x for x in lens if x <= 12)
        longs = sum(x for x in lens if x > 12)
        if longs and short < avail:
            lens = [x if x <= 12 else max(12, x * (avail - short) / longs) for x in lens]
    return [round(100 * x / sum(lens), 1) for x in lens]


def numeric_cols(cells):
    """본문 행의 비지 않은 칸이 모두 숫자꼴인 열(첫 열 제외)."""
    out = []
    for j in range(len(cells[0])):
        vals = [r[j] for r in cells[1:] if j < len(r) and r[j]]
        out.append(j > 0 and bool(vals) and all(NUM.match(v.replace(" ", "").strip("*")) for v in vals))
    return out


def table_html(rows):
    cells = cells_of(rows)
    if not cells:
        return ""
    w, num = col_widths(cells), numeric_cols(cells)
    # 짧은 열(날짜·의견처럼 본문 칸 폭 8 이하)은 줄바꿈하지 않는다 — 머리글은 접혀도 된다
    short = [max((vis(r[j]) for r in cells[1:] if j < len(r)), default=0) <= 8 for j in range(len(cells[0]))]
    cls = ' class="wide"' if len(cells[0]) >= 8 else ""
    out = [f"<table{cls}><colgroup>" + "".join(f'<col style="width:{x}%">' for x in w) + "</colgroup>"]
    if cls:   # 열이 많은 표에서 '2026Q4F'가 두 줄로 접힌다 — 도표와 같은 짧은 꼴(4Q26F)로
        cells = [[re.sub(r"^20(\d\d)Q([1-4])([AFE]?)$", r"\2Q\1\3", c.strip()) for c in cells[0]]] + cells[1:]
    for i, r in enumerate(cells):
        tag = "th" if i == 0 else "td"
        tds = "".join(f'<{tag} class="{"n" if num[j] else ""}{" nw" if short[j] and i else ""}">{inline(c)}</{tag}>'
                      for j, c in enumerate(r[:len(cells[0])]))
        out.append(("<thead>" if i == 0 else "") + f"<tr>{tds}</tr>" + ("</thead><tbody>" if i == 0 else ""))
    return "".join(out) + "</tbody></table>"


def img_uri(p):
    mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


class Ctx:
    def __init__(self, code, meta):
        self.code, self.meta, self.fig = code, meta, 0


def figure_html(ctx, cap, rel, half=False, srcs=""):
    """srcs = 그림 바로 아래 '자료:'·'주:' 줄 HTML — 그림과 한 덩어리로 둔다(자료 줄이 다음 쪽 맨 위로 홀로 넘어가지 않게, 2026-12-09 최종 심사)."""
    img = DATA / ctx.code / rel
    own = rel.startswith("charts/")
    ctx.fig += 1  # 캡처 그림도 직접 그린 도표와 한 번호 체계(최종 심사: 캡처에만 번호가 없었다)
    title = f"도표 {ctx.fig}. {cap}"
    if not img.exists():
        return f'<div class="fig"><div class="ftitle">{inline(title)}</div><p class="missing">[그림 없음: {html.escape(rel)}]</p>{srcs}</div>'
    style = ""
    if not half:
        if own:
            side = img.with_suffix(".json")
            spec = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}
            if spec.get("size"):
                style = f"width:{spec['size'][0]}cm"
        else:  # 캡처: 가로로 긴 표·도표는 본문 폭 전체, 쪽 전체(IR 장표)는 80% (build_docx와 같다)
            from PIL import Image
            iw, ih = Image.open(img).size
            style = f"width:{100 if iw / ih > 1.3 else 70}%"   # 쪽 절반을 차지하던 캡처(최종 심사 8·9쪽)는 본문 폭의 70%
    return (f'<div class="fig{" half" if half else ""}"><div class="ftitle">{inline(title)}</div>'
            f'<img src="{img_uri(img)}" style="{style}">{srcs}</div>')


def body_html(lines, ctx, sidenotes=True):
    """본문 줄 → HTML. 측주 열을 쓰면 블록마다 <div class=blk><aside>측주</aside><div class=main>…</div></div>."""
    out = []
    blk = {"side": [], "body": []}
    para = []

    def flush_para():
        if para:
            blk["body"].append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()

    def close_blk():
        flush_para()
        if blk["body"]:  # 글 없는 측주만 남은 칸(내용 없이 ### 로 바로 넘어가는 ##)은 버린다
            if sidenotes:
                side = "".join(f"<p>{inline(s)}</p>" for s in blk["side"])
                out.append(f'<div class="blk"><aside class="side">{side}</aside><div class="main">{"".join(blk["body"])}</div></div>')
            else:
                out.append("".join(blk["body"]))
        blk["side"], blk["body"] = [], []

    def new_blk(auto_side):
        close_blk()
        blk["side"] = [auto_side] if auto_side else []

    sec_no = 0
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if m := SIDE.match(ln):
            flush_para()
            sides = []
            while i < len(lines) and (m := SIDE.match(lines[i].rstrip())):
                sides.append(m.group(1).strip())
                i += 1
            if blk["body"] and not blk.get("only_head"):
                close_blk()
            blk["side"] = sides[:4]
            continue
        if ln.startswith("## "):
            new_blk(None)
            kick, title = split_heading(ln[3:])
            sec_no = 0
            if sidenotes:
                out.append(f'<div class="band">{f"<span class=kick>{inline(kick)}</span>" if kick else ""}'
                           f'<span class="bt">{inline(title)}</span></div>')
                blk["side"] = [title]
            else:
                out.append(f'<h2 class="ah">{inline(ln[3:])}</h2>')
            blk["only_head"] = True
        elif ln.startswith("### "):
            close_blk()
            kick, title = split_heading(ln[4:])
            sec_no += 1
            blk["side"] = [title] if sidenotes else []
            blk["body"].append(f'<h3><span class="no">{sec_no}</span>{f"<span class=kick>{inline(kick)}</span>" if kick else ""}{inline(title)}</h3>')
            blk["only_head"] = True
        elif len(pair := re.findall(r"!\[(.*?)\]\((.+?)\)", ln)) == 2:
            flush_para()
            blk["body"].append('<div class="pair">' + "".join(figure_html(ctx, c, r, half=True) for c, r in pair) + "</div>")
            blk["only_head"] = False
        elif m := re.match(r"!\[(.*?)\]\((.+?)\)", ln):
            flush_para()
            k = i + 1
            while k < len(lines) and not lines[k].strip():
                k += 1
            srcs = []
            while k < len(lines) and re.match(r"^(자료|주)\s*[:：]", lines[k].strip()):
                srcs.append(f'<p class="src">{inline(lines[k].strip())}</p>')
                k += 1
            blk["body"].append(figure_html(ctx, m.group(1), m.group(2), srcs="".join(srcs)))
            blk["only_head"] = False
            if srcs:
                i = k
                continue
        elif ln.startswith("|"):
            flush_para()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            srcs = []  # 표 아래(빈 줄 건너) '자료:'·'주:' 줄은 표와 한 덩어리 — 쪽을 넘어 갈라지지 않게(.tb)
            k = i
            while k < len(lines) and not lines[k].strip():
                k += 1
            while k < len(lines) and re.match(r"^(자료|주)\s*[:：]", lines[k].strip()):
                srcs.append(f'<p class="src">{inline(lines[k].strip())}</p>')
                k += 1
            if srcs:
                i = k
            cap = ""
            if blk.pop("tb_title", None) is not None:   # 표 바로 위 굵은 줄 = 표 제목(그림과 같은 번호 체계 — IR협의회 표에는 제목이 있다, 2026-12-09 재심사)
                ctx.fig += 1
                cap = f'<div class="ftitle">{inline(f"도표 {ctx.fig}. {blk.pop("tb_cap")}")}</div>'
            blk["body"].append(f'<div class="tb">{cap}{table_html(rows)}{"".join(srcs)}</div>')
            blk["only_head"] = False
            continue
        elif re.match(r"^(자료|주)\s*[:：]", ln.strip()):
            flush_para()
            blk["body"].append(f'<p class="src">{inline(ln.strip())}</p>')
        elif re.fullmatch(r"\*\*(.+)\*\*", ln.strip()):
            flush_para()
            nxt = next((x for x in lines[i + 1:] if x.strip()), "")
            if nxt.startswith("|"):
                blk["tb_title"], blk["tb_cap"] = True, ln.strip()[2:-2]
            else:
                blk["body"].append(f'<p class="bh">{inline(ln.strip()[2:-2])}</p>')
        elif ln.startswith("> "):
            flush_para()
            blk["body"].append(f"<blockquote>{inline(ln[2:])}</blockquote>")
        elif re.match(r"^\d+\.\s", ln):  # 번호 목록(부록 '확인이 필요한 질문')
            flush_para()
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s", lines[i]):
                items.append(f"<li>{inline(re.sub(r'^\d+\.\s*', '', lines[i]).strip())}</li>")
                i += 1
            blk["body"].append("<ol>" + "".join(items) + "</ol>")
            blk["only_head"] = False
            continue
        elif ln.startswith("- "):
            flush_para()
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline(lines[i][2:].strip())}</li>")
                i += 1
            blk["body"].append("<ul>" + "".join(items) + "</ul>")
            blk["only_head"] = False
            continue
        elif not ln.strip():
            flush_para()
        else:
            para.append(ln.strip())
            blk["only_head"] = False
        i += 1
    close_blk()
    return "\n".join(out)


def key_data(code):
    """표지 Key Data 표의 (항목, 값) 행 — build_docx.key_data와 같은 numbers.json 값 + tech.json·facts.json."""
    base = DATA / code
    N = json.loads((base / "numbers.json").read_text(encoding="utf-8")) if (base / "numbers.json").exists() else {}
    T = json.loads((base / "tech.json").read_text(encoding="utf-8")) if (base / "tech.json").exists() else {}
    F = json.loads((base / "facts.json").read_text(encoding="utf-8")) if (base / "facts.json").exists() else {}
    pick = lambda pre: next((v for k, v in N.items() if k.startswith(pre)), None)  # noqa: E731
    from facts_calc import _num, cover_skip
    rows, skip = [], cover_skip(base)
    for pre, lab in (("price@", "현재주가(원)"), ("mcap@", "시가총액(억원)"), ("per.TTM@", "PER(최근 4분기, 배)"), ("per_fwd12@", "PER(12개월 선행·시장 예상, 배)"), ("pbr@", "PBR(배)"), ("div_yield@", "배당수익률(%)"),
                     ("pbr.band_pct@", "PBR 밴드 위치(월말 {m}개월)"), ("peer.discount_pbr@", "피어 대비 PBR")):
        v = pick(pre)
        if "{m}" in lab:
            lab = lab.format(m=int((pick("pbr.band_months@") or {"v": 0})["v"]))
        if not v or pre in skip:
            continue
        if pre in ("per_fwd12@", "div_yield@") and not v["src"].endswith(T.get("기준일", "")):   # FnGuide 화면 날짜가 주가 기준일과 다르면 밝힌다
            lab = f"{lab[:-1]}, {v['src'][-5:]})"
        x = v["v"]  # 2026-12-08 덕산네오룩스: '할인(+)·할증(−) −42.1'·'밴드 위치 0.0'은 독자가 부호를 풀어야 했다 → 말로
        if pre == "peer.discount_pbr@":
            rows.append((lab, f"{'할인' if x >= 0 else '할증'} {abs(x):.1f}%"))
        elif pre == "pbr.band_pct@":  # 상단·하단 기준은 style_lint.verdict_words와 같다(67% 이상·33% 이하)
            rows.append((lab, f"{'상단' if x >= 67 else '하단' if x <= 33 else '중간'}({x:.0f}%)"))
        else:
            rows.append((lab, _num(x, 0 if v["unit"] in ("원", "억원") else 1)))  # 본문 자리표시와 같은 사사오입(11.35배가 표지만 11.3이었다)
    for k, lab in (("52주 고점", "52주 최고(원)"), ("52주 저점", "52주 최저(원)"), ("상장주식수", "발행주식수(주)"),
                   ("20일 평균 거래대금_억", "20일 평균 거래대금(억원)")):
        if isinstance(T.get(k), (int, float)):
            rows.append((lab, f"{T[k]:,.0f}"))
    top = next((h for h in F.get("holders", []) if h.get("relation") == "본인"), None)
    if top:
        rows.append((f"최대주주 {top['name']}(%)", top.get("pct", "")))
    asof = next((k.split("@")[1] for k in N if k.startswith("price@")), T.get("기준일", ""))
    return asof, rows


def split_front(lines):
    """첫 ## 앞(앞부분)과 나머지. 앞부분은 (제목, 체크포인트, 표·자료 줄, 요약 줄)로 나눈다."""
    end = next((k for k, ln in enumerate(lines) if ln.startswith("## ")), len(lines))
    front, rest = lines[:end], lines[end:]
    title, checks, tables, summary = "", [], [], []
    k = 0
    while k < len(front):
        ln = front[k].rstrip()
        if ln.startswith("# "):
            title = ln[2:]
        elif ln.startswith("■ "):
            checks.append(ln[2:].strip())
        elif ln.startswith("|"):
            while k < len(front) and front[k].startswith("|"):
                tables.append(front[k])
                k += 1
            continue
        elif re.match(r"^(자료|주)\s*[:：]", ln.strip()) and tables:
            tables.append(ln.strip())
        else:
            summary.append(ln)
        k += 1
    return title, checks, tables, summary, rest


def cover_title(title, name):
    """표지 큰 제목: '회사 : 핵심 사실'의 뒤쪽. 콜론이 없으면(style_lint는 2026-12-08부터 경고만) 앞의 회사명만 뗀다."""
    kick, t = split_heading(title)
    return t if kick else re.sub(rf"^{re.escape(name)}[\s,:·—–-]*", "", t) or t


AUTHOR = ""   # 표지 작성자(사용자 지시 2026-12-08) — build_docx.AUTHOR와 같게


def target_html(code):
    """첫 쪽 목표주가 띠: 목표주가 · 현재주가 · 차이 · 약세~강세 · 쓴 방법과 비중 한 줄(kpi_plan.json target이 없으면 빈칸)."""
    nj = DATA / code / "numbers.json"
    N = json.loads(nj.read_text(encoding="utf-8")) if nj.exists() else {}
    d = next((k.split("@")[1] for k in N if k.startswith("target.")), None)
    if not d:
        return ""
    v = lambda k: N[f"{k}@{d}"]["v"]  # noqa: E731
    cells = [("목표주가", f"{v('target.기본'):,.0f}원"), ("현재주가", f"{v('price'):,.0f}원"), ("현재가 대비", f"{v('target_gap.기본'):+.1f}%"),
             ("약세 ~ 강세", f"{v('target.약세'):,.0f} ~ {v('target.강세'):,.0f}원")]
    return ('<div class="tp">' + "".join(f"<div><span>{a}</span><b>{b}</b></div>" for a, b in cells)
            + f'</div><p class="src">목표주가는 {html.escape(N[f"target.기본@{d}"]["src"])} 비중으로 평균한 계산값({d} 기준). 계산은 Valuation 절</p>')


def cover_html(code, meta, title, checks, asof):
    t = cover_title(title, meta["name"])
    kd_asof, kd = key_data(code)
    logo = DATA / code / "logo.png"
    logo_html = f'<img class="logo" src="{img_uri(logo)}">' if logo.exists() else ""
    sector = " | ".join(x for x in (meta.get("market"), meta.get("sector") or meta.get("업종")) if x)
    rel = DATA / code / "charts" / "10_price_rel.png"  # 주가 + 시장 대비 상대지수(charts.price_relative)가 있으면 그것
    price = [rel] if rel.exists() else sorted((DATA / code / "charts").glob("10_price*.png"))
    side = price[0].with_suffix(".json") if price else None
    psrc = json.loads(side.read_text(encoding="utf-8")).get("src", "") if side and side.exists() else ""
    fc = cover_forecast(code)
    from facts_calc import forecast_note
    fc_note = f"주: {html.escape(fn)}<br>" if fc and (fn := forecast_note(DATA / code)) else ""   # 종목 계획 파일의 선택 주(2026-12-12 삼현)
    kd_tbl = "".join(f"<tr><td>{html.escape(a)}</td><td class=n>{html.escape(b)}</td></tr>" for a, b in kd)
    return f"""
<section class="cover">
  <div class="ctop">{logo_html}<span class="ctag">기업분석 | {html.escape(asof)}{f" | 작성 {html.escape(AUTHOR)}" if AUTHOR else ""}</span></div>
  {f'<div class="sector">{html.escape(sector)}</div>' if sector else ''}
  <div class="cname">{html.escape(meta['name'])}<span class="ccode">({meta['code']})</span></div>
  <h1 class="ctitle">{inline(t)}</h1>
  <div class="checks"><div class="chead">체크포인트</div><ul>{''.join(f'<li>{inline(c)}</li>' for c in checks)}</ul></div>
  {target_html(code)}
  <div class="cgrid">
    <div class="kd"><div class="boxh">Key Data{f' ({html.escape(kd_asof)} 기준)' if kd_asof else ''}</div>
      <table class="kdt"><tbody>{kd_tbl}</tbody></table>
      <p class="src">자료: DART, KRX, 자체 계산</p></div>
    <div class="pc"><div class="boxh">Price &amp; Relative Performance</div>
      {f'<img src="{img_uri(price[0])}">' if price else ''}{f'<p class="src">{html.escape(psrc)}</p>' if psrc else ''}</div>
  </div>
  {f'<div class="cfc"><div class="boxh">Forecast earnings &amp; Valuation</div>{fc}<p class="src">{fc_note}자료: DART(확정), 자체 추정(F)</p></div>' if fc else ''}
</section>"""


COVER_ROWS = ("매출액(억원)", "영업이익(억원)", "영업이익률(%)", "지배순이익(억원)", "EPS(원)", "PER(배)", "PBR(배)", "EV/EBITDA(배)")


def cover_forecast(code):
    """표지 아래 요약 재무·밸류 표(IR협의회 표지 패널) — 요약 쪽 Forecast 표(facts_calc.forecast_table, numbers.json)에서 주요 행·최근 4개 연도만."""
    nj = DATA / code / "numbers.json"
    if not nj.exists():
        return ""
    from facts_calc import forecast_table
    ft = forecast_table(json.loads(nj.read_text(encoding="utf-8")))
    if not ft:
        return ""
    rows = cells_of([r for r in ft.splitlines() if r.startswith("|")])
    keep = [rows[0]] + [r for r in rows[1:] if r[0] in COVER_ROWS]
    return table_html(["| " + " | ".join([r[0]] + r[-4:]) + " |" for r in keep])


def summary_html(summary, tables):
    """요약 쪽: 빨간 소제목 + 문단, 아래에 Forecast 표(첫 ## 앞의 표)와 '자료:'·'주:' 줄 — IR협의회 2쪽 배치."""
    lines = [strip_tags(x) for x in summary]
    out, para = [], []
    for ln in lines + [""]:
        s = ln.strip()
        if re.fullmatch(r"\*\*(.+)\*\*", s):
            if para:
                out.append(f"<p>{inline(' '.join(para))}</p>")
                para = []
            out.append(f'<h2 class="sh">{inline(s[2:-2])}</h2>')
        elif s:
            para.append(s)
        elif para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para = []
    fc_rows = [r for r in tables if r.startswith("|")]
    if fc_rows:
        out.append(f'<div class="boxh fc">Forecast earnings &amp; Valuation</div>{table_html(fc_rows)}')
        out += [f'<p class="src">{inline(r)}</p>' for r in tables if not r.startswith("|")]
    return f'<section class="summary">{"".join(out)}</section>' if out else ""


def css():
    return f"""
@page {{ size: A4; margin: 20mm 15mm 16mm 15mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: {FONT}; font-size: 9.5pt; line-height: 1.65; color: #111; margin: 0; word-break: keep-all; overflow-wrap: anywhere; }}
p {{ margin: 0 0 7pt; text-align: justify; }}
b {{ font-weight: 700; }}
.src {{ font-size: 7pt; color: #555; margin: 2pt 0 9pt; line-height: 1.4; text-align: left; }}
/* 표지 */
.tp {{ display: flex; border-top: 1.5pt solid #111; border-bottom: .5pt solid #999; padding: 5pt 0; margin: 6pt 0 2pt; }}
.tp div {{ flex: 1; text-align: center; }} .tp span {{ display: block; font-size: 8pt; color: #555; }} .tp b {{ font-size: 13pt; }}
.tp div:first-child b {{ color: {RED}; }}
.cover {{ page-break-after: always; }}
.ctop {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid {RED}; padding-bottom: 5pt; min-height: 30pt; }}
.logo {{ height: 26pt; }}
.ctag {{ margin-left: auto; color: {RED}; font-weight: 800; font-size: 10pt; }}
.sector {{ margin-top: 16pt; font-size: 10pt; font-weight: 700; color: #333; }}
.cname {{ font-size: 30pt; font-weight: 900; color: {RED}; line-height: 1.2; margin-top: 10pt; }}
.ccode {{ font-size: 15pt; color: #222; margin-left: 6pt; font-weight: 700; }}
.ctitle {{ font-size: 17pt; font-weight: 800; margin: 4pt 0 14pt; line-height: 1.35; }}
.checks {{ background: #F4F4F4; border-radius: 6pt; padding: 18pt 14pt 8pt; position: relative; margin: 10pt 0 14pt; }}
.chead {{ position: absolute; top: -9pt; left: 14pt; background: {RED}; color: #fff; font-weight: 800; font-size: 9pt; padding: 2pt 14pt; border-radius: 10pt; }}
.checks ul {{ margin: 0; padding-left: 0; list-style: none; }}
.checks li {{ position: relative; padding-left: 13pt; margin-bottom: 6pt; font-size: 9.5pt; line-height: 1.55; }}
.checks li::before {{ content: ""; position: absolute; left: 0; top: 4.5pt; width: 6pt; height: 6pt; background: {RED}; }}
.cgrid {{ display: grid; grid-template-columns: 46% 1fr; gap: 6mm; margin-bottom: 8pt; }}
.boxh {{ font-weight: 800; font-size: 9pt; border-bottom: 1.5px solid #111; padding-bottom: 2pt; margin: 4pt 0 3pt; }}
.kdt {{ font-size: 8pt; }}
.kdt td {{ border-bottom: 0.5px solid #ccc; padding: 2pt 3pt; }}
.pc img {{ width: 100%; }}
.cfc table {{ font-size: 7.8pt; }}
/* 요약 쪽 */
.summary {{ page-break-after: always; }}
.summary .sh {{ color: {RED}; font-size: 11.5pt; font-weight: 800; margin: 14pt 0 5pt; }}
.summary .sh:first-child {{ margin-top: 0; }}
.summary .fc {{ margin-top: 18pt; }}
/* 장 띠 */
.band {{ margin: 6pt 0 12pt 44mm; break-after: avoid; }}
.band .kick {{ display: block; font-size: 8pt; color: {RED}; font-weight: 700; margin-bottom: 2pt; }}
.band .bt {{ display: block; background: {RED}; color: #fff; font-size: 12.5pt; font-weight: 800; padding: 5pt 12pt; border-radius: 3pt; }}
/* 측주 2단 */
.blk {{ display: flow-root; padding-left: 44mm; margin-bottom: 4pt; }}
.side {{ float: left; width: 38mm; margin-left: -44mm; font-weight: 700; font-size: 8.5pt; line-height: 1.6; color: #111; }}
.side p {{ margin: 0 0 6pt; text-align: left; }}
h3 {{ font-size: 10.5pt; font-weight: 800; color: #111; margin: 4pt 0 7pt; break-after: avoid; }}
h3 .no {{ display: inline-block; background: {RED}; color: #fff; font-size: 8.5pt; width: 13pt; text-align: center; margin-right: 5pt; line-height: 13pt; }}
h3 .kick {{ color: #777; font-size: 8pt; font-weight: 700; margin-right: 5pt; }}
.bh {{ font-weight: 800; font-size: 8.5pt; margin: 10pt 0 3pt; break-after: avoid; }}
/* 그림 */
.fig {{ margin: 8pt 0 0; break-inside: avoid; }}
.ftitle {{ font-weight: 800; font-size: 8.5pt; border-bottom: 1px solid #888; padding-bottom: 2pt; margin-bottom: 4pt; break-after: avoid; }}
.fig img {{ max-width: 100%; display: block; }}
.pair {{ display: grid; grid-template-columns: 1fr 1fr; gap: 5mm; }}
.pair img {{ width: 100%; }}
.missing {{ color: {RED}; }}
/* 표 */
table {{ width: 100%; border-collapse: collapse; font-size: 7.8pt; line-height: 1.4; margin: 6pt 0 0; border-top: 1.5px solid #111; border-bottom: 1.5px solid #111; }}
table.wide {{ font-size: 7pt; }}
th {{ background: #F2F2F2; font-weight: 700; border-bottom: 1px solid #111; padding: 3pt 3pt; text-align: left; }}
td {{ border-bottom: 0.4px solid #C8C8C8; padding: 2.2pt 3pt; vertical-align: top; text-align: left; }}
th.n, td.n {{ text-align: right; }}
td.nw {{ white-space: nowrap; }}
table + p, table + ul {{ margin-top: 6pt; }}
.tb {{ break-inside: avoid; }}  /* 한 쪽보다 긴 표는 브라우저가 어쩔 수 없이 나눈다(머리글은 thead로 반복) */
.tb .ftitle {{ border-bottom: 0; margin: 8pt 0 -3pt; }}
tr {{ break-inside: avoid; }}
thead {{ display: table-header-group; }}
blockquote {{ margin: 6pt 0; padding: 5pt 9pt; background: #F6F6F6; border-left: 3px solid {RED}; font-size: 9pt; }}
ul {{ margin: 0 0 7pt; padding-left: 14pt; }}
li {{ margin-bottom: 2pt; }}
/* 부록 */
.appx {{ break-before: page; }}
.appx .atitle {{ background: {RED}; color: #fff; font-size: 12.5pt; font-weight: 800; padding: 5pt 12pt; border-radius: 3pt; margin-bottom: 8pt; break-after: avoid; }}  /* 본문 절 띠와 같은 빨간 띠 */
ol {{ margin: 0 0 7pt; padding-left: 16pt; break-inside: avoid; }}  /* 번호 목록(탐방 질문)은 한 쪽에 */
.ah {{ font-size: 11pt; font-weight: 800; border-bottom: 2px solid {RED}; padding-bottom: 3pt; margin: 16pt 0 6pt; break-after: avoid; }}
/* 고지 */
.notice {{ break-inside: avoid; margin-top: 10pt; }}  /* 고지가 혼자 한 쪽을 차지하지 않게(최종 심사 29쪽) */
.notice .nb {{ border-top: 2px solid #111; border-bottom: 1px solid #111; padding: 8pt 2pt; font-size: 8.5pt; color: #444; }}
.notice p:last-child {{ margin-bottom: 0; }}  /* 바깥 여백만 줄여 출처 목록 밑에 붙인다(두산테스나 29쪽: 6pt 모자라 고지만 넘어갔다) */
.notice .nh {{ font-weight: 800; font-size: 10pt; color: #111; margin-bottom: 6pt; }}
"""


def asof_of(code, md):
    """build_docx와 같은 기준일 규칙: 본문의 '기준일: YYYY-MM-DD' → 없으면 tech.json 기준일."""
    m = re.search(r"기준일[:：]?\s*(\d{4}-\d{2}-\d{2})", md)
    tj = DATA / code / "tech.json"
    if not m and tj.exists():
        m = re.search(r"(\d{4}-\d{2}-\d{2})", json.loads(tj.read_text(encoding="utf-8")).get("기준일", ""))
    return m.group(1) if m else None


def build_html(code):
    meta = json.loads((DATA / code / "meta.json").read_text(encoding="utf-8"))
    md = (DATA / code / "report.md").read_text(encoding="utf-8")
    from citations import reader_list
    refs = reader_list(code, md, meta["name"])  # 꼬리표를 지우기 전에 본문에 쓴 출처를 모은다(독자에게 내부 ID는 보이지 않는다)
    asof = asof_of(code, md)
    lines = [strip_tags(ln) for ln in md.splitlines()]
    if refs:
        lines += ["", "## 출처 목록", ""] + [f"- {r}" for r in refs]
    title, checks, tables, summary, rest = split_front(lines)
    ap = next((k for k, ln in enumerate(rest) if re.match(r"^#\s*부록\s*$", ln.strip())), None)
    main, appx = (rest, []) if ap is None else (rest[:ap], rest[ap + 1:])
    if ap is None and refs:  # 부록이 없으면 출처 목록만 부록으로
        k = main.index("## 출처 목록")
        main, appx = main[:k], main[k:]
    ctx = Ctx(code, meta)
    parts = [cover_html(code, meta, title, checks, asof or "미표기"), summary_html(summary, tables),
             body_html(main, ctx)]
    if appx:
        parts.append(f'<section class="appx"><div class="atitle">부록</div>{body_html(appx, ctx, sidenotes=False)}</section>')
    nb = "".join(f'<p class="{"nh" if k == 0 else ""}">{html.escape(s.format(asof=asof or "미표기"))}</p>' for k, s in enumerate(notice(code)))
    parts.append(f'<section class="notice"><div class="nb">{nb}</div></section>')
    doc = (f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>{html.escape(meta["name"])}</title>'
           f"<style>{css()}</style></head><body>{''.join(parts)}</body></html>")
    return doc, meta, asof


def header_footer(meta, asof):
    st = f"font-family:{FONT};font-size:7.5pt;width:100%;padding:0 15mm;box-sizing:border-box;display:flex;justify-content:space-between;"
    head = (f'<div style="{st}"><span style="color:{RED};font-weight:800">{html.escape(meta["name"])}({meta["code"]}) | 기업분석</span>'
            f'<span style="font-weight:700">{html.escape(asof or "")}</span></div>')
    foot = f'<div style="{st}justify-content:flex-end;color:#555"><span class="pageNumber"></span></div>'
    return head, foot


def out_path(meta, code, asof):
    """build_docx와 같은 이름 규칙: {회사}_{기준일}[_초안].pdf — 검수 지적(심각·중간)이 fixes.md에 다 처리되지 않으면 _초안."""
    from thesis_check import lite, review_missing
    return OUT / meta['name'] / f"{meta['name']}_{asof or 'draft'}{'_lite' if lite() else ''}{'_초안' if review_missing(code) else ''}.pdf"


def thin_pages(d):
    """글이 거의 없고 그림도 없는 쪽 번호 — 요약이 길어져 표의 '자료:' 한 줄만 다음 쪽으로 넘어갔다(동성화인텍 3쪽)."""
    return [i + 1 for i, p in enumerate(d) if i and not p.get_images() and len(p.get_text().strip()) < 250]


def build(code):
    from playwright.sync_api import sync_playwright
    import fitz
    doc, meta, asof = build_html(code)
    head, foot = header_footer(meta, asof)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content(doc, wait_until="load")  # 로컬 문자열만(그림은 data URI)
        # 표지가 한 쪽(A4 − 여백 = 180×261mm)을 넘으면 그만큼 줄인다 — 넘친 '자료:' 한 줄만 남은 빈 2쪽을 막는다
        pg.set_viewport_size({"width": 680, "height": 986})
        pg.evaluate("() => { const c = document.querySelector('.cover'), h = c ? c.getBoundingClientRect().height : 0;"
                    " if (h > 970) c.style.zoom = 970 / h; }")
        pdf = pg.pdf(format="A4", print_background=True, display_header_footer=True, header_template=head,
                     footer_template=foot, margin={"top": "20mm", "bottom": "16mm", "left": "15mm", "right": "15mm"})
        b.close()
    d = fitz.open(stream=pdf, filetype="pdf")
    pg0 = d[0]  # 표지에는 머리글·바닥글을 두지 않는다
    for r in (fitz.Rect(0, 0, pg0.rect.width, 20 * 72 / 25.4 - 6), fitz.Rect(0, pg0.rect.height - 16 * 72 / 25.4 + 6, pg0.rect.width, pg0.rect.height)):
        pg0.add_redact_annot(r)
    pg0.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)
    if thin := thin_pages(d):
        print(f"[경고] 거의 빈 쪽 {thin} — 앞쪽 글이나 표가 조금 넘쳤다. 앞 절(2~3쪽이면 요약)을 줄인다")
    OUT.mkdir(exist_ok=True)
    f = out_path(meta, code, asof)
    f.parent.mkdir(parents=True, exist_ok=True)  # output/{회사}/ — 종목별 폴더
    keep_previous(f)  # 2026-12-07: 피엠티 2회차가 1회차 Word를 같은 이름으로 덮어써 비교본이 사라졌다
    try:
        d.save(f)
    except Exception:  # 뷰어에서 열려 있으면 새 이름으로
        n = 2
        while (g := f.with_name(f"{f.stem}_v{n}{f.suffix}")).exists():
            n += 1
        d.save(g)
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
    print(build(sys.argv[1]))

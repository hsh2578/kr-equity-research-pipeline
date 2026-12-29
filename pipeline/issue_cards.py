"""정독 RA가 쓴 쟁점 카드(deep/cards_*.md)를 쟁점별로 한데 모은다(종목 공통).

    python issue_cards.py 035760           → data/{코드}/deep/issue_map_raw.md (정독 A 목록 중 카드가 없는 자료가 있으면 멈춘다; 끝에 뉴스 A·B 카드)
    python issue_cards.py 035760 --final   → deep/issue_map.md + 맨 위 '출처별 발간일' 표(작성자까지 가게). 편집본 deep/edit_K*.md가
                                             있으면 K순으로 합치고, 없으면(기본) issue_map_raw.md를 그대로 쓴다. issue_map.md가 원천보다
                                             오래됐으면 다시 만들고 '## 보충'·'## 확정한 숫자' 절은 옮긴다(카드가 늘면 두 명령을 다시).
                                             같은 내용이면 파일을 다시 쓰지 않는다. RA 카드만 담은 deep/issue_map_ra.md도 함께 쓴다

카드는 '### [K1] 카드 제목'으로 시작한다(형식은 card_format.md). 쟁점과 별도 묶음 '### [산업]'(산업 재료)·'### [동력]'(성장 동력 후보)은
K 뒤 따로 된 절로 모은다(--final은 edit_산업동력.md를 K 편집본 뒤에). 쟁점은 카드 제목의 태그로 정한다 —
'## K1 ...' 절 제목과 태그가 다르면 경고만 낸다. '버린 쪽' 줄과 카드 밖 줄은 모으지 않는다.
카드는 다음 '#'·'##'·'###' 제목에서 끝난다 — 카드 안 하위 제목은 '####'로 쓰면 카드에 남는다.
카드 수와 출처 인용 없는 '- ' 줄 수를 센다(의미·갈림·원 출처 줄은 해석·출처 설명이라 세지 않는다).
뉴스 A·B 카드는 코드가 K9로 만든다(news_cards — 쟁점 배정은 애널리스트가 읽으며).
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

from citations import ID
from sources import source_ids

DATA = Path(__file__).resolve().parent / "data"
SECTION = re.compile(r"^## (K\d+)\b")
CARD = re.compile(r"^### \[(K\d+|산업|동력)\]")   # 쟁점(K)과 별도 묶음: [산업] 산업 재료, [동력] 성장 동력 후보(card_format.md)
CITE = re.compile(rf"\[(?:{ID}|consensus|news)[^\]]*\]")
NO_CITE = ("의미", "갈림", "원 출처")   # 출처 ID를 세지 않는 줄(card_format.md)
BUNDLE = {"산업": "산업 재료", "동력": "성장 동력 후보"}


def order(k):
    """K번호 순, 그 뒤 산업 재료 → 성장 동력 후보."""
    return (0, int(k[1:])) if k[0] == "K" else (1, list(BUNDLE).index(k))


def split(text, name=""):
    """{'K1': [카드 줄...]}, 경고 목록. 카드는 다음 '#'~'###' 제목이나 '버린 쪽' 줄 전까지('####' 이하는 카드 안)."""
    out, warn, cur, sec = {}, [], None, None
    for ln in text.splitlines():
        s = ln.lstrip("-# ").strip()
        if s.startswith("버린 쪽"):
            cur = None
            continue
        m = CARD.match(ln)
        if m:
            cur = m.group(1)
            if sec and sec != cur:
                warn.append(f"{name}: '{ln[:40]}'가 ## {sec} 절 아래 있음 → {cur}로 모음")
            out.setdefault(cur, []).append(ln)
            continue
        if re.match(r"#{1,3}(?!#)", ln):
            sm = SECTION.match(ln)
            sec, cur = (sm.group(1) if sm else None), None
            continue
        if cur:
            out[cur].append(ln)
    return out, warn


DATES_H = "## 출처별 발간일"


def date_table(code, text):
    """카드는 출처 ID만 적는다 — 시점을 섞지 않게 쓰인 출처의 증권사·발간일을 맨 위에 붙인다(최신 순)."""
    ids = source_ids(code)
    seen = set(re.findall(r"\b([RISD]\d{2,4})(?=[-\]·~ ,])", text))
    lab = sorted((ids[k]["label"], k) for k in seen if k in ids)
    date_of = lambda label: "".join(m.groups()) if (m := re.search(r"(20\d\d)-?(\d\d)-?(\d\d)", label)) else ""   # DART·증권신고서는 20261114꼴
    return [f"{DATES_H} (같은 쟁점의 숫자·논리는 날짜를 보고 쓴다 — 최신이 기준, 옛 것은 '그때는'으로)", "",
            *[f"- {k} {label}" for label, k in sorted(lab, key=lambda x: date_of(x[0]), reverse=True)], ""] if lab else []


KEEP = ("보충", "확정한 숫자")   # issue_map.md를 다시 만들 때 옮기는 절(조사 RA 보충 카드·애널리스트가 원문으로 확정한 숫자)


def kept(md):
    """'## 보충'·'## 확정한 숫자' 절(다음 '## ' 제목 전까지)을 그대로 이어 붙인 글."""
    return "".join(m.group(0).rstrip("\n") + "\n\n" for m in re.finditer(rf"^## (?:{'|'.join(KEEP)})[^\n]*\n(?:(?!## )[^\n]*\n?)*", md, re.M))


def final(code):
    """issue_map.md를 만든다: 편집본 deep/edit_K*.md가 있으면 K번호 순으로 합치고, 없으면(기본) issue_map_raw.md를 그대로.
    이미 있는 issue_map.md가 원천(편집본 또는 raw)보다 오래됐으면 다시 만들고 '## 보충'·'## 확정한 숫자' 절은 옮긴다
    (2026-12-08 실행 전 감사: 애널리스트·산업 자료 담당 카드가 나온 뒤에도 옛 issue_map이 남아 직접 정독 [핵심]이 검사에 안 갔다).
    맨 위에 발간일 표를 붙인다(있으면 갈아 끼운다)."""
    deep = DATA / code / "deep"
    f, raw = deep / "issue_map.md", deep / "issue_map_raw.md"
    # edit_K*.md를 K순으로, 그 뒤 산업 재료·성장 동력 편집본(edit_산업동력.md)
    edits = sorted(deep.glob("edit_*.md"), key=lambda p: (0, int(m.group(1)), "") if (m := re.match(r"edit_K(\d+)", p.name)) else (1, 0, p.name))
    src = edits or ([raw] if raw.exists() else [])
    if not src and not f.exists():
        raise SystemExit(f"[중단] {raw}가 없다 — 먼저 python issue_cards.py {code}(카드 모으기)를 끝까지 돌린 뒤 --final")
    if src and (not f.exists() or f.stat().st_mtime < max(p.stat().st_mtime for p in src)):
        keep = kept(f.read_text(encoding="utf-8")) if f.exists() else ""
        if edits:
            meta = DATA / code / "meta.json"
            name = json.loads(meta.read_text(encoding="utf-8")).get("name", "") if meta.exists() else ""
            new = f"# {name}({code}) 쟁점별 근거 지도\n\n" + "\n\n".join(p.read_text(encoding="utf-8").strip() for p in edits) + "\n"
        else:   # 편집자 없음(2026-12-08) — 자동 병합본을 그대로 쓴다
            new = raw.read_text(encoding="utf-8")
        text = new.rstrip("\n") + "\n\n" + keep if keep else new
    else:
        text = f.read_text(encoding="utf-8")
    md = re.sub(rf"^{DATES_H}[^\n]*\n(?:[ \t]*\n|- [^\n]*\n)*", "", text, flags=re.M)
    head, body = (md.split("\n", 1) + [""])[:2] if md.startswith("# ") else ("", md)
    out = (head + "\n\n" if head else "") + "\n".join(date_table(code, md)) + "\n" + body.lstrip("\n")
    # 같은 내용이면 다시 쓰지 않는다 — 시각만 올라가면 신선도 검사가 속는다(3차 감사: --final만 다시 돌려 _stale_map을 넘었다)
    _write_if_changed(f, out)
    _write_if_changed(deep / "issue_map_ra.md", ra_only(out))
    return f


def _write_if_changed(f, text):
    if not f.exists() or f.read_text(encoding="utf-8") != text:
        f.write_text(text, encoding="utf-8")


DIRECT_SRC = re.compile(r"^<!-- cards_(?:analyst|dart|industry\S*) -->$")   # merge가 붙인 출처 꼬리표 중 직접 정독 카드 파일


def ra_only(md):
    """issue_map.md에서 직접 정독 카드(cards_analyst·cards_dart·cards_industry*) 묶음을 뺀 글 = deep/issue_map_ra.md(3차 감사: 애널리스트 실행 A·B가
    issue_map.md 전체를 열어 자기 카드를 두 번 읽었다 — 자기 카드·cards_industry는 원본 파일로, issue_map에서는 RA 카드만). 묶음은 merge의
    '<!-- 파일 stem -->' 줄부터 다음 꼬리표나 '#'·'##' 제목 전까지('### [K…]' 카드 제목은 묶음 안). 편집본(edit_*)처럼 꼬리표가 없으면 그대로."""
    out, skip = [], False
    for ln in md.splitlines():
        if ln.startswith("<!-- "):
            skip = bool(DIRECT_SRC.match(ln.strip()))
        elif re.match(r"#{1,2} ", ln):
            skip = False
        if not skip:
            out.append(ln)
    head = "> RA 카드만 — 직접 정독 카드(cards_analyst·cards_dart·cards_industry_*)는 그 원본 파일로 본다(issue_cards.py --final이 issue_map.md에서 만든다)"
    return head + "\n\n" + "\n".join(out) + "\n"


def unread(code):
    """정독 목록(reading_tasks.md의 A)에 있는데 카드 어디에도 ID가 안 나오는 자료 — 2026-12-03 점검: 삼성SDI는 A의 증권사 10편 중 3편만 카드가 있었다.
    읽고 버렸으면 카드 파일 끝 '## 안 쓴 자료'에 '- R12: 이유'처럼 ID를 남긴다."""
    base = DATA / code
    rt = base / "reading_tasks.md"
    if not rt.exists():
        return []
    from research import direct_ids
    text = rt.read_text(encoding="utf-8")
    a = re.search(r"### A\.(.*?)(?=^### B\.|\Z)", text, re.S | re.M)
    a = a.group(1) if a else ""
    ids = source_ids(code)
    want = set(re.findall(r"\[([RI]\d{2,4})\]", a)) | {k for k, v in ids.items() if k[0] == "I" and v.get("file") and v["file"] in a}
    want -= set(direct_ids(text))   # 쓰는 사람이 직접 읽는 자료는 RA 관문에서 빼고 direct_unread로 본다
    cards = "".join(read_part(f) for f in (base / "deep").glob("cards_*.md"))
    return sorted(k for k in want if not re.search(rf"(?<![A-Z\d]){k}(?!\d)", cards))


def read_part(f):
    """카드 파일에서 '읽음'으로 치는 부분 — '## 버린 쪽' 절(다음 제목 전까지)과 '버린 쪽:' 줄을 뺀 나머지.
    버린 쪽에 'R110-p6'만 적어도 읽은 것으로 세던 구멍(2026-12-08 코드 지도 A2). 읽고 쓸 게 없었으면 '## 안 쓴 자료'에 ID."""
    text = re.sub(r"^#+ *버린 쪽[^\n]*\n(?:(?!#)[^\n]*\n?)*", "", f.read_text(encoding="utf-8"), flags=re.M)
    return re.sub(r"^[-* ]*버린 쪽[^\n]*", "", text, flags=re.M)


def direct_unread(code, marks=None, skip=()):
    """직접 정독 표시 자료 중 그 사람의 카드 파일(research.DIRECT_CARDS)에 ID가 안 나오는 것 — 2026-12-08 덕산네오룩스: 쓰는 사람이 원문을 안 읽었다.
    marks = 볼 표시 목록(기본 전부), skip = 뺄 ID(논지 --plan 때 부문 편 — research.segment_ids). 읽고 쓸 게 없었으면 그 카드 파일 끝 '## 안 쓴 자료'에 '- R12: 이유'."""
    from research import direct_card, direct_files, direct_ids
    rt = DATA / code / "reading_tasks.md"
    if not rt.exists():
        return []
    miss = []
    for k, m in direct_ids(rt.read_text(encoding="utf-8")).items():
        text = "".join(read_part(f) for f in direct_files(DATA / code / "deep", m))   # 산업 자료 담당은 cards_industry*.md 전부(편마다 한 파일)
        if (marks is None or m in marks) and k not in skip and not re.search(rf"(?<![A-Z\d]){k}(?!\d)", text):
            miss.append(f"{k}({direct_card(m, k)})")
    return sorted(miss)


def news_cards(code):
    """뉴스 선별(news/triage.json)에서 A·B급 기사를 K9 카드로 — 정독 RA는 뉴스를 카드로 옮기지 않아 공시 기사가 쓰는 사람에게 안 갔다
    (덕산네오룩스 2026-12-06 '대여금 812억 3년 연장'). triage에는 등급 칸이 없어 코드가 가린다:
    A = 제목·리드에 '공시'(증권사 리포트를 인용한 기사는 뺌 — 그건 K6 몫), B = 같은 사건 보도 2건 이상."""
    tj = DATA / code / "news" / "triage.json"
    items = json.loads(tj.read_text(encoding="utf-8")).get("items", []) if tj.exists() else []
    out = []
    for n in items:
        if n.get("flag"):
            continue
        g = "A 공시 언급" if "공시" in n.get("title", "") + n.get("lead", "") else f"B 보도 {n.get('보도수', 1)}건" if n.get("보도수", 1) >= 2 else ""
        if g:
            src = f"[news {urlparse(n.get('url', '')).netloc.removeprefix('www.')} {n['date'][:10]}]"
            out += [f"### [K9] {n['date'][:10]} {n['title']} ({g})", f"- 사실(언론 보도): {n.get('lead', '').split('※')[0].strip()} {src}", ""]
    return ["## 뉴스(triage A·B) — news/triage.json에서 코드가 옮김(쟁점 배정은 애널리스트가 읽으며). 숫자는 공시 원문으로 확인", "", *out] if out else []


def merge(code):
    deep = DATA / code / "deep"
    files = sorted(deep.glob("cards_*.md"))
    issues, warns = {}, []
    for f in files:
        parts, w = split(f.read_text(encoding="utf-8"), f.name)
        warns += w
        for k, lines in parts.items():
            issues.setdefault(k, []).append((f.stem, lines))
    out, stats = [f"# 쟁점별 카드 모음 (자동 병합, 원본: {', '.join(f.name for f in files)})", ""], {}
    out += date_table(code, "".join(f.read_text(encoding="utf-8") for f in files))
    for k in sorted(issues, key=order):
        lines = [ln for _, ls in issues[k] for ln in ls]
        cards = sum(bool(CARD.match(ln)) for ln in lines)
        bare = sum(ln.lstrip().startswith("- ") and not CITE.search(ln)
                   and not re.sub(r"^- (?:\[핵심\] )?", "", ln.lstrip()).startswith(NO_CITE) for ln in lines)
        stats[k] = (cards, bare)
        out += [f"## {BUNDLE.get(k, k)} (카드 {cards}장)", ""]
        for src, ls in issues[k]:
            out += [f"<!-- {src} -->", *ls, ""]
    out += news_cards(code)
    f = deep / "issue_map_raw.md"
    f.write_text("\n".join(out), encoding="utf-8")
    return f, stats, warns


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--final" in sys.argv:
        print(final(sys.argv[1]))
        sys.exit(0)
    if miss := unread(sys.argv[1]):
        print(f"[중단] 정독 목록(A)에 있는데 카드가 없는 자료 {len(miss)}개: {', '.join(miss)} — 그 RA에게 다시 맡기거나, 읽고 버렸으면 카드 파일 끝 '## 안 쓴 자료'에 '- ID: 이유'")
        sys.exit(1)
    f, stats, warns = merge(sys.argv[1])
    print(f)
    for k, (c, b) in stats.items():
        print(f"{k}: 카드 {c}장, 출처 없는 사실 {b}줄")
    for w in warns:
        print("[경고]", w)

"""정기보고서 주석·사업의 내용의 핵심 표 → 분기 시계열(억원). 종목 공통, 표 모양을 미리 몰라도 된다.

    python note_tables.py 437730   → data/{코드}/tables/{표이름}.csv(행 = 항목, 열 = 분기), tables/changes.md

표 찾기: XBRL식 보고서는 <TITLE> 글자, 일반 보고서는 "NN. 제목" 소제목(없으면 "(1)"·"가." 하위 제목)을
TITLES 패턴과 맞춰 문서에서 처음 나오는 표(= 연결)를 쓴다. 숫자가 처음 나오는 칸의 바로 앞 칸이 행 이름,
머리글이 당분기·당기·당반기(흐름, 누적 → 분기 환산) 또는 당분기말·기말·장부금액(시점)인 열이 값.
"""
import re
import sys
from functools import lru_cache
from pathlib import Path

import pandas as pd

from biz_series import norm, number
from notes_extract import UNIT, UNIT_RE, blocks, frame, is_prior, own_notes, unit_scale, with_context

DATA = Path(__file__).resolve().parent / "data"

TITLES = {
    "판관비": [r"판매비와관리비", r"판매비와일반관리비", r"판매비및관리비"],
    "비용의 성격별 분류": [r"성격별"],
    "재고자산": [r"재고자산"],
    "매출 세분": [r"고객과의계약", r"영업수익", r"^수익", r"^매출액"],
    "영업부문": [r"영업부문", r"부문별정보", r"부문정보"],
    "지역별 매출": [r"지역별", r"지역정보"],
    "주요 고객": [r"주요고객", r"주요매출처"],
    "유형자산 변동": [r"^유형자산"],
    "차입금": [r"차입금"],
    "사채": [r"사채"],
    "종속기업 요약재무": [r"종속기업.*요약재무", r"요약재무.*종속"],
    "특수관계자 거래": [r"특수관계자"],
    "정부보조금": [r"정부보조금"],
    "연구개발비": [r"연구개발"],
    "원재료 매입": [r"원재료"],
}
# XBRL 상세표(사업보고서)는 재고 항목 앞에 "유동"이 붙고 합계·미착품 이름이 다르다
SYN = {"유동재고자산": "합계", "유동제품": "제품", "유동상품": "상품", "유동재공품": "재공품", "유동원재료": "원재료",
       "유동저장품": "저장품", "유동반제품": "반제품", "유동부재료": "부재료", "총유동재고자산": "합계", "유동운송중재고자산": "미착품", "유동미착품": "미착품", "경상개발비": "경상연구개발비", "기타판매비와관리비": "기타", "판매비와관리비": "합계"}
MAIN = re.compile(r"(?<![\d,])\d{1,2}\.\s*(?=[가-힣])")          # "23. 판매비와관리비", <TITLE>"10. 재고자산 (연결)"
SUB = re.compile(r"\(\d{1,2}\)\s*|(?<![가-힣\w])[가-하]\.\s+")    # "(2) 지역별 정보", "가. 주요 매출처"
CUR = r"당(분기|반기|기)|제\d+기|\d{4}년"  # 이번 기간 열(사업의 내용 표는 "제3기 3분기"·"2026년 3분기(제15기)")
NET = re.compile(r"(?<!총)장부(금액|가액)|순실현가능가치|잔액")  # 순액 열. 취득원가·명목금액·총장부금액(충당금 차감 전)은 아니다
PERIOD = re.compile(r"[당전](?:분기|반기|기)말?")


def heads(text):
    """글 안의 제목들 [(종류, 제목)]. 제목은 2칸 이상 공백·'다.'에서 끊는다."""
    marks = sorted([(m.end(), "main") for m in MAIN.finditer(text)] + [(m.end(), "sub") for m in SUB.finditer(text)])
    return [(k, norm(re.split(r"\s{2,}|다\.|\n", text[e:e + 60])[0])) for e, k in marks]


def label(s):
    lab = re.sub(r"\(\*\d*\)|\(주\d*\)|\*\d*$", "", norm(s))
    lab = re.sub(r",(판관비|판매비와관리비)$", "", lab)
    lab = SYN.get(lab, lab)
    return "합계" if re.match(r"합계|총계", lab) or re.search(r"(합계|총계)$", lab) or lab == "계" else lab


def parse(t, ctx, unit0="원", want=None):
    """표 html → ({행: 억원}, 'flow'|'stock'). 값 칸은 머리글로 고른다. unit0: 단위 표시가 없을 때(문서에서 가장 흔한 단위).
    want: 이 이름의 열에서만 읽는다(누적 우선) — 없으면 None."""
    df = frame(t)
    if df is None:
        return None
    rows = df.values.tolist()
    first = next((i for i, r in enumerate(rows) if any(number(c) is not None for c in r[1:])), None)
    if first is None:
        return None
    head = [norm(c) + "".join(norm(r[j]) for r in rows[:first]) for j, c in enumerate(df.columns)]
    cur = [j for j, h in enumerate(head) if j and re.search(CUR, h) and not re.search(r"평가손실|환입|평가충당금", h)]  # 재고 표의 '평가충당금 당분기'(122870)는 잔액이 아니다
    gross = any(re.search(r"취득원가|총장부금액", h) for h in head) and any("평가" in h for h in head)   # 순액 열 이름이 '합계'인 재고 표(에스피지)
    pick = next((j for j in cur if NET.search(head[j]) or gross and head[j].endswith("합계")), None) or next((j for j in cur if "누적" in head[j]), None) \
        or (cur[0] if cur else None) or next((j for j, h in enumerate(head) if "공시금액" in h), None)
    if want:
        cur = [j for j, h in enumerate(head) if j and re.search(want, h) and not re.search(r"전(분기|반기|기)", h)]
        if not cur:
            return None
        pick = next((j for j in cur if "누적" in head[j]), cur[0])
        head[pick] = "3개월말" if "3개월" in head[pick] else "당기"  # 3개월 값은 차감하지 않는다(시점처럼), 나머지는 누적
    asset = next((j for j, h in enumerate(head) if j and re.search(r"자산(총액|총계)?$", h)), None)
    if asset and any(re.search(r"부채(총액|총계)?$", h) for h in head) and any(re.search(r"매출액?$|영업수익$", h) for h in head):
        pick, head[asset] = asset, "기말자산총액말"  # 종속기업 요약재무(자산·부채·매출·손익이 열): '당기순손익'을 당기 열로 읽지 않는다
    if pick is None:  # 당기 머리글이 없는 표(XBRL 상세표): 순액(장부금액) 열 = 시점
        pick = next((j for j, h in enumerate(head) if j and NET.search(h)), None)
    if pick is None:  # 변동표처럼 열이 자산 종류인 표: 합계 열. 기초 행은 버리고 기말 = 시점, 나머지 = 흐름(누적)
        tot = [j for j, h in enumerate(head) if j and re.search(r"합계|^계$", h)]
        pick = next((j for j in tot if "누적" in head[j]), None) or next(iter(tot), None)  # 3개월·누적 합계가 나란히 있으면 누적
        kind = "stock" if pick and "3개월" in head[pick] else "move"  # 3개월 값뿐이면 빼지 않는다
    else:
        h, per = head[pick], PERIOD.findall(norm(ctx))
        kind = "stock" if re.search(r"말", h) or NET.search(h) else "flow" if re.search(CUR, h) \
            else ("stock" if not per or per[-1].endswith("말") else "flow")  # XBRL: 앞 작은 표의 '당반기말'
    text = re.sub(r"<[^>]+>", " ", t)
    unit = re.findall(UNIT_RE, text) or re.findall(UNIT_RE, ctx)[-1:]  # 표 안 → 없으면 표 앞 300자(가장 가까운 것)
    scale = UNIT[unit[0] if unit else unit0]
    out = {}
    for r in rows[first:]:
        k = next((i for i, c in enumerate(r) if i and number(c) is not None), None)
        if k is None:
            continue
        lab = label(r[k - 1])
        cell = str(r[pick] if pick is not None else r[k])
        v = None if "%" in cell else number(cell)
        if not lab or lab == "nan" or len(lab) > 30 or lab in out or v is None or number(lab) is not None \
                or re.search(r"[~%]|^\d{4}[-.]\d", lab) or (kind == "move" and "기초" in lab):  # 이자율("0.24~2.00")·만기일 칸은 이름이 아니다
            continue
        out[lab] = v * scale
    return (out, kind) if len(out) >= 2 else None


def find(html):
    """{표 이름: ({행: 억원}, kind)}. 큰 제목(NN.)에서 찾고, 없을 때만 하위 제목((1)·가.)에서."""
    main_hit, sub_hit = {}, {}
    units = re.findall(UNIT_RE, html)
    unit0 = max(set(units), key=units.count) if units else "원"
    main = sub = ctx = ""
    for text, t in blocks(html.replace("&nbsp;", " ")):
        for k, h in heads(text):
            main, sub = (h, "") if k == "main" else (main, h)
        ctx = (ctx + re.sub(r"\s+", " ", text))[-300:]
        for key, pats in TITLES.items():
            by_main = key not in main_hit and any(re.search(p, main) for p in pats)
            by_sub = not by_main and key not in main_hit and key not in sub_hit and sub and any(re.search(p, sub) for p in pats)
            if by_main or by_sub:
                # 제목이 "비용의 성격별 분류 … 매출원가 및 판매비와관리비"인 표의 합계는 영업비용 전체다 — 판관비 열만 읽는다(122870)
                want = r"판관비|판매비" if key == "판관비" and "성격별" in (main if by_main else sub) else None
                got = parse(t, ctx, unit0, want)
                if got and key == "원재료 매입" and {"토지", "건설중인자산"} & set(got[0]):  # '원재료 및 생산설비' 절의 유형자산 표
                    got = None
                if got and key == "재고자산":  # 재고는 잔액 — 사업의 내용 '재고자산 보유현황'(열 '제19기반기')을 흐름으로 읽어 앞 분기를 뺐다(104830 2024Q2 -3.2억)
                    got = (got[0], "stock")
                if got:
                    (main_hit if by_main else sub_hit)[key] = got
        ctx = (ctx + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)))[-300:]
    return {**sub_hit, **main_hit}


def find_total(html, key, ok):
    """key 이름이 제목이나 표 바로 앞 글에 있는 표 중 ok(합계, kind)인 첫 표 ({행: 억원}, kind) — 없으면 None.
    find는 제목 순서로 고르므로 연결 표가 다른 제목('영업손익 (연결)')에 묻히면 별도 표를 잡는다(SNT모티브·코리아써키트). 재무제표 합계로 가려낸다."""
    units = re.findall(UNIT_RE, html)
    unit0 = max(set(units), key=units.count) if units else "원"
    main = sub = ctx = ""
    for text, t in blocks(html.replace("&nbsp;", " ")):
        for k, h in heads(text):
            main, sub = (h, "") if k == "main" else (main, h)
        ctx = (ctx + re.sub(r"\s+", " ", text))[-300:]
        if any(re.search(p, x) for p in TITLES[key] for x in (main, sub, norm(ctx[-80:]))):
            got = parse(t, ctx, unit0)
            if got and ok(got[0].get("합계"), got[1]):
                return got
        ctx = (ctx + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)))[-300:]
    return None


def near(v, r):
    return v is not None and r is not None and pd.notna(v) and pd.notna(r) and r != 0 and abs(v / r - 1) <= 0.01


def refs(base):
    """대조 기준 → (분기 판관비 = 그 분기 보고서의 당초 값, 분기 재고, {재작성한 분기: 당초 − 재작성}). 주석은 당초 보고서에서 읽는다 —
    패널이 중단영업 등으로 재작성한 분기를 그대로 견주면 기준이 다르다(삼성SDI 2024)."""
    if not (base / "quarterly.csv").exists():
        return pd.Series(dtype=float), pd.Series(dtype=float), {}
    q = pd.read_csv(base / "quarterly.csv", index_col=0)
    if not {"rev", "sga_r", "inv"} <= set(q.columns):
        return pd.Series(dtype=float), pd.Series(dtype=float), {}
    sga, gap = (q.rev * q.sga_r / 100).astype(float), {}
    if (f := base / "restated.csv").exists():
        r = pd.read_csv(f, dtype={"기간": str})
        for x in r[(r["항목"] == "판관비") & (r["분기 반영"] == "예") & r["기간"].str.contains("Q")].to_dict("records"):
            if x["기간"] in sga.index:
                sga[x["기간"]], gap[x["기간"]] = x["당초"], x["당초"] - x["재작성"]
    return sga, q.inv, gap


def ap_row(html):
    """'매입채무 …' 주석의 당기말 유동 매입채무(억원). 연결 주석에서만 찾고(별도만 내는 회사는 별도), 단위·행·열 중 하나라도 확인 못 하면 None."""
    main = ""
    for ctx, t, text in with_context(own_notes(html)):
        main = next((h for k, h in reversed(heads(text)) if k == "main"), main)
        if not main.startswith("매입채무") or is_prior(ctx) or unit_scale(t, ctx) is None:
            continue
        df = frame(t)
        if df is None:
            continue
        head = [norm(c) for c in df.columns]
        col = [j for j, h in enumerate(head) if j and "비유동" not in h and re.search(r"당(분기|반기|기)말|공시금액", h)]
        row = [r for r in df.values.tolist() if any(re.fullmatch(r"(유동|단기)?매입채무", label(c)) for c in r[:col[0]])] if col else []
        if len(col) == 1 and len(row) == 1 and (v := number(row[0][col[0]])) and v > 0:
            return v * unit_scale(t, ctx)
    return None


def fill_ap(code):
    """quarterly.csv에서 빈 ap만 주석의 매입채무로 채우고 그 분기 nwc를 다시 계산한다(재무상태표에 합산 계정만 있는 회사). 채운 분기 목록."""
    base = DATA / code
    if not (base / "quarterly.csv").exists():  # 재무 패널 수집이 실패한 종목
        return []
    q = pd.read_csv(base / "quarterly.csv", index_col=0)
    idx = pd.read_csv(base / "biz" / "index.csv", dtype=str)
    done = []
    for k, rc in zip(idx.q, idx.rcept):
        f = base / "doc_cache" / f"{rc}.html"
        if k in q.index and "ap" in q and pd.isna(q.ap[k]) and f.exists() and (v := ap_row(f.read_text(encoding="utf-8"))):
            q.loc[k, "ap"] = round(v, 2)
            q.loc[k, "nwc"] = round(q.ar[k] + q.inv[k] - v, 2)
            done.append(k)
    if done:
        q.to_csv(base / "quarterly.csv", encoding="utf-8-sig")
    return done


def shift(q, n):
    i = int(q[:4]) * 4 + int(q[-1]) - 1 - n
    return f"{i // 4}Q{i % 4 + 1}"


@lru_cache
def collect(code):
    base = DATA / code
    idx = pd.read_csv(base / "biz" / "index.csv", dtype=str)
    raw, kinds = {k: {} for k in TITLES}, {}
    sga, inv, gap = refs(base)
    for q, rc in zip(idx.q, idx.rcept):
        f = base / "doc_cache" / f"{rc}.html"
        if f.exists():
            html = f.read_text(encoding="utf-8")
            hit = find(html)
            ytd = sga.reindex([f"{q[:4]}Q{n}" for n in range(1, int(q[-1]) + 1)])
            moved = sum(gap.get(i, 0) for i in ytd.index)   # 그 보고서의 누적이 이미 새 기준일 수 있다
            cum = ytd.sum(skipna=False)
            oks = {"판관비": lambda v, kind: near(v, sga.get(q)) if kind == "stock" else near(v, cum) or near(v, cum - moved),
                   "재고자산": lambda v, kind: near(v, inv.get(q))}
            for k, ok in oks.items():
                if pd.notna((sga if k == "판관비" else inv).get(q)) and not (k in hit and ok(hit[k][0].get("합계"), hit[k][1])):
                    if got := find_total(html, k, ok):
                        hit[k] = (got[0], "stock") if k == "재고자산" else got
            for k, (vals, kind) in hit.items():
                raw[k][q], kinds[k, q] = vals, kind
    out = {}
    (base / "tables").mkdir(exist_ok=True)
    for k, d in raw.items():
        if not d:
            continue
        df = pd.DataFrame(d)[sorted(d)]
        res = df.copy()
        for q in df.columns:  # 흐름(누적)은 분기로: Q1 그대로, 나머지는 직전 분기 누적을 뺀다(같은 해)
            kq, p = kinds[k, q], shift(q, 1)
            if k == "판관비":  # 늘 흐름이다 — 머리글이 '누적'이 아니면 그 분기 3개월 값이라 그대로, 누적이면 앞 분기들의 합을 뺀다
                prev = [c for c in df.columns if c[:4] == q[:4] and c < q]
                if kq == "flow" and not q.endswith("Q1"):
                    res[q] = df[q] - res[prev].sum(axis=1, skipna=False) if len(prev) == int(q[-1]) - 1 else float("nan")
                continue
            if kq in ("flow", "move") and not q.endswith("Q1"):
                rows = [i for i in df.index if kq == "flow" or "기말" not in i]  # 변동표의 기말 행은 시점
                res.loc[rows, q] = df.loc[rows, q] - df.loc[rows, p] if p in df and kinds[k, p] == kq else float("nan")
                if k == "지역별 매출" and p in df and (set(df[q].dropna().index) != set(df[p].dropna().index) or (res[q] < 0).any()):
                    res.loc[res.index != "합계", q] = float("nan")  # 지역 구분이 바뀐 보고서끼리는 뺄 수 없다('기타'의 범위가 다르다)
        if k in REV_ROWS:
            res = drop_bad_revenue(code, res, k)
        out[k] = res
        res.round(2).to_csv(base / "tables" / f"{k}.csv", encoding="utf-8-sig")
    print(f"찾은 표 {len(out)}/{len(TITLES)}: {', '.join(out)}")
    changes(code, out)
    return out


# 표 → (전체 매출 행 이름, 재무 매출과의 허용 차이). 부문 표는 부문 사이 내부 매출이 들어 있어 넉넉히 둔다
REV_ROWS = {"매출 세분": (("합계", "매출액"), 0.2), "영업부문": (("매출액", "수익(매출액)", "매출", "수익", "영업수익"), 0.3)}


def drop_bad_revenue(code, df, key="매출 세분"):
    """전체 매출 행이 재무 매출과 크게 다른 분기는 다른 표·열을 읽은 것 — 그 분기를 비운다."""
    f = DATA / code / "quarterly.csv"
    names, tol = REV_ROWS[key]
    names = [r for r in names if r in df.index]
    if not names or not f.exists():
        return df
    ref = pd.read_csv(f, index_col=0)["rev"].reindex(df.columns)
    v = df.loc[names].astype(float).bfill().iloc[0]   # 분기마다 행 이름이 다를 수 있다 — 앞 이름부터
    bad = [q for q in df.columns if pd.notna(v[q]) and pd.notna(ref[q]) and ref[q] and abs(v[q] / ref[q] - 1) > tol]
    if bad:
        print(f"[경고] {key} {', '.join(bad)}: 전체 매출 행이 재무 매출과 {tol:.0%} 넘게 달라 비웠다")
        df = df.astype(float)
        df[bad] = float("nan")
    return df


def changes(code, tabs, n=20, per=3):
    """행별 전분기·전년 대비 변화액 ÷ 직전 4분기 평균 매출, 큰 순 상위 n개 → tables/changes.md.
    합계·소계·국내/수출 같은 묶음 행, 기초·기말 잔액 행은 빼고, 값이 같은 행은 한 번만, 표마다 최대 per개."""
    if not tabs:
        (DATA / code / "tables").mkdir(exist_ok=True)
        (DATA / code / "tables" / "changes.md").write_text("# 주석 표 변화 상위 — 표 없음(추출된 주석 표가 없다)\n", encoding="utf-8")
        return
    rev = pd.read_csv(DATA / code / "quarterly.csv", index_col=0)["rev"].dropna()
    last = max(c for df in tabs.values() for c in df.columns)
    base = rev.loc[:last].iloc[-4:].mean()
    rows, cust = [], []
    for k, df in tabs.items():
        if last not in df:
            continue
        if k == "주요 고객":  # 회사가 보고서마다 고객 표 기준을 바꾼다(산일전기 3Q25 최대고객 15.5% ↔ 이후 보고서 전기열 32.7%) → 순위에서 뺀다
            cust = [f"{i} {v:,.1f}억원" for i, v in df[last].dropna().items() if not re.search(r"계$", i)]
            continue
        for item, v in df[last].dropna().items():
            if re.search(r"계$|^(국내|수출|내수|해외)$|기초|기말", item):
                continue
            d = [v - df.at[item, p] if p in df and pd.notna(df.at[item, p]) else None for p in (shift(last, 1), shift(last, 4))]
            if any(x is not None for x in d):
                rows.append((max(abs(x) for x in d if x is not None) / base, k, item, v, *d))
    top, seen, per_table = [], set(), {}
    for r in sorted(rows, key=lambda r: -r[0]):
        sig = tuple(None if x is None else round(x, 1) for x in r[3:])  # 다른 표에 같은 숫자(매출액 = 주요 고객 합계 등)
        if sig in seen or per_table.get(r[1], 0) >= per:
            continue
        seen.add(sig)
        per_table[r[1]] = per_table.get(r[1], 0) + 1
        top.append(r)
    f = lambda x: "" if x is None else f"{x:+,.1f}"
    L = [f"# 주석 표 변화 상위 {n} — {last} (억원, 크기 = 변화액 ÷ 직전 4분기 평균 매출 {base:,.1f}억원)",
         "| 표 | 항목 | 값 | 전분기 대비 | 전년 대비 | 크기 |", "|---|---|---:|---:|---:|---:|"]
    L += [f"| {k} | {item} | {v:,.1f} | {f(a)} | {f(b)} | {s:.1%} |" for s, k, item, v, a, b in top[:n]]
    if cust:
        L += ["", f"* 주요 고객 {last}(순위 제외 — 보고서마다 표 기준이 바뀔 수 있어 증감은 원문 확인): " + ", ".join(cust)]
    (DATA / code / "tables" / "changes.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def reconcile(code):
    """판관비·재고 합계 ↔ 그 분기 보고서의 당초 재무 값이 ±1% 밖인 분기 목록."""
    t = collect(code)
    sga, inv, gap = refs(DATA / code)
    bad = []
    for k, ref in (("판관비", sga), ("재고자산", inv)):
        if k not in t or "합계" not in t[k].index:
            bad.append(f"{k}: 합계 행 없음")
            continue
        for qq, v in t[k].loc["합계"].dropna().items():
            r = ref.get(qq)
            moved = sum(d for p, d in gap.items() if p[:4] == qq[:4] and p < qq) if k == "판관비" else 0
            if moved and not near(v, r) and near(v + moved, r):   # 누적은 새 기준, 앞 분기는 옛 기준 — 뺀 값은 어느 기준도 아니다
                print(f"[참고] {k} {qq} 비움 — 그해 앞 분기가 재분류 전 기준이라 누적에서 뺀 값이 섞인다(차이 {moved:,.1f}억원)")
                t[k][qq] = float("nan")
                continue
            if r is not None and pd.notna(r) and r and abs(v / r - 1) > 0.01:
                bad.append(f"{k} {qq}: 주석 {v:,.1f} vs 재무 {r:,.1f}")
                if abs(v / r - 1) > 0.2:  # 다른 표(평가손실 등)를 잡은 것 — 도표·본문에 쓰이지 않게 비운다
                    t[k][qq] = float("nan")
        t[k].round(2).to_csv(DATA / code / "tables" / f"{k}.csv", encoding="utf-8-sig")
    if gap:
        print(f"[참고] 판관비 주석 {', '.join(gap)}은 재작성 전 기준 — 다른 분기와 항목별로 견줄 때 밝힌다(restated.csv)")
    return bad


def main(argv):
    """대조 실패면 1 — '실패한 단계'에 보인다. tables/changes.md는 새로 써지므로 --finish를 막지는 않는다(research.still_failed)."""
    bad = reconcile(argv[0])
    filled = fill_ap(argv[0])
    if filled:
        print(f"매입채무 빈칸 {len(filled)}개 분기를 주석 값으로 채움(quarterly.csv ap·nwc): {', '.join(filled)}")
    print(f"재무제표 대조 실패 {len(bad)}개", *bad, sep="\n")
    if bad:
        print(f"[실패] 주석 표 합계 ↔ 재무제표 ±1% 밖 {len(bad)}개: " + "; ".join(bad[:5]), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

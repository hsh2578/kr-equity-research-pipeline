"""주석·사업의 내용 표에서 분기 시계열 2종을 뽑는다(종목 공통):
  1) 종속기업 요약재무: 지정한 법인의 매출·순이익(누적 → 분기)
  2) 유형자산: 자산별 기말 장부금액(토지·건물·기계장치·건설중인자산 …), 재무상태표와 합계가 맞는 표만
판관비·재고자산 등 주석 핵심 표는 note_tables.py가 맡는다(blocks·frame을 같이 쓴다).

    python notes_extract.py 290550 "DKT VINA"   → data/{코드}/sub_quarterly.csv, ppe_quarterly.csv
"""
import io
import re
import sys
from pathlib import Path

import pandas as pd

from biz_series import norm, number

DATA = Path(__file__).resolve().parent / "data"


def blocks(html):
    """(표 앞 글, 가장 안쪽 표 html)을 문서 순서대로. 표 안에 표가 든 보고서(2026Q3 등)는 바깥 표를 버린다."""
    html = re.sub(r"<(/?)T[EU]\b", r"<\1TD", html)  # XBRL식 보고서는 칸을 <TE>·<TU>로 쓴다(반기보고서 등)
    stack, last = [], 0
    for m in re.finditer(r"<TABLE[\s>]|</TABLE>", html, flags=re.I):
        if m.group().startswith("</"):
            if not stack:
                continue
            start, child = stack.pop()
            if not child:
                yield re.sub(r"<[^>]+>", " ", html[last:start]), html[start:m.end()]
                last = m.end()
        else:
            if stack:
                stack[-1][1] = True
            stack.append([m.start(), False])


def frame(t):
    try:
        df = pd.read_html(io.StringIO(t))[0]
    except (ValueError, IndexError):
        return None
    df.columns = [" ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in df.columns]
    return df.astype(str)


def tables(html):
    for _, t in blocks(html):
        df = frame(t)
        if df is not None:
            yield df


def key(name):
    """법인명 비교용: (주)·㈜·각주 '(주1)'·공백·구두점 제거."""
    return re.sub(r"\(주\d*\)|㈜|주식회사|[\s.,]", "", str(name))


def sub_row(html, entity):
    """요약재무 표에서 법인 행의 (매출, 순이익) 당기 누적값(억원). 단위 표기가 없으면 천원으로 본다."""
    e = key(entity)
    for ctx, t, _ in with_context(html):
        df = frame(t)
        if df is None or df.empty:
            continue
        head = [norm(c) for c in df.columns] + [norm(x) for x in df.iloc[0].tolist()]
        if not any("매출" in h for h in head) or not any(re.search(r"순이익|순손익|당기순", h) for h in head):
            continue
        cols = [norm(c) for c in df.columns]
        if not any("매출" in c for c in cols):  # 머리글이 첫 행에 있는 표
            cols = [norm(x) for x in df.iloc[0].tolist()]
        k = unit_scale(t, ctx) or UNIT["천원"]
        rows = [[norm(c) for c in r.values] for _, r in df.iterrows()]
        rows.sort(key=lambda c: key(c[0]) != e)   # 이름이 똑같은 행 먼저('잉글우드랩'이 '잉글우드랩코리아'에 걸리지 않게)
        for cells in rows:
            if cells and e and e in key(cells[0]):
                ri = next(i for i, c in enumerate(cols) if "매출" in c)
                ni = next(i for i, c in enumerate(cols) if re.search(r"순이익|순손익|당기순", c))
                return tuple(None if (v := number(cells[i])) is None else v * k for i in (ri, ni))
    return None, None


UNIT = {"원": 1e-8, "천원": 1e-5, "백만원": 1e-2, "억원": 1.0}  # → 억원
UNIT_RE = r"단위\s*[:：]\s*(백만원|천원|억원|원)"
PRIOR = r"전(?:분기|반기|기)말?"
PPE = {"토지": "토지", "건물": "건물", "구축물": "구축물", r"건물(및|/|,|과|와)구축물": "건물및구축물", r"기계(및)?장치": "기계장치",
       r"건설중인?(유형)?자산(등)?": "건설중인자산", r"(유형자산)?(합계|총계|계|소계)": "합계"}


def own_notes(html):
    """주석만: 연결재무제표 주석, 거기에 표가 없으면(별도만 내는 회사) 재무제표 주석. 절 제목이 없으면 빈 글 — 연결·별도를 가릴 수 없다."""
    cut = {re.sub(r"<[^>]+>|\s", "", m.group()): m.start() for m in re.finditer(r"<TITLE[^>]*>.*?</TITLE>", html, flags=re.S | re.I)}
    at = lambda p: next((v for k, v in cut.items() if re.match(p, k)), None)
    c, s, n = at(r"3\.연결재무제표주석"), at(r"4\.재무제표$"), at(r"5\.재무제표주석")
    if None in (c, s, n):
        return ""
    return html[c:s] if next(blocks(html[c:s]), None) else html[n:]


def unit_scale(t, ctx):
    """표 안 → 없으면 표 앞 글(가장 가까운 것)의 단위를 억원으로 바꾸는 배수. 없으면 None."""
    u = re.findall(UNIT_RE, re.sub(r"<[^>]+>", " ", t)) or re.findall(UNIT_RE, ctx)[-1:]
    return UNIT[u[0]] if u else None


def is_prior(ctx):
    """표 바로 앞 작은 표가 '전분기 (단위 : 천원)' — XBRL식 보고서의 비교 기간 표."""
    return bool(re.search(PRIOR + r"\s*(\([^()]*\)\s*)?$", ctx))


def with_context(html):
    """(표 앞 300자(앞 표 글 포함), 표 html, 앞 표와 이 표 사이 글)."""
    ctx = ""
    for text, t in blocks(html.replace("&nbsp;", " ")):
        ctx = (ctx + " " + re.sub(r"\s+", " ", text))[-300:]
        yield ctx, t, text
        ctx = (ctx + " " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)))[-300:]


def ppe_name(s):
    s = re.sub(r"\((단위|주|\*)[^)]*\)|^\d+", "", norm(s)).split("유형자산의분류")[-1]
    s = s[:len(s) // 2] if s and s[:len(s) // 2] * 2 == s else s  # 두 줄 머리글이 같은 이름이면 '토지토지'
    return next((v for p, v in PPE.items() if re.fullmatch(p, s)), "합계" if re.search(r"(합계|총계)$", s) else None)


def ppe_candidates(t):
    """유형자산 표의 기말 장부금액 후보 [{자산: 값(표 단위), 합계}]. 자산이 행이든 열이든 읽는다."""
    df = frame(t)
    if df is None:
        return []
    num = lambda c: None if (v := number(c)) is None or v != v else v
    rows = df.values.tolist()
    first = next((i for i, r in enumerate(rows) if any(num(c) is not None for c in r[1:])), None)
    if first is None:
        return []
    top = [r for r in rows[:first] if len(set(map(norm, r))) > 1 or re.match(r"[당전](분기|반기|기)", norm(r[0]))]  # 칸이 모두 같은 행은 '취득원가' 같은 묶음 이름(기간 이름은 남긴다)
    head = [norm(c) + "".join(norm(r[j]) for r in top if norm(r[j]) != "nan") for j, c in enumerate(df.columns)]
    body = [(r[:next((j for j, c in enumerate(r) if j and num(c) is not None), len(r))], [num(c) for c in r]) for r in rows[first:]]
    closing = lambda s: re.search(r"기말|당(분기|반기)말|장부(금액|가액)|합계$", s) and not re.search(r"기초|취득원가|누계|보조금|손상|총장부|" + PRIOR, s)
    cols = [ppe_name(h) for h in head]
    if len({c for c in cols if c} - {"합계"}) >= 2:  # 자산이 열: 기말 행
        lines = [list(zip(cols, v)) for lab, v in body if closing("".join(norm(c) for c in lab))]
    else:  # 자산이 행: 기말 열
        names = [next((n for c in reversed(lab) if (n := ppe_name(c))), None) for lab, _ in body]
        if len({n for n in names if n} - {"합계"}) < 2:
            return []
        lines = [[(n, v[j]) for n, (_, v) in zip(names, body)] for j, h in enumerate(head) if j and closing(h)]
    out = []
    for line in lines:
        parts, totals = {}, [v for n, v in line if n == "합계" and v]
        for n, v in line:
            if n and n != "합계" and v is not None:
                parts[n] = parts.get(n, 0) + v
        # 합계보다 큰 구성 = 취득원가·여러 묶음을 겹쳐 읽은 것
        out += [{**parts, "합계": x} for x in totals if len(parts) >= 2 and sum(parts.values()) <= x * 1.005]
    return out


def ppe_row(html, ref=None):
    """자산별 기말 장부금액(억원). ref: 재무상태표 유형자산(억원) — 합계가 0.1% 안에서 맞는 표 가운데 가장 가까운 것(같으면 앞 표).
    ref가 없으면 연결(별도만 내면 별도) 주석의 첫 유형자산 표에 후보가 하나일 때만. 단위를 못 읽거나 못 고르면 빈 값."""
    best = (0.001, {})
    for ctx, t, _ in with_context(html if ref else own_notes(html)):
        k = unit_scale(t, ctx)
        if not k or is_prior(ctx):
            continue
        got = [{n: v * k for n, v in c.items()} for c in ppe_candidates(t)]
        if not ref:
            if got and "유형자산" in ctx and "투자부동산" not in ctx:
                return got[0] if len(got) == 1 else {}
            continue
        for c in got:
            gap = abs(c["합계"] / ref - 1)
            if gap < best[0] - 1e-6:
                best = (gap, c)
    return best[1]


def biggest_sub(html):
    """요약재무 표에서 매출이 가장 큰 종속법인 이름(지배회사 제외는 표 구조상 기본)."""
    best = (None, -1)
    for df in tables(html):
        if df.empty:
            continue
        cols = [norm(c) for c in df.columns]
        if not any("매출" in c for c in cols):
            cols = [norm(x) for x in df.iloc[0].tolist()]
        if not any("매출" in c for c in cols) or not any(re.search(r"순이익|순손익|당기순", c) for c in cols):
            continue
        ri = next(i for i, c in enumerate(cols) if "매출" in c)
        for _, r in df.iterrows():
            cells = [str(c) for c in r.values]
            v = number(cells[ri]) if ri < len(cells) else None
            if v and v > best[1] and not re.search(r"합계|계$|구분|회사명|기업명", norm(cells[0])):
                best = (cells[0].strip(), v)
    return best[0]


def run(code, entity=None):
    idx = pd.read_csv(DATA / code / "biz" / "index.csv", dtype=str)
    if not entity:  # 지정 안 하면 최신 보고서에서 매출 1위 종속법인
        latest = (DATA / code / "doc_cache" / f"{idx.rcept.iloc[-1]}.html").read_text(encoding="utf-8")
        entity = biggest_sub(latest) or ""
        print("주요 종속법인:", entity or "없음")
    f = DATA / code / "quarterly.csv"  # 재무상태표 유형자산 — 주석 표의 합계를 맞춰 본다
    fin = pd.read_csv(f, index_col=0) if f.exists() else pd.DataFrame()
    bs, rev = (fin.get(c, pd.Series(dtype=float)).dropna() for c in ("ppe", "rev"))
    sub, ppe = {}, {}
    for q, rc in zip(idx.q, idx.rcept):
        html = (DATA / code / "doc_cache" / f"{rc}.html").read_text(encoding="utf-8")
        sub[q] = sub_row(html, entity)
        if sub[q][0] and rev.get(q) and sub[q][0] > rev[q] * 100:   # 공시가 원 값에 '천원'이라고 적은 경우(2026Q3 잉글우드랩)
            print(f"[확인 필요] {q} {entity} 요약재무 단위 표기가 실제와 1,000배 다르다 — 원으로 읽음")
            sub[q] = tuple(None if v is None else v / 1000 for v in sub[q])
        ppe[q] = ppe_row(html, bs.get(q))
    s = pd.DataFrame(sub, index=["매출_누적", "순이익_누적"]).T.sort_index().astype(float)
    for k in ("매출", "순이익"):  # 누적 → 분기
        cum = s[f"{k}_누적"]
        s[k] = [v if q.endswith("Q1") else v - cum.get(f"{q[:5]}{int(q[-1]) - 1}", float("nan")) for q, v in cum.items()]
    s["법인"] = entity
    s.round(1).to_csv(DATA / code / "sub_quarterly.csv", encoding="utf-8-sig")
    p = pd.DataFrame(ppe, index=list(dict.fromkeys(PPE.values()))).T.sort_index().dropna(axis=1, how="all").round(1)
    p.to_csv(DATA / code / "ppe_quarterly.csv", encoding="utf-8-sig")
    return s, p


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    s, p = run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(s[["매출", "순이익"]].tail(8).to_string())
    print(p.tail(6).to_string())

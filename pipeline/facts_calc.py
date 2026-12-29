"""숫자 단일 원천: 재무·주가·우리 추정 → data/{코드}/numbers.json. 본문·표·표지는 여기 값만 쓴다.

    python facts_calc.py 062040

키 = {지표}.{기간}. 기간: 분기 2026Q3, 확정 연도 2025A, 우리 추정(기본 시나리오) 2026F.
지표: rev 매출, op 영업이익, ni 순이익(지배+비지배), opm 영업이익률, gpm, net_debt 순차입금(dart_q 정의 하나), equity 자본총계.
시장 숫자는 기준일을 키에 붙인다: price@2026-12-05, mcap@…, per.TTM@…(최근 4분기 순이익, 상장주식수 기준), pbr@….
확정 연도 배수 이력(A): per·pbr·eps·bps·ev·ev_ebit(·ev_nopat — model_plan tax_rate가 있을 때).{y}A = 연말 유통주식(상장 − 자기주식) 시총 기준,
  EV = 유통 시총 + 그해 말 순차입금. 자기주식 수(valuation.json year_end treasury)가 없으면 상장주식 기준 + [경고].
모델 연간(F): op_ex1·opm_ex1(일회성 제외), ebitda, net_debt·cash·equity_ctrl(연말), roic, ev.{y}F@…·ev_ebitda.{y}F@…(지금 시총 + 그해 말 순차입금).
유상증자 소급(A): eps_adj·bps_adj(K-IFRS 1033 무상 요소 조정, rights_factors) — Forecast 표는 조정값을 쓴다.
값마다 {"v", "unit", "src"}. 본문은 {{n:op.2026Q3}} 꼴로 쓰고 style_lint.join_body가 치환한다(문법은 fill()).
자체 계산(calc.키): 애널리스트가 data/{코드}/calc_plan.json에 식과 항을 쓰면 코드가 계산해 calc.키로 넣는다(결과값은 쓰지 않는다).
  {"new_orders.2025": {"식": "end - begin + sales", "단위": "억원", "설명": "신규수주 역산",
    "항": {"end": {"v": 3500, "src": "D-12 수주잔고 기말"}, "begin": {"v": 470, "src": "D-08 수주잔고 기초"}, "sales": "rev.2025A"}}}
  항 = numbers.json 키 문자열 또는 원문 값 {"v", "src"(출처 ID 필수)}. 식은 사칙연산·괄호만. 틀리면 [중단].
  본문: {{n:calc.new_orders.2025}} — src에 '자체 계산(식; 항=값(출처))'이 남는다.
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data"
UNIT = {"rev": "억원", "op": "억원", "ni": "억원", "ni_ctrl": "억원", "net_debt": "억원", "equity": "억원", "equity_ctrl": "억원", "opm": "%", "gpm": "%"}


def mcap(tech):
    """기준일 시총(억원) 단일 정의 = tech.json 종가 × 상장주식수(자사주 포함, KRX 시총과 같다). estimate·valuation도 이 함수를 쓴다.
    희석주식수 시총은 estimate의 '시총_희석_억'으로 따로 둔다(사채·RCPS는 EV에서 부채로 이미 빼므로 시총에 또 넣지 않는다)."""
    sh = tech.get("상장주식수")
    return tech["종가"] * sh / 1e8 if sh else None


def market_view(base):
    """시장 예상(consensus.py가 받은 consensus_naver.json) — 자체 추정 옆에 두는 비교 자료. 없으면 None."""
    f = Path(base) / "consensus_naver.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def market_rows(mv):
    """시장 예상 행만 {'2027': {...}, '2026Q4': {...}}. 증권사 추정이 없는 종목은 (E) 행의 값이 모두 비어 있다 → 빼면 빈 dict."""
    est = lambda r: "(E)" in r["기간"] and any(r.get(k) is not None for k in ("rev", "op", "ni_ctrl"))  # noqa: E731
    out = {r["기간"][:4]: r for r in mv["연간"] if est(r)}
    out.update({f"{r['기간'][:4]}Q{int(r['기간'][5:7]) // 3}": r for r in mv["분기"] if est(r)})
    return out


def market_tables(mv):
    """{{table:consensus}} 분기·연간 시장 예상(실적 절) · {{table:consensus_detail}} 올해 예상의 변화와 과거에 빗나간 폭(부록). 뒤쪽은 자료가 없으면 None."""
    f = lambda x, d=0: "-" if x is None else _num(x, d)  # noqa: E731
    R = market_rows(mv)
    qs = sorted(k for k in R if "Q" in k)
    ys = sorted(k for k in R if "Q" not in k)
    head = [f"{k[5]}Q{k[2:4]}E" for k in qs] + [f"{y}E" for y in ys]
    L = ["| (억원) | " + " | ".join(head) + " |", "|---|" + "---:|" * len(head)]
    L += [f"| {lab} | " + " | ".join(f(R[k][m]) for k in qs + ys) + " |" for lab, m in (("매출액", "rev"), ("영업이익", "op"), ("지배순이익", "ni_ctrl"))]
    src = ["", f"자료: FnGuide({mv['기준일']}), 자체 계산"]
    main, L = "\n".join(L + src), []
    tr = {k: v for k, v in mv["추이"].items() if k.startswith(("매출액", "영업이익", "순이익"))}
    if tr:
        L += ["| 올해 예상의 변화 | " + " | ".join(mv["추이 열"]) + " |", "|---|" + "---:|" * len(mv["추이 열"])]
        L += [f"| {k} | " + " | ".join(f(x or None) for x in v) + " |" for k, v in tr.items()]   # 예상이 없던 시점은 0으로 온다
    if mv["영업이익 예상 대 실제"]:
        m = mv["영업이익 예상 대 실제"]
        L += [""] * bool(L) + ["| 영업이익(억원) | " + " | ".join(f"{x['연도']}년" for x in m) + " |", "|---|" + "---:|" * len(m),
              "| 발표 직전 예상 | " + " | ".join(f(x["발표직전"]) for x in m) + " |", "| 발표 당시 실적 | " + " | ".join(f(x["실제"]) for x in m) + " |",
              "| 예상 대비(%) | " + " | ".join(f"{(x['실제'] - x['발표직전']) / abs(x['발표직전']) * 100:+.1f}" for x in m) + " |"]
    return main, "\n".join(L + src) if L else None


def market_gap(base, tol=0.1):
    """자체 추정 영업이익이 시장 예상과 10% 넘게 다른 해를 매출 몫과 이익률 몫으로 나눈 글 목록(--numbers가 찍는다, 막지 않음).
    실리콘투: 기본 추정이 시장보다 35% 낮게 나왔는데 아무 표시가 없어 검수가 늦게 잡았다."""
    mv, f = market_view(base), Path(base) / "model.json"
    if not f.exists():
        return []
    if not mv:
        return ["시장 예상(consensus_naver.json)이 없어 자체 추정과 견주지 못했다 — consensus.py를 다시 돌린다. 커버하는 증권사가 없으면 그렇다고 적는다"]
    out, R = [], market_rows(mv)
    for y, a in json.loads(f.read_text(encoding="utf-8"))["annual"].items():
        m = R.get(y) or {}
        if m.get("op", 0) < 0 and abs(a["op"] - m["op"]) > tol * abs(m["op"]):   # 적자 예상은 몫을 나눌 수 없어 금액만
            out.append(f"{y}년 영업이익 자체 {_num(a['op'])}억원 · 시장 예상 {_num(m['op'])}억원 — 차이 {_num(a['op'] - m['op'], fmt='{:+,.0f}')}억원의 이유를 실적 절에 쓴다")
            continue
        if not all(m.get(k) and m[k] > 0 for k in ("rev", "op")) or abs(a["op"] / m["op"] - 1) <= tol:
            continue
        by_rev = (a["rev"] - m["rev"]) * m["op"] / m["rev"]
        out.append(f"{y}년 영업이익 자체 {_num(a['op'])}억원 · 시장 예상 {_num(m['op'])}억원({(a['op'] / m['op'] - 1) * 100:+.0f}%) — "
                   f"매출 차이 몫 {by_rev:+,.0f}억원(시장 예상 영업이익률로 셈), 이익률 차이 몫 {a['op'] - m['op'] - by_rev:+,.0f}억원. 큰 쪽의 이유를 실적 절에 쓰고, 설명이 안 되면 가정을 다시 본다")
    return out


CASES = ("약세", "기본", "강세")


def target_price(base, N, put):
    """목표주가(100원 단위) = 방법별 주당 가치의 비중 평균. 가정은 kpi_plan.json "target" — 방법은 회사 성격에 맞춰 2~3개 고른다(estimate.md).
    {"year": 2027, "why": "방법·비중을 이렇게 정한 이유",
     "methods": [{"method": "PER"|"PBR"|"EV/EBITDA"|"사업별 합산"|"NAV"|"PSR"|"DCF", "weight": 0.6, "why", "year"(선택: 이 방법만 다른 연도),
                  "metric": "eps"|"bps"(배수형만),
                  "basis"(선택): "선행"|"후행" — 배수를 잰 이익의 시점. 후행(TTM·그해 실적)을 기준일 다음 해 이후 값에 곱하면 [경고],
                  "history"(선택): "per"|"pbr"|"ev_ebit"|"ev_nopat" — 배수가 이 종목 자체 연말 이력에서 왔으면 그 키. 이력 최저~최고 밖이면 [경고],
                  "term"(총액형): 배수가 든 calc_plan 항 이름(예 "m"),
                  "sens"(총액형): {"profit": "항"|["항", …], "multiple": "항"|[…]} — 민감도 표에서 함께 움직일 이익 항과 배수 항. 없으면 그 방법은 고정,
                  "multiple_of"(총액형 + 현금을 더할 때): "시가총액"|"EV" — 배수의 분자. 시가총액에는 현금이 이미 들어 있어 현금을 또 더하면 [경고],
                  "cases": {"약세"|"기본"|"강세": 배수형 {"chg": 이익·자산 조정 %, "multiple", "why"} | 총액형 {"value_key": "calc.키", "why"}}}]}
    배수형 = 그해 예상 EPS·BPS(numbers.json) × (1 + 조정) × 배수, 총액형 = calc_plan.json으로 계산한 지분가치(억원) ÷ 상장주식수. 비중의 합은 1."""
    f = base / "kpi_plan.json"
    p = json.loads(f.read_text(encoding="utf-8")).get("target") if f.exists() else None
    k = next((k for k in N if k.startswith("price@")), None)
    if not isinstance(p, dict) or not k:
        return
    d, px, y = k.split("@")[1], N[k]["v"], p["year"]
    mf = base / "model.json"
    model = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {}

    def stop(msg):
        raise SystemExit(f"[중단] kpi_plan.json target: {msg}")
    if abs(sum(m["weight"] for m in p["methods"]) - 1) > 1e-6:
        stop("방법별 비중의 합이 1이 아니다")

    def price(m, a, r=0, k=0):   # r·k = 민감도 표에서 이익·배수를 움직이는 비율
        y = m.get("year", p["year"])   # 방법마다 기준 연도(104830: PER 2027년 EPS, PBR 2026년 말 BPS)
        if a.get("value_key"):
            v, mc = N.get(a["value_key"]), N.get(f"mcap@{d}")
            if (r or k) and m.get("sens"):
                v = {"v": _scaled(base, N, a["value_key"], m["sens"], r, k)}
            if not v or not mc:
                stop(f"{a['value_key']} 또는 시가총액이 numbers.json에 없다")
            listed = mc["v"] * 1e8 / px
            # EPS와 같은 주식 수 — 분기 값은 자본 사건이 있는 모델에만 있다
            own = next((q.get("shares") for q in reversed(model.get("quarters", [])) if q["q"].startswith(str(y))), None) or model.get("shares") or listed
            same = abs(own / listed - 1) < 0.005
            return v["v"] / mc["v"] * px * (1 if same else listed / own), f"지분가치 {v['v']:,.0f}억원 ÷ " + ("상장주식수" if same else f"추정 주식수 {own:,.0f}주")
        e, chg = N.get(f"{m['metric']}.{y}F"), a.get("chg", 0)
        if not e or e["v"] <= 0:
            stop(f"{y}년 예상 {m['metric'].upper()}가 없거나 적자다 — 예상이 있는 해나 다른 방법으로 바꾼다")
        adj = f" × (1 {'+' if chg > 0 else '−'} {abs(chg):g}%)" if chg else ""
        r = 0 if m["metric"] == "bps" else r   # 한 해 이익이 달라져도 순자산은 거의 그대로다
        return e["v"] * (1 + chg / 100) * (1 + r) * a["multiple"] * (1 + k), f"{y}년 {m['metric'].upper()} {e['v']:,.0f}원{adj} × {a['multiple']:g}배"
    for w in multiple_warnings(base, p, N, d):
        print(f"[경고] kpi_plan.json target: {w}")
    for c in CASES:
        if not all(c in m["cases"] for m in p["methods"]):
            stop(f"'{c}' 값이 없는 방법이 있다 — 방법마다 약세·기본·강세를 모두 적는다")
        vals = [price(m, m["cases"][c]) for m in p["methods"]]
        for i, (v, how) in enumerate(vals, 1):
            put(f"target_m{i}.{c}@{d}", _half_up(v / 100, 0) * 100, "원", how)
        tp = _half_up(sum(v * m["weight"] for (v, _), m in zip(vals, p["methods"], strict=True)) / 100, 0) * 100
        put(f"target.{c}@{d}", tp, "원", " + ".join(f"{m['method']} {m['weight'] * 100:g}%" for m in p["methods"]))
        put(f"target_gap.{c}@{d}", (tp / px - 1) * 100, "%", f"목표주가({c}) ÷ 종가 {d} − 1", raw=True)
    fixed = [m["method"] for m in p["methods"] if m["cases"]["기본"].get("value_key") and not m.get("sens")]
    if len(fixed) == len(p["methods"]):   # 적자 바이오처럼 이익 × 배수가 아닌 종목은 확률·비중 표를 따로 만든다
        return
    if fixed:
        print(f"[알림] kpi_plan.json target: {', '.join(fixed)}에 sens가 없어 민감도 표에서 고정된다 — 이익·배수로 구한 값이면 calc_plan 항 이름을 적는다")
    for r in SENS:
        for k in SENS:
            v = sum(price(m, m["cases"]["기본"], r / 100, k / 100)[0] * m["weight"] for m in p["methods"])
            put(f"target_sens.{r}.{k}@{d}", _half_up(v / 100, 0) * 100, "원", f"목표주가 민감도: 이익 {r:+d}%, 배수 {k:+d}%")


SENS = (-20, -10, 0, 10, 20)


def _scaled(base, N, key, sens, r, k):
    """calc_plan 식을 이익 항 × (1 + r), 배수 항 × (1 + k)로 다시 계산한 지분가치(억원)."""
    c = json.loads((base / "calc_plan.json").read_text(encoding="utf-8"))[key.removeprefix("calc.")]
    scale = {}
    for name, x in (("profit", r), ("multiple", k)):
        for t in [sens[name]] if isinstance(sens.get(name), str) else sens.get(name, []):
            if t not in c.get("항", {}):
                raise SystemExit(f"[중단] kpi_plan.json target sens.{name}: '{t}' — {key} 식에 없는 항")
            scale[t] = 1 + x
    return _calc_value(key.removeprefix("calc."), c, N, scale)[0]


def target_sens_table(base, N):
    """{{table:target_sens}} 이익 × 배수별 목표주가. 가운데 칸 = 목표주가(다르면 [중단])."""
    d = next((k.split("@")[1] for k in N if k.startswith("target_sens.")), None)
    if not d:
        return None
    if N[f"target_sens.0.0@{d}"]["v"] != N[f"target.기본@{d}"]["v"]:
        raise SystemExit("[중단] 민감도 표 가운데 칸이 목표주가와 다르다 — numbers.json을 다시 만든다(--numbers)")
    ms = json.loads((base / "kpi_plan.json").read_text(encoding="utf-8"))["target"]["methods"]
    lab = lambda x: "기본" if not x else f"{x:+d}%"  # noqa: E731
    L = ["| 이익 \\ 배수 | " + " | ".join(map(lab, SENS)) + " |", "|---|" + "---:|" * len(SENS)]
    for r in SENS:
        v = [_num(N[f"target_sens.{r}.{k}@{d}"]["v"]) for k in SENS]
        L.append(f"| {lab(r)} | " + " | ".join(f"**{x}**" if r == k == 0 else x for x, k in zip(v, SENS)) + " |")
    note = [f"기준 배수는 {', '.join(f'{m['method']} {m['cases']['기본']['multiple']:g}배' for m in ms if m['cases']['기본'].get('multiple'))}"]
    note += [f"{m['method']}은(는) 고정" for m in ms if m["cases"]["기본"].get("value_key") and not m.get("sens")]
    note += [f"{m['method']}은(는) 배수만 변경" for m in ms if m.get("metric") == "bps"]
    return "\n".join(L + ["", "자료: 자체 추정, 자체 계산", f"주: 단위 원. 현재가 {_num(N[f'price@{d}']['v'])}원. " + ". ".join(note)])


CASH = re.compile(r"현금(?!흐름)|순차입금")
MULT = re.compile(r"PER|PBR|EV/|\d배")


def _cash_twice(name, m, terms):
    """총액형: 배수를 곱하고 현금을 따로 더하면 배수가 EV 기준이어야 한다(하이브·에스엠 2026-12-28 모두 PER에 현금을 또 더했다)."""
    src = {k: x if isinstance(x, str) else str(x.get("src", "")) for k, x in terms.items()}
    mult = {m["term"]} if m.get("term") else {k for k, s in src.items() if MULT.search(s)}
    cash = [k for k, s in src.items() if k not in mult and (re.search(r"net_?debt|net_?cash", s) or CASH.search(s))]
    if not mult & set(terms) or not cash or m.get("multiple_of") == "EV":
        return []
    if m.get("multiple_of") == "시가총액":
        return [f"{name} 시가총액으로 잰 배수에 현금(항 {', '.join(cash)})을 또 더한다 — 두 번 센다. 현금을 빼거나, 비교회사도 (시가총액 − 순현금)으로 다시 잰 배수를 쓴다"]
    return [f"{name} 배수를 곱하고 현금(항 {', '.join(cash)})을 더하는데 multiple_of가 없다 — 배수의 분자를 \"시가총액\"|\"EV\"로 적는다"]


def _like_current(name, m, x, y, N, d):
    """기본 배수가 이 종목의 지금 배수와 3% 안이면 결과가 현재가로 되돌아온다."""
    kind = "pbr" if m.get("metric") == "bps" or "PBR" in m["method"] else "ev_ebitda" if "EBITDA" in m["method"] else "per"
    keys = {"per": (f"per.{y}F@{d}", f"per_fwd12@{d}", f"per.TTM@{d}"), "pbr": (f"pbr.{y}F@{d}", f"pbr@{d}"), "ev_ebitda": (f"ev_ebitda.{y}F@{d}",)}[kind]
    k = next((k for k in keys if k in N and N[k]["v"] and abs(x / N[k]["v"] - 1) < 0.03), None)
    return [f"{name} 기본 배수 {x:g}배가 지금 주가의 배수 {N[k]['v']:g}배({k})와 거의 같다 — 지금 주가에서 나온 배수면 결과가 현재가로 되돌아온다. "
            "이 회사를 뺀 비교회사·과거 이력·증권사 목표 배수 중 무엇에서 왔는지 why에 적는다"] if k else []


def multiple_warnings(base, p, N, d):
    """배수를 잰 기준 ↔ 곱하는 값(막지 않음, SNT모티브 2026-12-21 E01·E02·E09·검수 101 — 원익머트리얼즈·실리콘투에서도).
    basis '후행'인 방법이 기준일 다음 해 이후 값에 곱하면, history 이력(numbers.json {history}.{연도}A)의 최저~최고 밖 배수면 경고 글."""
    out, cp = [], base / "calc_plan.json"
    plan = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    for i, m in enumerate(p["methods"], 1):
        y, name = int(m.get("year", p["year"])), f"방법 {i}({m['method']})"
        if m.get("basis") == "후행" and y > int(d[:4]):
            out.append(f"{name} 후행 배수(TTM·그해 실적으로 잰 배수)를 {y}년 예상 값에 곱한다 — 선행 배수를 쓰거나, 이익 증가만큼 배수를 낮추고 그해를 기준일 해로 둔다")
        a = m["cases"].get("기본", {})
        terms = plan.get(a.get("value_key", "").removeprefix("calc."), {}).get("항", {})
        out += _cash_twice(name, m, terms)
        t = terms.get(m.get("term"))
        x = a.get("multiple") or (t.get("v") if isinstance(t, dict) else None)
        out += _like_current(name, m, x, y, N, d) if x else []
        if not m.get("history"):
            continue
        h = [x["v"] for k, x in N.items() if re.fullmatch(re.escape(m["history"]) + r"\.\d{4}A", k)]
        if not h:
            out.append(f"{name} history '{m['history']}' — numbers.json에 {m['history']}.연도A 이력이 없다(per·pbr·ev_ebit·ev_nopat)")
            continue
        lo, hi = min(h), max(h)
        for c in CASES:
            a = m["cases"].get(c, {})
            x = a.get("multiple")
            if a.get("value_key"):   # 총액형: 배수는 calc_plan 항(term)에
                t = plan.get(a["value_key"].removeprefix("calc."), {}).get("항", {}).get(m.get("term"))
                x = t.get("v") if isinstance(t, dict) else N.get(t, {}).get("v") if isinstance(t, str) else None
            if x is None:
                out.append(f"{name} {c}: 배수를 못 찾아 이력과 견주지 못했다(총액형은 term에 calc_plan 항 이름)")
            elif not lo - 1e-9 <= x <= hi + 1e-9:
                out.append(f"{name} {c}: 배수 {x:g}배가 자체 {m['history']} 연말 이력 {lo:.1f}~{hi:.1f}배({len(h)}개 연도) 밖 — 이력 밖인 이유를 why에 적거나 배수를 고친다")
    return out


def target_table(base, N):
    """{{table:target}} 방법별 주당 가치와 목표주가."""
    d = next((k.split("@")[1] for k in N if k.startswith("target.")), None)
    if not d:
        return None
    p = json.loads((base / "kpi_plan.json").read_text(encoding="utf-8"))["target"]
    g = lambda k, c: N[f"{k}.{c}@{d}"]  # noqa: E731
    L = ["| 방법 | 비중 | " + " | ".join(CASES) + " | 기본값 계산 |", "|---|---:|" + "---:|" * len(CASES) + "---|"]
    L += [f"| {m['method']} | {m['weight'] * 100:.0f}% | " + " | ".join(_num(g(f"target_m{i}", c)["v"]) for c in CASES) + f" | {g(f'target_m{i}', '기본')['src']} |"
          for i, m in enumerate(p["methods"], 1)]
    L += ["| **목표주가(원)** | | " + " | ".join(f"**{_num(g('target', c)['v'])}**" for c in CASES) + " | 비중 평균 |",
          "| 현재가 대비(%) | | " + " | ".join(f"{g('target_gap', c)['v']:+.1f}" for c in CASES) + " | |"]
    return "\n".join(L + ["", "자료: 자체 추정, 자체 계산"])


def fin_src(r):
    """재무 칸의 출처 문구. src: 'fnguide CFS'·'stockkit CFS'(우리 데이터베이스 — 원자료는 DART)·'dartlab OFS' 등."""
    s = str(r.get("src", "")).replace("fnguide", "FnGuide").replace("stockkit", "DART")
    return s.replace("CFS", "연결").replace("OFS", "별도") if s.startswith(("FnGuide", "DART")) else f"DART {s}"


def build(code):
    base = DATA / code
    N = {}

    def put(k, v, unit, src, raw=False):   # raw: 표시에서 한 번만 반올림(두 자리 저장 뒤 한 자리 표시면 26.647 → 26.65 → 26.7)
        if v is not None and not pd.isna(v) and abs(v) != float("inf"):
            N[k] = {"v": round(float(v), 9 if raw else 2), "unit": unit, "src": src}

    q = pd.read_csv(base / "quarterly.csv", index_col=0)
    for p, r in q.iterrows():
        for m, u in UNIT.items():
            if m in r:
                put(f"{m}.{p}", r[m], u, f"{fin_src(r)} {p}")
    if (base / "annual.csv").exists():
        a = pd.read_csv(base / "annual.csv", index_col=0)
        for y, r in a.iterrows():
            for m in ("rev", "op", "ni", "ni_ctrl"):
                if m in r:
                    put(f"{m}.{y}A", r[m], "억원", f"{fin_src(r) if str(r.get('src')).startswith('fnguide') else 'DART 사업보고서'} {y}")
            if r.get("rev"):
                put(f"opm.{y}A", r["op"] / r["rev"] * 100, "%", f"DART 사업보고서 {y} 계산")
    use_model = (base / "model.json").exists() and (base / "model_plan.json").exists()  # 계획을 지웠으면 옛 model.json은 쓰지 않는다
    if (base / "estimates.json").exists() and not use_model:  # 모델이 있으면 F는 모델 한 벌만(시나리오 값과 섞지 않는다)
        e = json.loads((base / "estimates.json").read_text(encoding="utf-8"))
        years = json.loads((base / "estimate_plan.json").read_text(encoding="utf-8"))["years"]
        s = e["시나리오"]["기본"]
        for i, y in enumerate(years):
            put(f"rev.{y}F", s["매출"][i], "억원", "우리 추정(기본)")
            put(f"op.{y}F", s["영업이익"][i], "억원", "우리 추정(기본)")
            put(f"opm.{y}F", s["영업이익률_%"][i], "%", "우리 추정(기본)")
    asof = json.loads((base / "tech.json").read_text(encoding="utf-8"))["기준일"] if (base / "tech.json").exists() else None
    if use_model:
        m = json.loads((base / "model.json").read_text(encoding="utf-8"))
        for r in m.get("quarters", []):  # 남은 분기 추정(실적 절 '남은 분기 가정'): rev.2026Q4F
            for k, u in (("rev", "억원"), ("op", "억원"), ("opm", "%"), ("ni_ctrl", "억원")):
                if k in r:
                    put(f"{k}.{r['q']}F", r[k], u, "우리 추정(model.py 분기)")
        for y, a in m["annual"].items():
            src = f"우리 추정(model.py, 확정 {a['확정분기']}개 분기 + 추정)"
            for k, u in (("rev", "억원"), ("op", "억원"), ("opm", "%"), ("ni_ctrl", "억원"), ("eps", "원"), ("bps_end", "원")):
                put(f"{k.replace('_end', '')}.{y}F", a[k], u, src)
            ex = "·".join(f"{o['what']} {o['q']} {o['op']:+,}억원" for o in m.get("one_offs", []) if o["q"][:4] == y)
            for k, u in (("op_ex1", "억원"), ("opm_ex1", "%")):  # 일회성 제외(기존 op·opm 키는 그대로)
                put(f"{k}.{y}F", a.get(k), u, f"{src} − 일회성({ex})")
            cash_lab = "연말 현금성 자산(현금 + 단기금융상품 + 유동 당기손익금융자산)" if m.get("cash_basis") == "liquid" else "연말 현금및현금성자산"
            for k, nk, u, s in (("ebitda", "ebitda", "억원", "영업이익 + 감가상각"),
                                ("net_debt_end", "net_debt", "억원", "연말, 기준 분기 순차입금 − 모델 현금 증감 + 추가 조달 + 계획의 자본 사건"),
                                ("cash_end", "cash", "억원", cash_lab + "(추가 조달 뒤, 최소 현금 아래로 두지 않는다)"), ("equity_end", "equity_ctrl", "억원", "연말 지배주주지분"),
                                ("roic", "roic", "%", "세후영업이익 ÷ 평균(지배주주지분 + 순차입금)"),
                                ("cogs", "cogs", "억원", "매출 − 매출총이익"), ("gp", "gp", "억원", "매출총이익 = 영업이익 + 계획의 판관비 − 기타영업손익"),
                                ("gpm", "gpm", "%", "매출총이익 ÷ 매출"), ("sga", "sga", "억원", "계획의 분기 판관비 합"),
                                ("other_op", "other_op", "억원", "영업이익 − 매출총이익 + 판관비")):
                put(f"{nk}.{y}F", a.get(k), u, f"{src} {s}")
            if a.get("borrow_end"):  # 2026-12-12 삼현: 음수 현금 대신 '언제 얼마가 모자란다'를 숫자로
                put(f"borrow.{y}F", a["borrow_end"], "억원", f"{src} 연말 추가 조달 필요 누적(현금이 최소 현금 아래로 내려가는 몫, 총차입금에 포함)")
        for r in m.get("quarters", []):
            if r.get("borrow"):
                put(f"borrow.{r['q']}F", r["borrow"], "억원", "우리 추정(model.py 분기) 분기 말 추가 조달 필요 누적")
        for y, s in (m.get("cost") or {}).get("seg_annual", {}).items():  # 기존 자산 연간 상각 = 확정 분기 + 부문 '기존 자산'(cost_tables.parts와 같은 합)
            put(f"da_old.{y}F", sum(x for k, x in s["da_parts"].items() if k == "확정 분기" or k.endswith("기존 자산")), "억원",
                "자체 추정(model.py) 기존 자산 감가상각 연간(확정 분기 + 추정 분기, 상각 종료 반영)")
    v = json.loads((base / "valuation.json").read_text(encoding="utf-8")) if (base / "valuation.json").exists() else None
    if v and v["asof"] != asof:  # 이전 기준일의 밴드·피어는 쓰지 않는다(valuation.py 실패 후 남은 파일)
        print(f"[경고] valuation.json 기준일 {v['asof']} ≠ tech.json {asof} — 밴드·피어 키를 넣지 않는다")
        v = None
    if v:
        d = v["asof"]
        for k in ("per_ttm", "pbr"):
            if v.get(k):
                for s in ("min", "median", "max"):
                    put(f"{k}.band_{s}@{d}", v[k][s], "배", f"월말 {v[k]['months']}개월(최대 5년)")
                put(f"{k}.band_pct@{d}", v[k]["pct"], "%", f"밴드 위치(월말 {v[k]['months']}개월 중 지금보다 낮았던 달의 비율)")
                put(f"{k}.band_months@{d}", v[k]["months"], "개월", "밴드 기간(공시 재무가 있는 달만)")
        pv = v.get("peer") or {}
        for k, val in pv.items():
            if k.endswith("_median") or k.startswith("discount_"):
                fw = "fwd" in k
                src = (f"피어 {', '.join(pv['per_fwd_names'])} {pv['per_fwd_year']}년 예상 PER(자사 {pv.get('own_per_fwd_src')})" if fw
                       else f"피어 {', '.join(pv['names'])} 최근 4분기")
                put(f"peer.{k.replace('_%', '')}@{d}", val, "%" if k.startswith("discount") else "배", src)
        if pv.get("own_per_fwd"):
            put(f"per.{pv['per_fwd_year']}F@{d}", pv["own_per_fwd"], "배", f"시총 {d} ÷ {pv['per_fwd_year']}년 지배순이익({pv['own_per_fwd_src']})")
        if (r := v.get("runway")):  # 적자 바이오: 버틸 분기 수(PSR은 아래 psr.TTM@)
            src = f"현금 {r['cash_q']}({'+'.join(r['cash_cols'])}) ÷ 소진 {r['burn_quarters'][0]}~{r['burn_quarters'][-1]} 평균" if r["burn_quarters"] else ""
            put(f"runway.cash@{d}", r["cash"], "억원", f"{r['cash_q']} {'+'.join(r['cash_cols'])}")
            put(f"runway.burn_q@{d}", r["burn_q"], "억원", "분기 평균 소진 −(영업활동현금흐름 − 설비투자)")
            put(f"runway.quarters@{d}", r["quarters"], "분기", src)
            if r.get("quarters_ex") is not None:  # 유입 분기를 뺀 값 — 본문은 두 값을 함께 쓴다
                put(f"runway.quarters_ex@{d}", r["quarters_ex"], "분기", f"유입 분기 {','.join(r['inflow_quarters'])} 제외 소진 평균 {r['burn_q_ex']}억원")
        if (n := v.get("nav")):  # 지주 NAV·할인율
            put(f"nav.total@{d}", n["total"], "억원", f"상장 {n['listed_total']:,.0f} + 비상장 {n['unlisted_total']:,.0f} + {n['net_cash_basis']} {n['net_cash']:,.0f}")
            for x in n["listed"]:
                put(f"nav.listed.{x['code']}@{d}", x["value"], "억원", f"{x['name']} 시총 {x['mcap']:,.0f} × 지분율 {x['stake']}%")
            for k in ("listed_total", "unlisted_total", "net_cash"):
                put(f"nav.{k.replace('_total', '')}@{d}", n[k], "억원", n["net_cash_basis"] if k == "net_cash" else "kpi_plan valuation")
            put(f"nav.discount@{d}", n["discount_%"], "%", f"1 − 지주 시총 {n['hold_mcap']:,.0f} ÷ NAV")
            if (h := n.get("history")):
                for s in ("avg", "min", "max", "pct"):  # pct = 지금 할인율이 과거 월말 중 몇 %보다 큰가
                    put(f"nav.discount_{s}3y@{d}", h[s], "%", f"월말 {h['months']}개월 — {n['note']}")
    yearly(N, put, q, (v or {}).get("year_end", {}), base)
    if (base / "tech.json").exists():
        t = json.loads((base / "tech.json").read_text(encoding="utf-8"))
        d, px = t["기준일"], t["종가"]
        put(f"price@{d}", px, "원", f"종가 {d}")
        for k in [k for k in N if k.startswith(("eps.", "bps.")) and k.endswith("F")]:  # 예상 PER·PBR = 지금 주가 ÷ 예상 EPS·BPS
            if N[k]["v"] > 0:
                y = k.split(".")[1]
                put(f"{'per' if k.startswith('eps') else 'pbr'}.{y}@{d}", px / N[k]["v"], "배", f"종가 {d} ÷ {k}")
        mc = mcap(t)
        if mc:
            put(f"mcap@{d}", mc, "억원", f"종가×상장주식수(자사주 포함) {d}")
            ep = base / "estimate_plan.json"  # 순차입 정의 밖 부채성 항목(사채·RCPS·비지배)도 EV에 — 본문 Valuation과 같은 기준(덕산네오룩스)
            adj = sum(json.loads(ep.read_text(encoding="utf-8")).get("net_cash_adj", {}).values()) if ep.exists() else 0
            for k in [k for k in N if k.startswith("net_debt.") and k.endswith("F")]:  # 예상 EV = 지금 시총 + 그해 말 순차입금(모델) − net_cash_adj
                y = k.split(".")[1]
                ev = mc + N[k]["v"] - adj
                put(f"ev.{y}@{d}", ev, "억원", f"시총 {d} + {k}" + (f" − net_cash_adj 합 {adj:,.1f}" if adj else ""))
                if N.get(f"ebitda.{y}", {}).get("v", 0) > 0:
                    put(f"ev_ebitda.{y}@{d}", ev / N[f"ebitda.{y}"]["v"], "배", f"ev.{y}@{d} ÷ ebitda.{y}")
            ni_c = "ni_ctrl" if "ni_ctrl" in q and q.ni_ctrl.notna().any() else "ni"  # 지배 기준(peers.py·valuation.py와 같다)
            eq_c = "equity_ctrl" if "equity_ctrl" in q and q.equity_ctrl.notna().any() else "equity"
            last = q.dropna(subset=[ni_c]).tail(4)
            seq = [int(x[:4]) * 4 + int(x[-1]) for x in last.index]
            if len(last) == 4 and last.src.str.split().str[-1].nunique() == 1 and seq[-1] - seq[0] == 3:  # 같은 재무제표 기준·연속 4분기만
                ni4 = last[ni_c].sum()
                if ni4 > 0:
                    put(f"per.TTM@{d}", mc / ni4, "배", f"시총 {d} ÷ {'지배' if ni_c == 'ni_ctrl' else ''}순이익 {last.index[0]}~{last.index[-1]} 합")
            rv = q.dropna(subset=["rev"]).tail(4)
            sq = [int(x[:4]) * 4 + int(x[-1]) for x in rv.index]
            if len(rv) == 4 and sq[-1] - sq[0] == 3 and rv.src.str.split().str[-1].nunique() == 1 and rv.rev.sum() > 0:  # 적자 기업용 PSR
                put(f"psr.TTM@{d}", mc / rv.rev.sum(), "배", f"시총 {d} ÷ 매출 {rv.index[0]}~{rv.index[-1]} 합")
            eq = q[eq_c].dropna()
            if len(eq) and eq.iloc[-1] > 0:
                put(f"pbr@{d}", mc / eq.iloc[-1], "배", f"시총 {d} ÷ {'지배주주지분' if eq_c == 'equity_ctrl' else '자본총계'} {eq.index[-1]}")
    fg = json.loads((base / "fnguide.json").read_text(encoding="utf-8")).get("시세") if (base / "fnguide.json").exists() else None
    if fg:   # 화면 값 그대로. PER·PBR은 직전 연말 실적 기준이라 최근 4분기 기준 per.TTM@·pbr@와 이름을 나눈다
        d = fg["기준일"]
        for k, m, u, s in (("PER_12M", "per_fwd12", "배", "12개월 선행 PER(시장 예상)"), ("업종 PER", "per_sector", "배", "업종 PER"),
                           ("배당수익률_%", "div_yield", "%", "현금배당수익률"), ("PER", "per_fy", "배", "PER(직전 연말 실적)"), ("PBR", "pbr_fy", "배", "PBR(직전 연말 자본)")):
            put(f"{m}@{d}", fg.get(k), u, f"FnGuide {s} {d}")
    calc_plan(base, N, put)
    target_price(base, N, put)   # 총액형 방법이 calc.키를 쓴다
    (base / "numbers.json").write_text(json.dumps(N, ensure_ascii=False, indent=1), encoding="utf-8")
    return N


def calc_plan(base, N, put):
    """calc_plan.json(애널리스트 자체 계산) → calc.키. 식은 사칙연산·괄호만, 항은 numbers.json 키 또는 {"v", "src"(출처 ID)}."""
    f = base / "calc_plan.json"
    if not f.exists():
        return
    for k, c in json.loads(f.read_text(encoding="utf-8")).items():
        v, used = _calc_value(k, c, N)
        put(f"calc.{k}", v, c.get("단위", ""), f"자체 계산({c['식']}; {', '.join(dict.fromkeys(used))})" + (f" {c['설명']}" if c.get("설명") else ""))


def _calc_value(k, c, N, scale=None):
    """식 하나를 계산해 (값, 쓴 항 글). scale = {항: 배율}(민감도 표)."""
    import ast
    import operator as o
    ops = {ast.Add: o.add, ast.Sub: o.sub, ast.Mult: o.mul, ast.Div: o.truediv, ast.USub: o.neg}
    def val(name, t=c.get("항", {})):
        x = t.get(name)
        if isinstance(x, str):
            if x not in N:
                raise SystemExit(f"[중단] calc_plan.json {k}: 항 {name} = '{x}' — numbers.json에 없는 키")
            return N[x]["v"], f"{name}={x} {N[x]['v']:,g}"
        if isinstance(x, dict) and isinstance(x.get("v"), (int, float)) and x.get("src"):
            return x["v"], f"{name}={x['v']:,g}({x['src']})"
        raise SystemExit(f"[중단] calc_plan.json {k}: 항 {name} — numbers.json 키 문자열이나 {{\"v\": 값, \"src\": \"출처 ID\"}}로 쓴다")
    used = []

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            return ops[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in ops:
            return ops[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name):
            v, s = val(n.id)
            used.append(s)
            return v * (scale or {}).get(n.id, 1)
        raise SystemExit(f"[중단] calc_plan.json {k}: 식 '{c.get('식')}' — 사칙연산·괄호·항 이름만 쓴다")
    try:
        return ev(ast.parse(c["식"], mode="eval")), used
    except (SyntaxError, KeyError, ZeroDivisionError) as e:
        raise SystemExit(f"[중단] calc_plan.json {k}: {type(e).__name__} {e}") from None


def yearly(N, put, q, year_end, base):
    """확정 연도 EPS·BPS·ROE·PER·PBR·EV·EV/EBIT(·EV/NOPAT)과 예상 연도 ROE. 분모는 지배 기준.
    연말 시총·주식수는 유통주식(KRX 상장주식수 − 사업보고서 자기주식 수, valuation.json year_end 'treasury') — 못 받은 해는 상장주식수 그대로 + 경고.
    EV = 유통 시총 + 그해 4분기 말 순차입금(quarterly.csv net_debt), EV/NOPAT은 model_plan.json tax_rate가 있을 때만."""
    eqc = "equity_ctrl" if "equity_ctrl" in q and q.equity_ctrl.notna().any() else "equity"
    eq = {int(i[:4]): float(r) for i, r in q[eqc].items() if str(i).endswith("Q4") and pd.notna(r)}
    nd = {int(i[:4]): float(r) for i, r in q["net_debt"].items() if str(i).endswith("Q4") and pd.notna(r)} if "net_debt" in q else {}
    mp = base / "model_plan.json"
    tax = json.loads(mp.read_text(encoding="utf-8")).get("tax_rate") if mp.exists() else None
    g = lambda k: N.get(k, {}).get("v")  # noqa: E731
    rf = rights_factors(base)
    miss = [y for y, e in year_end.items() if e.get("treasury") is None]
    if miss:
        print(f"[경고] {'·'.join(miss)}년 말 자기주식 수가 valuation.json에 없다 — 그해 PER·PBR·EV 이력은 자기주식을 포함한 상장주식 기준(valuation.py를 다시 돌린다)")
    for y, e in year_end.items():
        y = int(y)
        ni = g(f"ni_ctrl.{y}A") if g(f"ni_ctrl.{y}A") is not None else g(f"ni.{y}A")
        t = e.get("treasury") or 0
        sh = e["shares"] - t if t < e["shares"] else e["shares"]
        e = {**e, "shares": sh, "mcap": e["mcap"] * sh / e["shares"]}
        src = (f"{e['date']} KRX 시총·유통주식(상장주식 − 자기주식 {t:,}주)" if "treasury" in e
               else f"{e['date']} KRX 시총·상장주식수(자기주식 포함)")
        later = [r for r in rf if r[0] > e["date"]]  # 그해 말 뒤 권리락 → 그해 EPS·BPS를 소급 조정
        f = 1.0
        for r in later:
            f *= r[1]
        adj_src = "; ".join(r[2] for r in later)
        split = e.get("adj", f) / f   # 수정주가 비율에서 유상증자 몫을 뺀 나머지 = 무상증자·액면분할·병합
        if abs(split - 1) > 0.05:
            f, adj_src = f * split, "; ".join(x for x in (adj_src, f"무상증자·액면분할(원주가 ÷ 수정주가 {split:.2f})") if x)
        if ni is not None:
            put(f"eps.{y}A", ni * 1e8 / e["shares"], "원", f"지배순이익 {y} ÷ {src}")
            if f != 1:
                put(f"eps_adj.{y}A", ni * 1e8 / e["shares"] / f, "원", f"eps.{y}A ÷ 조정계수 {f:.4f}({adj_src})")
            if ni > 0:
                put(f"per.{y}A", e["mcap"] / ni, "배", f"{src} ÷ 지배순이익 {y}")
        if y in eq:
            put(f"bps.{y}A", eq[y] * 1e8 / e["shares"], "원", f"{y}말 지배주주지분 ÷ {src}")
            if f != 1:
                put(f"bps_adj.{y}A", eq[y] * 1e8 / e["shares"] / f, "원", f"bps.{y}A ÷ 조정계수 {f:.4f}({adj_src})")
            put(f"pbr.{y}A", e["mcap"] / eq[y], "배", f"{src} ÷ {y}말 지배주주지분")
            if ni is not None:
                put(f"roe.{y}A", ni / ((eq[y] + eq.get(y - 1, eq[y])) / 2) * 100, "%", f"지배순이익 {y} ÷ 평균 지배주주지분")
        if y in nd:
            ev, op = e["mcap"] + nd[y], g(f"op.{y}A")
            put(f"ev.{y}A", ev, "억원", f"{src} + {y}말 순차입금")
            if op and op > 0:
                put(f"ev_ebit.{y}A", ev / op, "배", f"ev.{y}A ÷ 영업이익 {y}")
                if tax is not None:
                    put(f"ev_nopat.{y}A", ev / (op * (1 - tax)), "배", f"ev.{y}A ÷ 영업이익 {y} × (1 − 세율 {tax:g}, model_plan tax_rate)")
    ff = base / "fnguide.json"   # 1차 출처에 있는 연도는 FnGuide 값 그대로 — 전환우선주·자기주식·무상증자가 이미 반영돼 있다(257720 2025년 PBR 5.17 → 5.54)
    fn = json.loads(ff.read_text(encoding="utf-8")).get("지표", {}) if ff.exists() else {}
    for y, d in fn.items():
        for k, n, u in (("eps", "EPS", "원"), ("bps", "BPS", "원"), ("per", "PER", "배"), ("pbr", "PBR", "배")):
            if n in d and g(f"{k}.{y}A") is not None:
                N.pop(f"{k}_adj.{y}A", None)   # FnGuide EPS·BPS는 이미 수정주가 기준
                put(f"{k}.{y}A", d[n], u, f"FnGuide 투자지표 {y}/12({n}, 수정주가·수정주식수 기준)")
    mf = base / "model.json"
    ma = json.loads(mf.read_text(encoding="utf-8"))["annual"] if mf.exists() and (base / "model_plan.json").exists() else {}
    for k in [k for k in N if k.startswith("bps.") and k.endswith("F")]:  # 예상 ROE = 예상 EPS ÷ 평균 BPS
        y = int(k.split(".")[1][:4])
        prev = g(f"bps.{y - 1}A") or g(f"bps.{y - 1}F")
        e0 = ma.get(str(y - 1), {}).get("equity_end", eq.get(y - 1))
        if "equity_end" in ma.get(str(y), {}) and e0:  # 모델 추정: 지배순이익 ÷ 평균 지배주주지분 — 주식수가 바뀌는 해에 주당 값을 섞지 않는다
            put(f"roe.{y}F", ma[str(y)]["ni_ctrl"] / ((ma[str(y)]["equity_end"] + e0) / 2) * 100, "%", f"우리 추정 지배순이익 {y} ÷ 평균 지배주주지분")
        elif g(f"eps.{y}F") is not None and prev:
            put(f"roe.{y}F", g(f"eps.{y}F") / ((N[k]["v"] + prev) / 2) * 100, "%", f"우리 추정 EPS {y} ÷ 평균 BPS")


def rights_factors(base):
    """주주배정 유상증자의 무상 요소(할인 발행) 조정계수(K-IFRS 1033 문단 A2): 권리락 전 종가 ÷ 이론 권리락 주가.
    이론 권리락 주가 = (전 종가 × 구주 + 발행가 × 신주) ÷ (구주 + 신주). 원천: rights_issues.json(dart_q.rights_issues) + prices.csv.
    ponytail: 증자한 해 자체(연말 주식수에 신주 포함)는 가중평균 주식수 대신 연말 주식수 그대로 — 그해가 확정되면 가중평균으로 바꾼다."""
    ri, pf = base / "rights_issues.json", base / "prices.csv"
    if not ri.exists():
        return []
    px = pd.read_csv(pf, encoding="utf-8-sig") if pf.exists() else None
    out = []
    for r in json.loads(ri.read_text(encoding="utf-8")):
        before = px[px["날짜"] < r["권리락일"]].tail(1) if px is not None else []
        if len(before):
            p0, old = float(before["종가"].iloc[0]), float(before["상장주식수"].iloc[0])
        else:  # prices.csv(380일)보다 오래된 권리락: stockkit 일별 시총(원주가·그날 주식수, 기존 수집 데이터)으로
            import valuation
            m = valuation.mcap_on(base.name, pd.Timestamp(r["권리락일"]) - pd.Timedelta(days=1), back=10)
            if not m:
                print(f"[경고] 권리락 {r['권리락일']} 전 종가를 prices.csv·stockkit 어디서도 못 찾았다 — 과거 EPS·BPS 조정을 못 했다")
                continue
            p0, old = m["mcap"] * 1e8 / m["shares"], m["shares"]
        terp = (p0 * old + r["발행가"] * r["신주수"]) / (old + r["신주수"])
        if p0 > terp:  # 시가보다 싸게 발행했을 때만 무상 요소가 있다
            out.append((r["권리락일"], p0 / terp, f"K-IFRS 1033 유상증자 {r['권리락일']} 권리락: 전 종가 {p0:,.0f}원 ÷ 이론 권리락가 {terp:,.0f}원"))
    return out


def forecast_table(N):
    """IR협의회 Forecast 표: 확정 3개 연도 + 예상 연도. 값은 모두 numbers.json(손으로 옮기지 않는다)."""
    A = sorted({int(k.split(".")[1][:4]) for k in N if k.startswith("rev.") and k.endswith("A")})[-3:]
    F = sorted({int(k.split(".")[1][:4]) for k in N if k.startswith("rev.") and k.endswith("F")})[:3]  # 표지 폭: 계획이 더 길어도 앞 3개 추정 연도(부록 표는 전 연도)
    if not F:
        return None
    mk = next((k.split("@")[1] for k in N if k.startswith("price@")), None)

    def v(m, y):
        for k in (f"{m}.{y}A", f"{m}.{y}F") + ((f"{m}.{y}F@{mk}",) if f"eps.{y}F" in N else ()):  # 예상 배수는 우리 EPS가 있을 때만(컨센 PER과 섞지 않는다)
            if k in N:
                return N[k]["v"]
        return None

    def yoy(m, y):
        a, b = val(m, y), val(m, y - 1)
        if a is None or b is None or b == 0:
            return "-"
        return "흑전" if b < 0 < a else "적전" if a < 0 < b else "적지" if a < 0 and b < 0 else f"{(a / b - 1) * 100:+,.1f}"

    def val(m, y):  # 값 행과 같은 대체 규칙: 지배순이익이 빈 해는 순이익, 이익률은 영업이익 ÷ 매출(저장값 17.95를 다시 반올림해 18.0이 되지 않게)
        if m == "ni_ctrl" and v(m, y) is None:
            return v("ni", y)
        if m == "opm" and v("op", y) is not None and v("rev", y):
            return v("op", y) / v("rev", y) * 100
        return v(m, y)

    adj = lambda m, y: v(f"{m}_adj", y) if v(f"{m}_adj", y) is not None else v(m, y)  # noqa: E731  유상증자 소급 조정값 우선
    f = lambda x, d=0: "-" if x is None else _num(x, d)  # noqa: E731
    rows = [("매출액(억원)", lambda y: f(v("rev", y))), ("증감률(%)", lambda y: yoy("rev", y)),
            ("영업이익(억원)", lambda y: f(v("op", y))), ("증감률(%)", lambda y: yoy("op", y)),
            ("영업이익률(%)", lambda y: f(val("opm", y), 1)),
            ("지배순이익(억원)", lambda y: f(val("ni_ctrl", y))),
            ("증감률(%)", lambda y: yoy("ni_ctrl", y)), ("EPS(원)", lambda y: f(adj("eps", y))), ("BPS(원)", lambda y: f(adj("bps", y))),
            ("ROE(%)", lambda y: f(v("roe", y), 1)),
            ("PER(배)", lambda y: "적자" if v("per", y) is None and (v("eps", y) or v("ni_ctrl", y) or 0) < 0 else f(v("per", y), 1)),
            ("PBR(배)", lambda y: f(v("pbr", y), 1)),
            ("EV/EBITDA(배)", lambda y: f(v("ev_ebitda", y), 1)), ("ROIC(%)", lambda y: f(v("roic", y), 1))]
    cols = A + F
    L = ["| (12월 결산) | " + " | ".join(f"{y}{'A' if y in A else 'F'}" for y in cols) + " |", "|---|" + "---:|" * len(cols)]
    cells = [(lab, [fn(y) for y in cols]) for lab, fn in rows]
    L += [f"| {lab} | " + " | ".join(c) + " |" for lab, c in cells if any(x != "-" for x in c)]   # 시장 예상에 없는 지표(ROIC)는 행째 뺀다
    L += ["", f"자료: DART(확정), 자체 추정(F). 확정 연도 PER·PBR은 연말 KRX 시총, F는 {mk} 종가 기준. 지배주주 기준"
          + (". 과거 EPS·BPS는 유상증자 무상 요소만큼 소급 조정(K-IFRS 1033)" if any("_adj." in k and "1033" in x.get("src", "") for k, x in N.items()) else "")
          + (". 과거 EPS·BPS는 무상증자·액면분할로 바뀐 주식 수에 맞춰 조정" if any("_adj." in k and "무상증자·액면분할" in x.get("src", "") for k, x in N.items()) else "")]
    return "\n".join(L)


DEFAULT_FMT = {"억원": 0, "%": 1, "원": 0, "배": 1, "개월": 0, "주": 0}


def _half_up(v, dec):
    """사사오입 — f-string은 짝수 쪽으로 반올림해 966.5가 966이 되고, estimate 표는 967이었다(2026-12-08 두산테스나)."""
    from decimal import ROUND_HALF_UP, Decimal
    v = float(v)   # numpy 실수도(repr가 'np.float64(..)'라 Decimal이 못 읽는다)
    if v != v or v in (float("inf"), float("-inf")):
        return v
    return float(Decimal(repr(v)).quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP))


def cover_skip(base):
    """kpi_plan.json "cover_skip": 표지 Key Data에서 뺄 키 앞머리(예: 우선주가 커서 보통주 시총 배수가 본문 기준과 어긋날 때)."""
    p = Path(base) / "kpi_plan.json"
    return tuple(json.loads(p.read_text(encoding="utf-8")).get("cover_skip", ())) if p.exists() else ()


def _num(v, dec=0, fmt=None):
    """표 숫자 — _fmt과 같은 사사오입(본문 967억원 vs 표 966, 2026-12-08 두산테스나). fmt('{:,.0f}')을 주면 그 자리수로."""
    if v != v or abs(v) == float("inf"):   # 매출 0인 분기의 이익률
        return "-"
    if fmt:
        m = re.search(r"\.(\d)f", fmt)
        dec = int(m.group(1)) if m else 0
        s = fmt.format(_half_up(v, dec))
    else:
        s = f"{_half_up(v, dec):,.{dec}f}"
    return s.lstrip("+-") if not any(c in "123456789" for c in s) else s   # 0으로 반올림되면 부호를 뗀다(브리지 '-0'·민감도 '+0')


def _fmt(v, unit, dec):
    if unit == "억원" and abs(v) >= 10000:  # 1조 이상은 조원
        return f"{_half_up(v / 10000, max(dec, 1)):,.{max(dec, 1)}f}조원"
    s = f"{_half_up(v, dec):,.{dec}f}"
    return s + ("원" if unit == "원" else "%" if unit == "%" else "배" if unit == "배" else "억원" if unit == "억원" else unit)


def _get(N, k):
    if k not in N:
        raise KeyError(k)
    return N[k]


def _spec(spec, unit):
    """'억,0' → ('억원', 0). 단위를 비우면 원천 단위, 자리수를 비우면 기본."""
    u, _, d = (spec or "").partition(",")
    u = {"억": "억원", "조": "억원"}.get(u, u) or unit
    return u, int(d) if d else DEFAULT_FMT.get(u, 1)


def fill(text, N, tables=None, log=None):
    """자리표시 치환. 모르는 키는 KeyError(본문을 합치지 않는다).
    {{n:op.2026Q3}} 값 · {{n:opm.2026F|%,1}} 형식 지정
    {{g:op.2026Q3/op.2025Q3}} 증감률(부호 바뀌면 흑전·적전·적지) · {{d:opm.2026F-opm.2025A|%p,1}} 차이 · {{s:rev.A/rev.B}} 비중 %
    {{table:이름}} tables[이름] 문자열."""
    tables = tables or {}

    def one(m):
        r = _one(m)
        if log is not None:  # verify_numbers가 치환 값·코드가 만든 표 줄을 '코드 계산'으로 보고 원문 대조에서 뺀다
            log.extend([ln.strip() for ln in r.splitlines() if ln.strip()] if m.group(1) == "table" else [r])
        return r

    def _one(m):
        kind, body = m.group(1), m.group(2)
        expr, _, spec = body.partition("|")
        if kind == "table":
            if expr not in tables:
                raise KeyError(f"table:{expr}")
            return tables[expr]
        if kind == "n":
            x = _get(N, expr)
            u, d = _spec(spec, x["unit"])
            return _fmt(x["v"], u, d)
        masked = re.sub(r"@\d{4}-\d\d-\d\d", lambda z: "@" + "#" * (len(z.group()) - 1), expr)  # 키 안 날짜의 '-'는 연산자가 아니다
        i = re.search(r"[/-]", masked)
        if not i:
            raise KeyError(f"{kind}:{expr} 연산자(/ 또는 -) 없음")
        a, op, b = expr[:i.start()], expr[i.start()], expr[i.start() + 1:]
        xa, xb = _get(N, a), _get(N, b)
        x, y = xa["v"], xb["v"]
        if kind == "d":
            u, d = _spec(spec, "%p" if xa["unit"] == "%" else xa["unit"])
            return f"{x - y:+,.{d}f}{u}"
        if y == 0:
            raise KeyError(f"{kind}:{expr} 분모 0")
        if kind == "s":
            return f"{x / y * 100:,.{_spec(spec, '%')[1]}f}%"
        if y < 0 or x < 0:  # g: 증감률은 둘 다 흑자일 때만
            return "흑자전환" if y < 0 < x else "적자전환" if x < 0 < y else "적자지속"
        return f"{(x / y - 1) * 100:+,.{_spec(spec, '%')[1]}f}%"

    def with_josa(m):  # 작성자는 치환될 단위를 못 보고 조사를 단다 — '2,181억원를' → '2,181억원을'
        r = one(m)
        return r + (josa(r, m.group(3)) if m.group(3) else "")
    return re.sub(r"\{\{(n|g|d|s|table):([^}]+)\}\}(?:(으로|로|을|를|은|는|이|가|과|와)(?![가-힣]))?", with_josa, text)


JOSA = {"을": "을를", "를": "을를", "은": "은는", "는": "은는", "이": "이가", "가": "이가", "과": "과와", "와": "과와"}
_DIGIT_JONG = {"0": 21, "1": 8, "3": 16, "6": 1, "7": 8, "8": 8}   # 영(ㅇ)·일(ㄹ)·삼(ㅁ)·육(ㄱ)·칠(ㄹ)·팔(ㄹ), 나머지 숫자는 받침 없음


def josa(val, p):
    """읽는 소리의 받침으로 조사를 고른다: 원·억·년(받침) / 배·%·조(받침 없음), 숫자는 일·삼·육·칠·팔·영이 받침.
    '로/으로'는 받침이 있고 ㄹ이 아닐 때만 '으로'(990억원으로·61개월로·18.5배로) — 2026-12-09 두산테스나 '억원로' 6곳."""
    c = val.rstrip()[-1:]
    jong = (ord(c) - 0xAC00) % 28 if "가" <= c <= "힣" else _DIGIT_JONG.get(c, 0)
    if p in ("로", "으로"):
        return "으로" if jong not in (0, 8) else "로"
    return JOSA[p][0 if jong else 1]


FLOW = ("rev", "cogs", "gp", "sga", "op", "ni", "ni_ctrl", "cfo", "cfi", "cff", "capex")
STOCK = ("cash", "liquid", "ar", "inv", "ppe", "ap", "debt", "net_debt", "equity", "nci", "equity_ctrl")


def cash_col(base):
    """재무표 현금 행의 확정 연도 열 — 추정 모델이 출발한 현금 기준(model.json cash_basis)과 같게.
    liquid = 현금및현금성자산 + 단기금융상품 + 유동 당기손익금융자산(순차입금과 같은 묶음). 모델이 없거나 옛 model.json이면 cash."""
    mj = Path(base) / "model.json"
    if mj.exists() and (Path(base) / "model_plan.json").exists():
        return json.loads(mj.read_text(encoding="utf-8")).get("cash_basis", "cash")
    return "cash"


def nonop_gap(base, n=3):
    """확정 연도(annual.csv 마지막 n개) 가운데 영업이익과 지배순이익이 크게 다른 해의 경고 글 목록(--numbers가 찍는다, 막지 않음).
    기준: |지배순이익 − 영업이익| ≥ |영업이익| × 0.5 이면서 매출의 3% 이상. 원인 후보는 그해 사업보고서 손익계산서(raw/{연도}_11011.json)의
    영업외·세금 계정을 금액 큰 순으로 붙인다(2026-12-12 삼현: 2025년 영업이익 8억원·지배순이익 104억원인데 본문에 원인이 없었다)."""
    f = Path(base) / "annual.csv"
    if not f.exists():
        return []
    out = []
    for y, r in pd.read_csv(f, index_col=0).tail(n).iterrows():
        ni = r.get("ni_ctrl") if pd.notna(r.get("ni_ctrl")) else r.get("ni")
        if pd.isna(ni) or pd.isna(r.get("op")) or pd.isna(r.get("rev")):
            continue
        gap = abs(ni - r["op"])
        if gap < abs(r["op"]) * 0.5 or gap < r["rev"] * 0.03:
            continue
        acc, raw = {}, Path(base) / "raw" / f"{y}_11011.json"
        if raw.exists():
            for x in json.loads(raw.read_text(encoding="utf-8")).get("list", []):
                nm = str(x.get("account_nm", "")).strip()
                if x.get("sj_div") in ("IS", "CIS") and any(k in nm for k in ("금융수익", "금융비용", "금융원가", "기타수익", "기타비용", "지분법", "법인세비용", "중단영업")):
                    try:
                        acc.setdefault(nm, float(x["thstrm_amount"]) / 1e8)
                    except (TypeError, ValueError, KeyError):
                        pass
        big = [f"{k} {_num(v)}억원" for k, v in sorted(acc.items(), key=lambda kv: -abs(kv[1])) if abs(v) >= gap * 0.1]
        out.append(f"{y}년 영업이익 {_num(r['op'])}억원 vs 지배순이익 {_num(ni)}억원 — 본문 실적 절에 영업외 원인(공시 주석)을 적는다"
                   + (f". 원인 후보(사업보고서 손익계산서): {', '.join(big)}" if big else ""))
    return out


_IS_ROWS = (("금융수익", ("금융수익",)), ("금융비용", ("금융비용", "금융원가")), ("기타수익", ("기타수익",)), ("기타비용", ("기타비용",)),
            ("지분법손익", ("지분법",)), ("법인세차감전순이익", ("차감전",)), ("법인세비용", ("법인세",)))   # 계정 이름에 든 말(앞에서부터 먼저 맞는 행)


def nonop_table(base):
    """{{table:nonop}} 영업이익 → 지배순이익 사이(영업외·세금·비지배)를 연도별 한 표로. 모델이 없으면 None.
    확정 연도(annual.csv 마지막 3개) = 사업보고서 손익계산서(raw/{연도}_11011.json — nonop_gap과 같은 원천) 계정, 순이익은 annual.csv.
    추정 연도 = model.json 분기 합: 금융수익·금융비용은 잔액 기준 이자(bs.debt_rate·cash_rate, 추가 조달 이자 포함)를 계산했을 때만,
    '그 밖의 영업외손익'은 계획 nonop. 확정 분기가 섞인 해는 영업이익·순이익만(분기 영업외 계정은 수집 범위 밖)."""
    base = Path(base)
    mj = base / "model.json"
    if not (mj.exists() and (base / "model_plan.json").exists()):
        return None
    mo = {"quarters": [], "annual": {}, **json.loads(mj.read_text(encoding="utf-8"))}
    C = {}  # 열 → {행: 값}
    if (base / "annual.csv").exists():
        for y, r in pd.read_csv(base / "annual.csv", index_col=0).tail(3).iterrows():
            acc, raw = {}, base / "raw" / f"{y}_11011.json"
            for x in json.loads(raw.read_text(encoding="utf-8")).get("list", []) if raw.exists() else []:
                nm = str(x.get("account_nm", "")).strip()
                lab = next((k for k, ws in _IS_ROWS if any(w in nm for w in ws)), None) if x.get("sj_div") in ("IS", "CIS") else None
                if lab and lab not in acc:
                    try:
                        acc[lab] = float(x["thstrm_amount"]) / 1e8
                    except (TypeError, ValueError, KeyError):
                        pass
            g = lambda k: None if pd.isna(r.get(k)) else float(r[k])  # noqa: E731
            op, ni, nic, pbt = g("op"), g("ni"), g("ni_ctrl"), acc.get("법인세차감전순이익")
            known = acc.get("금융수익", 0) - acc.get("금융비용", 0) + acc.get("기타수익", 0) - acc.get("기타비용", 0) + acc.get("지분법손익", 0)
            C[str(y)] = {**acc, "영업이익": op, "당기순이익": ni, "지배주주순이익": nic,
                         "비지배지분순이익": None if ni is None or nic is None else ni - nic,
                         "그 밖의 영업외손익": None if pbt is None or op is None else pbt - op - known}
    q = pd.read_csv(base / "quarterly.csv", index_col=0) if (base / "quarterly.csv").exists() else None
    has, part = any("interest" in r for r in mo["quarters"]), []
    for y, a in mo["annual"].items():
        f = [r for r in mo["quarters"] if r["q"].startswith(y)]
        s = lambda k: sum(r.get(k, 0) for r in f)  # noqa: E731
        ni = s("ni")
        if not f:  # 분기 줄이 없는 옛 model.json
            continue
        if a.get("확정분기"):
            h = q[q.index.str.startswith(y) & (q.index <= mo["base_q"])]["ni"] if q is not None and "ni" in q else None
            ni = h.sum() + ni if h is not None and h.notna().all() else None
            C[f"{y}F"] = {"영업이익": a["op"], "당기순이익": ni, "지배주주순이익": a["ni_ctrl"],
                          "비지배지분순이익": None if ni is None else ni - a["ni_ctrl"]}
            part.append(f"{y}F")
            continue
        cost, inc = s("interest") if has else s("interest_add"), s("interest_income")
        C[f"{y}F"] = {"영업이익": a["op"], "금융수익": inc if has else None, "금융비용": cost if has or cost else None,
                      "그 밖의 영업외손익": s("pbt") - s("op") - s("equity_method") + cost - inc, "지분법손익": s("equity_method"),
                      "법인세차감전순이익": s("pbt"), "법인세비용": s("pbt") - ni, "당기순이익": ni,
                      "비지배지분순이익": ni - s("ni_ctrl"), "지배주주순이익": a["ni_ctrl"]}
    if not C:
        return None
    L = ["| (억원) | " + " | ".join(C) + " |", "|---|" + "---:|" * len(C)]
    for lab in ("영업이익", "금융수익", "금융비용", "기타수익", "기타비용", "그 밖의 영업외손익", "지분법손익", "법인세차감전순이익", "법인세비용",
                "당기순이익", "비지배지분순이익", "지배주주순이익"):
        v = [c.get(lab) for c in C.values()]
        if any(x for x in v):
            L.append(f"| {lab} | " + " | ".join("-" if x is None else _num(x) for x in v) + " |")
    note = ["확정 연도의 '그 밖의 영업외손익'은 법인세차감전순이익에서 영업이익과 위 항목을 뺀 나머지",
            "추정 연도는 " + ("금융수익·금융비용을 현금·차입 잔액(추가 조달 포함)에 금리를 곱해 계산하고, 그 밖의 영업외손익은 따로 둔 가정" if has
                          else "이자를 따로 나누지 않아 '그 밖의 영업외손익'에 이자·외환 등 영업외 가정이 모두 들어 있다"),
            f"{'·'.join(part)}는 확정 분기가 섞여 영업이익과 순이익만 싣는다" if part else ""]
    return "\n".join(L + ["", "주: " + ". ".join(x for x in note if x), "자료: DART 사업보고서(확정), 자체 추정(F)"])


def model_warnings(base):
    """추정 모델 계획의 빈 곳 경고 글 목록(--numbers가 찍는다, 막지 않음 — 2026-12-12 삼현 외부 검토 2차).
    ① 추정 연도 CAPEX 합(확정 분기 공시 + 추정)에서 상각 계획이 있는 새 자산(부문 assets 금액)을 뺀 나머지가 20%를 넘는다(비용 구조 방식만).
    ② 추가 조달 필요가 있는데 금리(bs.borrow_rate·bs.debt_rate)가 없어 그 이자가 0이다."""
    base = Path(base)
    if not ((base / "model.json").exists() and (base / "model_plan.json").exists()):
        return []
    mo, p = (json.loads((base / f).read_text(encoding="utf-8")) for f in ("model.json", "model_plan.json"))
    out, b = [], p.get("bs") or {}
    capex = sum(a["capex"] if "capex" in a else sum(r["capex"] for r in mo["quarters"] if r["q"].startswith(y)) for y, a in mo["annual"].items())
    dep = sum(a["amount"] for s in p["segments"].values() for a in s.get("assets", []) if a["start"] <= p["quarters"][-1])
    if p.get("cost") and capex - dep > 0.2 * capex:
        out.append(f"추정 CAPEX 합 {_num(capex)}억원 중 상각이 잡힌 자산 {_num(dep)}억원 — 나머지 {_num(capex - dep)}억원은 상각 계획이 없다"
                   "(토지·건설중이면 why에 적는다)")
    bor = max((r.get("borrow", 0) for r in mo["quarters"]), default=0)
    if bor and "borrow_rate" not in b and not b.get("debt_rate"):
        out.append(f"추가 조달 필요가 최대 {_num(bor)}억원인데 금리가 없어 그 이자를 0으로 뒀다 — bs.borrow_rate(또는 bs.debt_rate)를 적는다")
    return out


def _qchunks(qs, cap=9):
    """분기 이름 목록을 표 한 벌에 cap개까지, 넘으면 연도 경계에서 나눈다(2030년까지 추정하면 17개 분기라 한 표에 안 들어간다)."""
    out = []
    for y in dict.fromkeys(x[:4] for x in qs):
        g = [x for x in qs if x[:4] == y]
        if out and len(out[-1]) + len(g) <= cap:
            out[-1] += g
        else:
            out.append(g)
    return out


def seg_q_table(plan, base_rev=None):
    """부문별 분기 매출과 전분기 대비(%) — 검수자가 '회복' 같은 서술을 분기 숫자와 대조한다(estimate_tables.md에 싣는다).
    첫 추정 분기의 전분기: 부문은 계획의 rev_prev(선택 — 기준 분기 부문 매출), 합계는 base_rev(기준 분기 공시 매출). 없거나 0 이하면 '-'."""
    Q = plan["quarters"]
    idx = {x: i for i, x in enumerate(Q)}
    segs = {k: (s["rev"], s.get("rev_prev")) for k, s in plan["segments"].items()}
    segs["합계"] = ([sum(s["rev"][i] for s in plan["segments"].values()) for i in range(len(Q))], base_rev)

    def qoq(r, prev, i):
        b = r[i - 1] if i else prev
        return "-" if b is None or pd.isna(b) or b <= 0 else _num((r[i] / b - 1) * 100, fmt="{:+.1f}")
    L = []
    for ch in _qchunks(Q):
        L += [""] * bool(L) + ["| (억원) | " + " | ".join(x + "F" for x in ch) + " |", "|---|" + "---:|" * len(ch)]
        for k, (r, prev) in segs.items():
            L += [f"| {k} | " + " | ".join(_num(r[idx[x]]) for x in ch) + " |",
                  f"| {k} 전분기 대비(%) | " + " | ".join(qoq(r, prev, idx[x]) for x in ch) + " |"]
    return "\n".join(L)


def annual_frames(base, n):
    """확정 연도(4개 분기가 다 있는 해) 마지막 n개의 흐름(분기 합)·잔액(4분기 말)과 model.json 연간 추정(확정 연도 제외)."""
    q = pd.read_csv(base / "quarterly.csv", index_col=0)
    q["y"] = q.index.str[:4]
    full = [y for y, g in q.groupby("y") if len(g) == 4][-n:]
    flow = annual_flow(base, [c for c in FLOW if c in q]).reindex(full)
    end = q[q.index.str.endswith("Q4") & q.y.isin(full)].set_index("y")[[c for c in STOCK if c in q]]
    mj = base / "model.json"
    use_model = mj.exists() and (base / "model_plan.json").exists()  # build·charts.forecast_years와 같은 조건
    F = json.loads(mj.read_text(encoding="utf-8")).get("annual", {}) if use_model else {}
    return q, full, flow, end, {y: a for y, a in F.items() if y not in full}


def annual_flow(base, cols):
    """확정 연도 흐름 값 단일 규칙(표·도표·numbers.json 공통): 사업보고서 annual.csv 값 우선, 그 값이 없으면 4개 분기 합.
    해 = 4개 분기가 다 있는 해 ∪ annual.csv의 해."""
    q = pd.read_csv(base / "quarterly.csv", index_col=0)
    yr = q.groupby(q.index.str[:4])
    out = yr[[c for c in cols if c in q]].sum(min_count=4)[yr.size() == 4]
    if (base / "annual.csv").exists():
        a = pd.read_csv(base / "annual.csv", index_col=0)
        a.index = a.index.astype(str)
        out = a[[c for c in cols if c in a]].combine_first(out)
    return out


def financials_table(base):
    """IR협의회 부록식 연간 재무 요약: 확정 5개년(분기 합·연말 잔액) + 자체 추정 연도(model.json)."""
    q, full, flow, end, F = annual_frames(base, 5)
    cols = full + [f"{y}F" for y in F]
    cc = cash_col(base)
    rows = [("매출액", "rev", "rev"), ("영업이익", "op", "op"), ("지배순이익", "ni_ctrl" if "ni_ctrl" in q and q["ni_ctrl"].notna().any() else "ni", "ni_ctrl"), ("영업활동현금흐름", "cfo", "cfo"),
            ("설비투자", "capex", "capex"), ("지배주주지분", "equity_ctrl" if "equity_ctrl" in q and q["equity_ctrl"].notna().any() else "equity", "equity_end"),
            ("현금성 자산(단기금융상품 포함)" if cc == "liquid" else "현금", cc, "cash_end"),
            ("총차입금", "debt", "debt_end"), ("순차입금", "net_debt", "net_debt_end")]
    f = lambda x: "-" if x is None or pd.isna(x) else _num(x)  # noqa: E731
    if not cols:  # 상장 첫해(4개 분기 미만)·모델 없음
        return None
    out = ["| (억원) | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    cells, miss_f = [], []
    for lab, a, fk in rows:
        src = flow if a in flow.columns else end
        if a not in src.columns:
            continue
        r = [f(src.at[y, a]) if y in src.index else "-" for y in full] + [f(F[y].get(fk)) for y in F]
        if F and any(x == "-" for x in r[len(full):]):
            miss_f.append(lab)
        cells += r
        out.append(f"| {lab} | " + " | ".join(r) + " |")
    blank = sum(x == "-" for x in cells) / max(len(cells), 1)
    if blank > 0.3:  # 2026-12-08 덕산네오룩스: 설비투자 전부 '-' 등 빈칸이 많은 표가 관문을 그냥 통과했다
        print(f"[경고] 부록 재무표 빈칸 {blank:.0%}({sum(x == '-' for x in cells)}/{len(cells)}칸) — quarterly.csv·model.json 원천 확인")
    note = [f"주: F열 '-'({'·'.join(miss_f)})는 추정 모델 범위 밖(model.json에 해당 값 없음)"] if miss_f else []
    return "\n".join(out + [""] + note + ["자료: DART 분기·사업보고서" + ("(확정), 자체 추정(F)" if F else "")])


def irc_tables(base, N):
    """IR협의회 부록 재무 4표 {{table:is}}·{{table:bs}}·{{table:cf}}·{{table:ratios}}: 확정 3개년 + 추정 연도 전부(계획이 준 만큼).
    확정 = DART 분기 합·4분기 말 잔액(quarterly.csv·annual.csv), 추정 = model.json 연간, 배수 = numbers.json.
    모델이 다루지 않는 칸은 '-'로 두고 표 아래 '주:'에 항목을 적는다. 값이 하나도 없는 행은 뺀다."""
    q, full, flow, end, F = annual_frames(base, 4)  # 4년을 받아 첫해 증가율 계산에 쓰고 3년만 보인다
    if not full:
        return {}
    show = full[-3:]
    ys = full + list(F)
    nA = len(full)
    nan = lambda x: x is None or pd.isna(x)  # noqa: E731
    col = lambda df, c: [float(df.at[y, c]) if c in df.columns and y in df.index and not pd.isna(df.at[y, c]) else None for y in full]  # noqa: E731
    mod = lambda k: [F[y].get(k) if k else None for y in F]  # noqa: E731
    ser = lambda df, c, k: col(df, c) + mod(k)  # noqa: E731
    div = lambda a, b, m=1: [None if nan(x) or nan(y) or y == 0 else x / y * m for x, y in zip(a, b)]  # noqa: E731

    def growth(s):
        out = [None]
        for b, a in zip(s, s[1:]):
            out.append(None if nan(a) or nan(b) or b == 0 else "흑전" if b < 0 < a else "적전" if a < 0 < b else "적지" if a < 0 and b < 0
                       else (a / b - 1) * 100)
        return out

    def fmt(x, d):
        return "-" if nan(x) else x if isinstance(x, str) else _num(x, d)

    part = "·".join(f"{y}F = 확정 {a['확정분기']}개 분기 + 추정 {4 - a['확정분기']}개 분기" for y, a in F.items() if a.get("확정분기"))
    head = ["| (12월 결산) | " + " | ".join(show + [f"{y}F" for y in F]) + " |", "|---|" + "---:|" * (len(show) + len(F))]

    def table(rows, unit_note, src, last=""):
        out, miss = list(head), []
        for lab, s, d in rows:
            s = s[nA - len(show):]
            if all(nan(x) or x == 0 for x in s):   # 값이 없거나 전부 0인 행(종속회사 없는 회사의 비지배지분 '-'·'0' 섞임, 2026-12-09)
                continue
            if F and any(nan(x) for x in s[len(show):]):
                miss.append(lab)
            out.append(f"| {lab} | " + " | ".join(fmt(x, d) for x in s) + " |")
        note = [x for x in (unit_note, part, f"F열 '-'는 자체 추정 모델이 다루지 않는 항목({'·'.join(miss)})" if miss else "", last.rstrip(".")) if x]
        return "\n".join(out + [""] + (["주: " + ". ".join(note)] if note else []) + [src])

    src = "자료: DART 분기·사업보고서" + ("(확정), 자체 추정(F)" if F else "")
    rev, op = ser(flow, "rev", "rev"), ser(flow, "op", "op")
    nic = "ni_ctrl" if "ni_ctrl" in q and q["ni_ctrl"].notna().any() else "ni"
    ni_c = ser(flow, nic, "ni_ctrl")
    capex = [None if nan(x) else abs(x) for x in ser(flow, "capex", "capex")]  # 옛 CSV는 출처별 부호가 섞여 있다(charts.financial_set과 같다)
    cfo = ser(flow, "cfo", "cfo")
    eqc = "equity_ctrl" if "equity_ctrl" in q and q["equity_ctrl"].notna().any() else "equity"
    eq_c, nd = ser(end, eqc, "equity_end"), ser(end, "net_debt", "net_debt_end")
    liq = cash_col(base) == "liquid"  # 추정 모델과 같은 현금 기준(2026-12-12 삼현: 단기금융상품이 빠져 추정 현금이 음수로 인쇄됐다)
    cash_row = ("현금성 자산(단기금융상품 포함)" if liq else "현금및현금성자산", ser(end, "liquid" if liq else "cash", "cash_end"), 0)
    gp = ser(flow, "gp", "gp")
    gpm = [("매출총이익률(%)", div(gp, rev, 100), 1)] if any(a.get("gp") is not None for a in F.values()) else []  # 계획에 판관비(sga_q)가 있을 때만
    oth = [("기타영업손익", [None if nan(o) or nan(g) or nan(s) else o - g + s for o, g, s in zip(op, gp, ser(flow, "sga", "sga"))], 0)] \
        if any(a.get("other_op") is not None for a in F.values()) else []  # 계획에 other_op_q가 있을 때만
    T = {"is": table([("매출액", rev, 0), ("매출액 증가율(%)", growth(rev), 1), ("매출원가", ser(flow, "cogs", "cogs"), 0),
                      ("매출총이익", gp, 0), *gpm, ("판매비와관리비", ser(flow, "sga", "sga"), 0), *oth, ("영업이익", op, 0),
                      ("영업이익 증가율(%)", growth(op), 1), ("영업이익률(%)", div(op, rev, 100), 1), ("EBITDA", [None] * nA + mod("ebitda"), 0),
                      ("당기순이익", ser(flow, "ni", "ni"), 0), ("지배주주순이익", ni_c, 0), ("지배주주순이익 증가율(%)", growth(ni_c), 1)],
                     "단위 억원(비율 제외). EBITDA는 추정 연도만 싣는다", src),
         "bs": table([cash_row, ("매출채권", ser(end, "ar", None), 0), ("재고자산", ser(end, "inv", None), 0),
                      ("유형자산", ser(end, "ppe", None), 0), ("매입채무", ser(end, "ap", None), 0), ("총차입금", ser(end, "debt", "debt_end"), 0),
                      ("추가 조달 필요(누적)", [None] * nA + [a.get("borrow_end", 0) for a in F.values()], 0),
                      ("순차입금", nd, 0), ("지배주주지분", eq_c, 0), ("비지배지분", ser(end, "nci", None), 0), ("자본총계", ser(end, "equity", None), 0)],
                     "단위 억원, 연말 잔액" + (". 현금성 자산 = 현금및현금성자산 + 단기금융상품 + 유동 당기손익금융자산(순차입금과 같은 기준)" if liq else "")
                     + ". 추정 연도 총차입금은 마지막 확정 분기 잔액에 그 뒤 확정된 자본 사건(있을 때)과 추가 조달 필요를 더한 값"
                     + (". 추가 조달 필요는 추정 현금이 최소 현금(따로 정하지 않으면 0) 아래로 내려가는 몫이며 조달 수단(차입·증자)은 정해지지 않았다"
                        if any(a.get("borrow_end") for a in F.values()) else ""), src),
         "cf": table([("영업활동현금흐름", cfo, 0), ("투자활동현금흐름", ser(flow, "cfi", None), 0), ("재무활동현금흐름", ser(flow, "cff", None), 0),
                      ("설비투자(CAPEX)", capex, 0), ("잉여현금흐름(FCF)", [None if nan(a) or nan(b) else a - b for a, b in zip(cfo, capex)], 0),
                      ("기말 현금성 자산(단기금융상품 포함)" if liq else "기말 현금", cash_row[1], 0)],
                     "단위 억원" + (". 잉여현금흐름 = 영업활동현금흐름 − 설비투자" if any(not nan(x) for x in capex) else ""), src)}
    mk = next((k.split("@")[1] for k in N if k.startswith("price@")), None) or next((k.split("@")[1] for k in N if "F@" in k), None)

    def nv(m, y):
        for k in ((f"{m}_adj.{y}A", f"{m}.{y}A") if y in full else (f"{m}.{y}F", f"{m}.{y}F@{mk}")):
            if k in N:
                return N[k]["v"]
        return None
    r = lambda m: [nv(m, y) for y in ys]  # noqa: E731
    T["ratios"] = table([("EPS(원)", r("eps"), 0), ("BPS(원)", r("bps"), 0), ("ROE(%)", r("roe"), 1), ("ROIC(%)", r("roic"), 1),
                         ("PER(배)", r("per"), 1), ("PBR(배)", r("pbr"), 1), ("EV/EBITDA(배)", r("ev_ebitda"), 1),
                         ("영업이익률(%)", div(op, rev, 100), 1), ("순차입금비율(%)", div(nd, eq_c, 100), 1)],
                        "지배주주 기준. ROIC는 추정 연도만. 확정 연도 PER·PBR은 연말 KRX 시총" + (f", 추정 연도는 {mk} 종가" if mk else "")
                        + ". 순차입금비율 = 순차입금 ÷ 지배주주지분(음수는 순현금)", "자료: DART(확정), KRX, 자체 추정(F)" if F else "자료: DART, KRX", forecast_note(base))
    return T


def forecast_note(base):
    """추정 표(표지 Forecast·부록 ratios) 아래 주 한 줄 — estimate_plan.json의 선택 필드 "forecast_note". 없으면 "".
    모델이 반영하지 못한 기준일 전 공시(전환청구로 늘어난 자본 등)를 독자에게 알릴 때 쓴다(2026-12-12 삼현)."""
    p = Path(base) / "estimate_plan.json"
    note = str(json.loads(p.read_text(encoding="utf-8")).get("forecast_note", "")).strip() if p.exists() else ""
    m = base / "model.json"
    ev = [e for e in json.loads(m.read_text(encoding="utf-8")).get("events", []) if e.get("shares")] if m.exists() else []
    if ev:  # 신주가 생기는 해의 EPS·BPS는 model.py가 연말 주식수로 나눈다(가중평균 아님) — 독자에게 밝힌다
        yrs = "·".join(dict.fromkeys(e["q"][:4] for e in ev))
        note = " ".join(x for x in (note, f"{yrs}년 EPS·BPS는 {'·'.join(e['what'] for e in ev)} 뒤 연말 주식수 기준(가중평균 아님)") if x)
    nf, qf = base / "numbers.json", base / "quarterly.csv"
    if m.exists() and nf.exists() and qf.exists():  # 기준 분기 전에 이미 주식수가 바뀐 해(상장·증자): 그해 EPS도 기준 주식수로 나눈다
        mo, N = json.loads(m.read_text(encoding="utf-8")), json.loads(nf.read_text(encoding="utf-8"))
        y0 = min(mo["annual"], default=None)
        b = N.get(f"bps.{int(y0) - 1}A", {}).get("v") if y0 else None
        q = pd.read_csv(qf).set_index("q")
        c = "equity_ctrl" if "equity_ctrl" in q else "equity"
        e = q[c].get(f"{int(y0) - 1}Q4") if b else None
        if e is not None and pd.notna(e) and mo.get("shares") and abs(mo["shares"] / (e * 1e8 / b) - 1) > 0.005:
            note = " ".join(x for x in (note, f"{y0}년 EPS는 기준일 주식수({mo['shares']:,}주)로 나눈 값 — 전년 말({e * 1e8 / b:,.0f}주)에서 바뀐 주식수의 가중평균이 아니다") if x)
    return note


def cost_tables(mo, plan=None):
    """비용 구조 모델(model.json cost·sens)의 표: 부문 공헌이익(segments_cost), 영업이익 브리지(bridge), 감가상각 구성(da_parts), 민감도(sens).
    2026-12-09 두산테스나 센터장 S1·M4·M6: 부문 이익률을 손으로 정해 감가상각·고정비가 이익에 보이지 않았다.
    plan = model_plan.json. 부문 변동비율(segments.*.var_pct)이 서로 다르면 머리글에 한 비율을 찍지 않고 주에 부문별로 적는다.
    고정비 배분 같은 종목별 설명은 plan cost.note(선택)에서만 온다(2026-12-12 삼현: 주에 다른 종목 부문 이름이 박혀 있었다)."""
    T, c = {}, mo.get("cost")
    pc = (plan or {}).get("cost") or {}
    f0 = lambda x: _num(x, fmt="{:,.0f}")  # noqa: E731
    if c and c.get("seg_annual"):
        sa, ys = c["seg_annual"], list(c["seg_annual"])
        v = c["var_pct"]
        vs = {k: s.get("var_pct", pc.get("var_pct", v)) for k, s in ((plan or {}).get("segments") or {}).items()}
        one = len(set(vs.values())) <= 1
        vh = f"변동비({next(iter(vs.values()), v):g}%)" if one else "변동비"
        L = [f"| 부문(억원) | 연도 | 매출 | {vh} | 고정 현금비 | 감가상각 | 영업이익 | 영업이익률(%) |", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for y in ys:
            for k, d in sa[y]["segments"].items():
                if not d["rev"] and not d["da"]:
                    continue
                lab = "확정 분기 합" if k == "확정" else k
                L.append(f"| {lab} | {y}F | {f0(d['rev'])} | {f0(d['rev'] - d['contrib'])} | {f0(d['fixed'])} | {f0(d['da'])} | {f0(d['op'])} | "
                         + (_num(d["op"] / d["rev"] * 100, fmt="{:.1f}") if d["rev"] else "-") + " |")
            tot = {m: sum(d[m] for d in sa[y]["segments"].values()) for m in ("rev", "contrib", "fixed", "da", "op")}
            L.append(f"| **합계** | {y}F | {f0(tot['rev'])} | {f0(tot['rev'] - tot['contrib'])} | {f0(tot['fixed'])} | {f0(tot['da'])} | {f0(tot['op'])} | "
                     + _num(tot["op"] / tot["rev"] * 100, fmt="{:.1f}") + " |")
        note = ["영업이익 = 매출 − 변동비 − 고정 현금비 − 감가상각", "" if one else "변동비율은 " + ", ".join(f"{k} {x:g}%" for k, x in vs.items()),
                str(pc.get("note", "")).strip().rstrip("."), "확정 분기는 실적, 고정 현금비는 그 실적에서 거꾸로 낸 값"]
        T["segments_cost"] = "\n".join(L + ["", "주: " + ". ".join(x for x in note if x), "자료: DART(확정 분기), 자체 추정"])

        def parts(y):  # 기준 분기에 이미 있던 자산(확정 분기 상각 + 부문 '기존 자산')은 한 줄로
            d = sa[y]["da_parts"]
            old = sum(x for k, x in d.items() if k == "확정 분기" or k.endswith("기존 자산"))
            return {"기존 자산(상각 종료 반영)": old, **{k: x for k, x in d.items() if not (k == "확정 분기" or k.endswith("기존 자산"))}}
        P = {y: parts(y) for y in ys}
        names = list(dict.fromkeys(k for y in ys for k in P[y]))
        L = ["| 감가상각(억원) | " + " | ".join(f"{y}F" for y in ys) + " |", "|---|" + "---:|" * len(ys)]
        L += [f"| {k} | " + " | ".join(f0(P[y].get(k, 0)) for y in ys) + " |" for k in names]
        L += ["| **합계** | " + " | ".join(f0(sum(P[y].values())) for y in ys) + " |"]
        T["da_parts"] = "\n".join(L + ["", "자료: DART 유형자산 변동표(확정 분기·기존 자산), 자체 추정"])
        L = ["| 영업이익 브리지(억원) | " + " | ".join(f"{a}F → {b}F" for a, b in zip(ys, ys[1:])) + " |", "|---|" + "---:|" * (len(ys) - 1)]
        tot = {y: {m: sum(d[m] for d in sa[y]["segments"].values()) for m in ("contrib", "fixed", "op")} for y in ys}
        rows = [("시작 영업이익", lambda a, b: tot[a]["op"]), ("매출 증가 기여(변동비 차감)", lambda a, b: tot[b]["contrib"] - tot[a]["contrib"]),
                ("고정 현금비 증가", lambda a, b: -(tot[b]["fixed"] - tot[a]["fixed"]))]
        rows += [(("기존 자산 상각 감소" if k.startswith("기존 자산") else f"{k} 상각"), (lambda a, b, k=k: -(P[b].get(k, 0) - P[a].get(k, 0)))) for k in names]
        rows += [("끝 영업이익", lambda a, b: tot[b]["op"])]
        for lab, fn in rows:
            L.append(f"| {lab} | " + " | ".join(_num(fn(a, b), fmt="{:+,.0f}" if lab not in ("시작 영업이익", "끝 영업이익") else "{:,.0f}")
                                                for a, b in zip(ys, ys[1:])) + " |")
        T["bridge"] = "\n".join(L + ["", "주: 감가상각 줄의 + 는 상각이 줄어 이익이 늘어난 몫, − 는 상각이 늘어 이익이 줄어든 몫", "자료: 자체 추정(추정 모델)"])
    if mo.get("sens"):
        ys = [y for y in next(iter(mo["sens"]))["delta"] if mo["annual"][y].get("확정분기", 0) == 0]
        L = ["| 변수 | 바꾼 내용 | " + " | ".join(f"{y}F 매출 | {y}F 영업이익 | {y}F 지배순이익" for y in ys) + " |", "|---|---|" + "---:|---:|---:|" * len(ys)]
        for x in mo["sens"]:
            L.append(f"| {x['name']} | {x['what']} | " + " | ".join(
                " | ".join(_num(x["delta"][y].get(m, 0), fmt="{:+,.0f}") for m in ("rev", "op", "ni_ctrl")) for y in ys) + " |")
        base = " · ".join(f"{y}F 영업이익 {f0(mo['annual'][y]['op'])}억원" for y in ys)
        T["sens"] = "\n".join(L + ["", f"주: 기본({base}) 대비 변화. 같은 추정 모델에 한 변수만 바꿔 다시 계산(감가상각·고정 현금비는 매출과 무관하게 그대로)", "자료: 자체 추정"])
    return T


def tables(code):
    """{{table:이름}}에 넣을 표. 코드가 만든 파일만(손으로 옮겨 적지 않는다)."""
    base = DATA / code
    T = {k: (base / f).read_text(encoding="utf-8").strip() for k, f in
         (("peers", "peers.md"), ("estimate", "estimate_tables.md"), ("brokers", "broker_views.md")) if (base / f).exists()}
    q = pd.read_csv(base / "quarterly.csv", index_col=0).tail(8)
    row = lambda lab, col, f: f"| {lab} | " + " | ".join("-" if pd.isna(v) else _num(v, fmt=f) for v in q[col]) + " |"  # noqa: E731
    T["quarterly"] = "\n".join(["| (억원) | " + " | ".join(q.index) + " |", "|---|" + "---:|" * len(q),
                                row("매출", "rev", "{:,.0f}"), row("영업이익", "op", "{:,.0f}"), row("영업이익률(%)", "opm", "{:.1f}"),
                                "", "자료: DART 분기·사업보고서"])
    if "brokers" in T:  # 본문 증권사 시각 절용: broker_views.md의 첫 표만(전체는 부록 {{table:brokers}})
        lines = T["brokers"].splitlines()
        i = next((k for k, ln in enumerate(lines) if ln.startswith("|")), None)
        if i is not None:
            j = next((k for k in range(i, len(lines)) if not lines[k].startswith("|")), len(lines))
            rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines[i:j]]
            keep = [n for n, h in enumerate(rows[0]) if h not in ("어조", "핵심 논리")]  # 긴 서술 열은 부록 전체 표에만
            T["brokers_summary"] = "\n".join("| " + " | ".join(r[n] for n in keep if n < len(r)) + " |" for r in rows)
            logic = [n for n, h in enumerate(rows[0]) if h in ("증권사", "날짜", "의견", "목표가(원)", "핵심 논리")]  # 부록: 숫자는 본문 표, 여기는 논리만(2026-12-09 최종 심사)
            if any(rows[0][n] == "핵심 논리" for n in logic):
                T["brokers_logic"] = "\n".join("| " + " | ".join(r[n] for n in logic if n < len(r)) + " |" for r in rows)
    mj = base / "model.json"
    if mj.exists() and (base / "model_plan.json").exists():
        mo = json.loads(mj.read_text(encoding="utf-8"))
        mq = mo.get("quarters", [])
        if mq:
            by = {r["q"]: r for r in mq}

            def qtab(head, rows, src):  # 분기 표 — 9개 분기를 넘으면 연도 경계에서 나눠 쌓는다(_qchunks)
                L = []
                for ch in _qchunks(list(by)):
                    L += ["| (억원) | " + " | ".join(head(x) for x in ch) + " |", "|---|" + "---:|" * len(ch)]
                    L += [f"| {lab} | " + " | ".join("-" if by[x].get(k) is None else _num(by[x][k], fmt=f) for x in ch) + " |" for lab, k, f in rows]
                    L.append("")
                return "\n".join(L + [src])
            pl = [("매출", "rev", "{:,.0f}"), ("영업이익", "op", "{:,.0f}"), ("영업이익률(%)", "opm", "{:.1f}"), ("지배순이익", "ni_ctrl", "{:,.0f}")]
            extra = [("감가상각", "da", "{:,.0f}")] if "cost" in mo else []
            if any(r.get("borrow") for r in mq):  # 2026-12-09 센터장 S3: 분기 최저 현금이 표에 없었다
                extra += [("분기 말 현금", "cash", "{:,.0f}"), ("추가 차입 잔액", "borrow", "{:,.0f}"), ("추가 차입 없을 때 현금", "cash_pre", "{:,.0f}")]
            T["model"] = qtab(lambda x: x + "F", pl + extra, "자료: 자체 추정(추정 모델, 남은 분기)")
            # 2026-12-09 재심사 M2: 분기 손익은 실적 절 본문에(model_pl), 현금 경로는 부록에(model_cash). 머리는 본문 표기(4Q26F)
            qh = lambda x: f"{x[5]}Q{x[2:4]}F"  # noqa: E731
            T["model_pl"] = qtab(qh, pl + extra[:1], "자료: 자체 추정")
            if extra[1:]:
                T["model_cash"] = qtab(qh, extra[1:], "자료: 자체 추정")
        T.update(cost_tables(mo, json.loads((base / "model_plan.json").read_text(encoding="utf-8"))))
        if (nt := nonop_table(base)):
            T["nonop"] = nt
    if (ft_ := financials_table(base)):
        T["financials"] = ft_  # 2026-12-07 블라인드 패널: 5개년 재무표가 없어 결론을 표로 따라갈 수 없었다
    nj = base / "numbers.json"
    N = json.loads(nj.read_text(encoding="utf-8")) if nj.exists() else {}
    ft = forecast_table(N) if N else None
    if ft:
        T["forecast"] = ft
    if (tt := target_table(base, N)):
        T["target"] = tt
    if (ts := target_sens_table(base, N)):
        T["target_sens"] = ts
    if (mv := market_view(base)) and market_rows(mv):
        T["consensus"], detail = market_tables(mv)
        if detail:
            T["consensus_detail"] = detail
    T.update(irc_tables(base, N))  # 2026-12-08 IR협의회 비교: 부록에 포괄손익·재무상태·현금흐름·투자지표 4표가 없었다
    if (base / "fnguide.json").exists():   # 최근 연간·분기 확정 실적은 FnGuide 값이다(fnguide_first.py)
        T.update({k: T[k].replace("자료: DART", "자료: FnGuide, DART") for k in ("quarterly", "forecast", "financials", "is", "bs", "cf", "ratios") if T.get(k)})
    return T


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    n = build(sys.argv[1])
    print(f"numbers.json {len(n)}개 키")
    import charts  # 수집 때(charts.py) 없던 모델·numbers.json으로 연간 도표를 F 연도까지 다시 그린다
    for p, cap in charts.annual_set(sys.argv[1]):
        print(p.name, cap)

"""자체 추정(종목 공통): 부문 × 동인(수량·단가·가동률) × 가정 → 부문 매출·영업이익 → 시나리오·현금 → 현재가 역산.
결과 표(시나리오 × 배수별 1주당 적정가치 범위, 지금 시총이 가치 연도에 요구하는 이익의 배수 격자)는 부록에 싣는다. 첫 페이지 목표주가는 facts_calc.target_price가 낸다.

    python estimate.py 437730   → data/{코드}/estimates.json, estimate_tables.md, charts/25_scenario.png

입력 data/{코드}/estimate_plan.json (issue_map.md 카드의 증권사 가정을 보고 주 애널리스트가 쓴다. 숫자마다 근거를 note에 적는다)
{"years": ["2027", "2028"], "value_year": "2028", "discount": 0.10, "tax": 0.2,
 "shares_diluted": 33192003, "net_cash": 185,  ← dart_q 순현금(quarterly.csv 최근 분기 −net_debt) + net_cash_adj 합과 같아야 한다
 "segments": {
   "모빌리티": {"rev": {"약세": [750, 750], "기본": [800, 820], "강세": [917, 950]},
               "opm": {"약세": [-10, -8], "기본": [-3, 0], "강세": [3, 5]}, "value": "per"},
   "로봇": {"units": {"액추에이터": {"capa": 500000, "asp_won": 700000}, "모터": {"capa": 1000000, "asp_won": 200000}},
           "util": {"약세": {"액추에이터": [2, 5], "모터": [10, 20]}, ...},     % — 매출 = Σ capa × util × asp
           "opm": {...}, "value": "psr"}},
 "multiples": {"per": {"약세": 8, "기본": 11.2, "강세": 14}, "psr": {"약세": 3.8, "기본": 6.5, "강세": 20.5}},
 "brokers": [{"증권사": "IBK(11/30)", "항목": "2028 로봇 매출", "값": "1,150억원", "가정": "액추 50만×10%×70만원 + 모터 100만×40%×20만원"}],
 "sens": {"rows": "로봇 2028 매출", "row_vals": [500, 1000, 1500, 2500, 3500], "cols": "로봇 PSR", "col_vals": [4, 6.5, 10, 15, 20]},
 "note": {"모빌리티": "근거 …", "로봇": "근거 …"}}
선택 "cash": {"start": 현금+단기금융상품(억), "start_note", "stub_op": 올해 남은 분기 영업이익, "stub_other", "rev0": 올해 매출,
 "capex": {시나리오: [..]}, "da": [..], "wc_pct_rev": 0.1, "repay": {"2028": 억} 또는 {시나리오: {"2028": 억}}, "stub_capex"(올해 남은 CAPEX),
 "stress_repay": {"2027": 억}(점검용 일시 상환), "stress_name"(생략하면 CB·BW 공시가 있으면 '풋 전액 청구 시', 없으면 '차입금 전액 상환 시(만기 미연장)'), "interest": [..]} → 연말현금_억, 추가조달_필요연도
model_plan.json이 있으면 cash는 capex·wc_pct_rev만 있으면 된다(시나리오마다 같은 start·da·interest·dividend는 차이에서 지워진다).
현금 단일 원천: model_plan.json이 있으면 기본 시나리오 연말 현금 = model.py 연말 현금(같은 계산), 약세·강세·스트레스 = 그 값 + 이 계획의 시나리오 차이.
 가치 연도 말 순현금 = net_cash(지금 기준) + 모델 현금 변화(차입은 그대로). net_cash_adj에 손으로 적은 연말 전환(모델 현금 변화와 같은 값)은 빼고 코드가 굴린다.
 model_plan.json bs.events(기준 분기 뒤 확정된 전환·증자 등)가 있으면 net_cash = 최근 분기 순현금 + net_cash_adj 합 + 사건의 순현금 효과(cash − debt 합) — 같은 사건을 net_cash_adj에 또 적지 않는다.
선택 부문·brokers 항목에 "kpi": "변수 id"(또는 목록) → kpi_plan.json 선정 변수와 연결(kpi_check.py가 확인).
비용 구조(model_plan.json "cost"가 있을 때): 시나리오 부문 영업이익 = 시나리오 매출 × (1 − 부문 변동비율) − 기본 모델의 그해 부문 고정 현금비·감가상각
 (opm은 쓰지 않는다 — 양산이 늦어도 장비 상각·인력비는 나간다). 기본 시나리오 매출은 모델 부문 매출과 같아야 한다.
 선택 "cost": {"약세": {"var_pct": 76 또는 {부문: %}, "fixed_pct": 5 또는 {부문: %}}, "강세": {...}} → 그 시나리오만 변동비율을 바꾸고
 고정 현금비를 기본 모델 대비 fixed_pct %만큼 늘린다(감가상각은 그대로). '기본'은 적지 않는다(model_plan 한 곳). 있으면 시나리오 요약 표에 가정 열 2개가 붙는다.
estimate_tables.md 끝에 '부문별 분기 매출과 전분기 대비' 표(model_plan 분기 매출, facts_calc.seg_q_table)가 붙는다 — '회복' 서술을 분기 숫자와 대조.
현재가 역산: 필요 EV(value_year) = 지금 시총(facts_calc.mcap = 종가 × 상장주식수, numbers.json mcap@와 같다; 희석 시총은 '시총_희석_억'에 따로) ×(1+discount)^(value_year−올해) − value_year 말 순현금.
 배수는 최근 4분기 실적 기준이다 — value_year 말에는 그해 이익이 이미 끝난 실적이라, 예상 이익 기준 배수를 넣으면 한 해 더 할인된다.
 value "per" 부문은 EV/세후영업이익(EV/NOPAT) 배수(PER이 아니다 — 순차입금을 빼기 전 EV에 곱한다)로 필요 세후영업이익·영업이익·시나리오 매출별 필요 영업이익률을,
 "psr" 부문은 EV/매출 배수로 필요 매출을 낸다(다른 방식 부문은 기본 시나리오·기본 배수 값을 빼고). 배수 격자 = multiples의 값들.
"""
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data"
SC = ["약세", "기본", "강세"]


def seg_rev(seg, sc, years):
    if "rev" in seg:
        return [float(v) for v in seg["rev"][sc]]
    return [sum(u["capa"] * seg["util"][sc][name][i] / 100 * u["asp_won"] for name, u in seg["units"].items()) / 1e8
            for i in range(len(years))]


def cash_path(p, sc, repay=None, op=None, gap=False):
    """연말 현금(억원) 리스트. 필수 키: start, da, interest, dividend, capex[시나리오], wc_pct_rev — 정말 0이면 0이라고 적는다(빠뜨린 값을 0으로 보면 현금이 부풀려진다). 선택: stub_*, repay. 시작 = 현금+단기금융상품(순현금 아님) + 올해 남은 분기 영업이익·기타(stub).
    연간 = 직전 + 영업이익×(1−세율, 적자면 세금 0) + 감가 − CAPEX − 매출증가×wc_pct_rev − 상환 − 이자."""
    c, years = dict(p["cash"]), p["years"]
    if gap:   # 추정 모델이 있으면 '시나리오 − 기본'만 쓴다. 시나리오마다 같은 항목은 서로 지워지니 없어도 된다
        zero = [0] * len(years)
        c = {"start": 0, "da": zero, "interest": zero, "dividend": zero, "rev0": 0, **{k: v for k, v in c.items() if v is not None}}
    if miss := [k for k in ("start", "da", "interest", "dividend", "wc_pct_rev") if c.get(k) is None] + ([] if sc in c.get("capex", {}) else [f"capex.{sc}"]):
        raise SystemExit(f"[중단] estimate_plan cash에 {', '.join(miss)}가 없다 — 0이면 0으로 적고, 모르면 공시에서 확인한다")
    segs = p["segments"].values()
    rev = [sum(seg_rev(s, sc, years)[i] for s in segs) for i in range(len(years))]
    if op is None:
        op = [sum(seg_rev(s, sc, years)[i] * s["opm"][sc][i] / 100 for s in segs) for i in range(len(years))]
    cash = c["start"] + c.get("stub_op", 0) + c.get("stub_other", 0) - c.get("stub_capex", 0)
    rp = c.get("repay", {}) if repay is None else repay
    rp = rp.get(sc, {}) if rp and isinstance(next(iter(rp.values())), dict) else rp
    prev, path = c.get("rev0", rev[0]), []
    for i, y in enumerate(years):
        tax = p.get("tax", 0.2) if op[i] > 0 else 0
        cash += (op[i] * (1 - tax) + c["da"][i] - c["capex"][sc][i] - (rev[i] - prev) * c["wc_pct_rev"]
                 - rp.get(y, 0) - c["interest"][i] - c["dividend"][i])
        prev = rev[i]
        path.append(round(cash, 1))
    return path


def funding_year(p, path):
    return next((y for y, v in zip(p["years"], path) if v < 0), None)


AXIS_FMT = {"mult": "{:g}배", "rev": "{:,.0f}억", "opm": "{:g}%", "psr_rev_total": "{:,.0f}억"}


def _axis(a, default):
    return a if isinstance(a, dict) else default


def sens_grid(p, s, disc, k):
    """[run()은 더 쓰지 않는다 — 주당가치 격자는 목표주가 성격. 지울 때 tests/test_estimate_sens.py도 함께]
    민감도 격자(기본 시나리오). 축 지정 row_axis/col_axis (없으면 예전 방식: 행=PSR 부문 value_year 매출 합, 열=PSR 배수):
    {"kind":"mult","type":"per"|"psr","segs":[부문..생략=그 방식 전부]} 배수 / {"kind":"rev","seg":이름} value_year 매출(억) / {"kind":"opm","seg":이름} value_year 영업이익률(%) /
    {"kind":"psr_rev_total"} PSR 부문 매출 합(예전 행)."""
    ra = _axis(s.get("row_axis"), {"kind": "psr_rev_total"})
    ca = _axis(s.get("col_axis"), {"kind": "mult", "type": "psr"})
    tax, mu = p.get("tax", 0.2), p["multiples"]

    def value(ov):
        ev, psr_total = 0.0, ov.get("psr_rev_total")
        done_psr = False
        for n, seg in p["segments"].items():
            t = seg["value"]
            m = ov.get("mult", {}).get(n, mu[t]["기본"])
            if t == "psr" and psr_total is not None:
                if not done_psr:
                    ev += psr_total * m
                    done_psr = True
                continue
            rev = ov.get("rev", {}).get(n, seg_rev(seg, "기본", p["years"])[k])
            opm = ov.get("opm", {}).get(n, seg["opm"]["기본"][k])
            ev += rev * m if t == "psr" else max(rev * opm / 100, 0) * (1 - tax) * m
        return round(((ev + p["net_cash"]) / disc) * 1e8 / p["shares_diluted"], -2)

    def ov(a, v):
        kind = a["kind"]
        if kind == "mult":
            segs = a.get("segs") or [n for n, g in p["segments"].items() if g["value"] == a["type"]]
            return {"mult": {n: v for n in segs}}
        if kind == "psr_rev_total":
            return {"psr_rev_total": v}
        return {kind: {a["seg"]: v}}

    def merge(x, y):
        return {key: ({**x.get(key, {}), **y.get(key, {})} if isinstance(x.get(key, y.get(key)), dict) else x.get(key, y.get(key)))
                for key in {*x, *y}}

    lab = lambda a, v: AXIS_FMT[a["kind"]].format(v)
    grid = {lab(ca, c): {lab(ra, r): value(merge(ov(ra, r), ov(ca, c))) for r in s["row_vals"]} for c in s["col_vals"]}
    return {"행": s.get("rows", ""), "열": s.get("cols", ""), "주당가치_원": grid}


SHORT = {"per": "EV/NOPAT", "psr": "EV/매출"}
VALUE_NAME = {"per": "EV/세후영업이익(EV/NOPAT)", "psr": "EV/매출"}


def model_run(code, base, years):
    """model_plan.json이 있으면 model.py 계산 그대로(파일을 쓰지 않는다) — 현금 경로를 두 벌로 두지 않는다. 연도가 모자라면 None."""
    mp = base / "model_plan.json"
    if not mp.exists() or not (base / "quarterly.csv").exists():
        return None
    import model
    mp_ = json.loads(mp.read_text(encoding="utf-8"))
    o = model.run(code, {k: v for k, v in mp_.items() if k != "sens"})   # 모델이 멈추면 그 이유로 멈춘다 — 따로 계산하면 엉뚱한 칸(cash의 이자·배당)을 채우라고 한다
    o["plan"] = mp_
    if any(y not in o["annual"] for y in years):
        print(f"[경고] 모델 연도 {list(o['annual'])}에 추정 연도 {years}가 다 없다 — 현금은 이 계획으로 따로 계산한다")
        return None
    return o


def model_annual(code, base, years):
    o = model_run(code, base, years)
    return o["annual"] if o else None


def sc_cost(p, mp, sc, name):
    """시나리오의 부문 비용 가정 (변동비율 %, 고정 현금비 기본 대비 증감 %). estimate_plan "cost"[시나리오]가 없으면 기본 모델 값·0."""
    c = (p.get("cost") or {}).get(sc) or {}
    pick = lambda x, d: x.get(name, d) if isinstance(x, dict) else d if x is None else x  # noqa: E731  공통 값 또는 {부문: 값}
    return pick(c.get("var_pct"), mp["segments"][name].get("var_pct", mp["cost"]["var_pct"])), pick(c.get("fixed_pct"), 0)


def cost_ops(p, mo, sc, years):
    """비용 구조 모델이 있으면 부문 영업이익 = 매출 × (1 − 변동비율) − 기본 모델 고정비 × (1 + 증감률) − 감가상각. 없으면 None."""
    if not mo or "cost" not in mo:
        if p.get("cost"):
            raise SystemExit("[중단] estimate_plan cost(시나리오 비용 가정)는 model_plan이 cost 방식일 때만 — 이익률 방식은 부문 opm을 시나리오별로 적는다")
        return None
    if "기본" in (p.get("cost") or {}):
        raise SystemExit("[중단] estimate_plan cost에 '기본'을 적지 않는다 — 기본 시나리오 비용은 model_plan(추정 모델) 한 곳에서만")
    sa, mp = mo["cost"]["seg_annual"], mo["plan"]
    out = {}
    for name, seg in p["segments"].items():
        if name not in mp["segments"]:
            raise SystemExit(f"[중단] estimate_plan 부문 {name}이 model_plan에 없다 — 비용 구조는 같은 부문 이름으로")
        v, g = sc_cost(p, mp, sc, name)
        rev = seg_rev(seg, sc, years)
        m = [sa[y]["segments"][name] for y in years]
        if sc == "기본" and any(abs(r - x["rev"]) > 1 for r, x in zip(rev, m)):
            raise SystemExit(f"[중단] {name} 기본 매출 {rev} ≠ 모델 {[x['rev'] for x in m]}")
        out[name] = [r * (1 - v / 100) - x["fixed"] * (1 + g / 100) - x["da"] for r, x in zip(rev, m)]
    return out


def stress_name(base, p):
    fd = base / "filings_detail.json"
    cb = fd.exists() and any(r.get("kind") in ("CB", "BW") for r in json.loads(fd.read_text(encoding="utf-8")))
    name = p["cash"].get("stress_name") or ("풋 전액 청구 시" if cb else "차입금 전액 상환 시(만기 미연장)")
    if "풋" in name and not cb:
        raise SystemExit(f"[중단] stress_name '{name}' — CB·BW 공시가 없는데 풋 이름을 쓴다. 실제 조건(차입 미연장·전액 상환 등)으로")
    return name


def reverse(p, out, mcap, disc, nc, vy, k):
    """현재가 역산: 지금 시총을 정당화하는 value_year 이익(배수별)."""
    need, tax, mu, segs = mcap * disc - nc, p.get("tax", 0.2), p["multiples"], p["segments"]

    def base_value(seg):
        r = seg_rev(seg, "기본", p["years"])[k]
        return r * mu["psr"]["기본"] if seg["value"] == "psr" else max(r * seg["opm"]["기본"][k] / 100, 0) * (1 - tax) * mu["per"]["기본"]
    grid = {}
    for t in dict.fromkeys(s["value"] for s in segs.values()):
        own = [n for n, s in segs.items() if s["value"] == t]
        ev_t = need - sum(base_value(s) for s in segs.values() if s["value"] != t)
        rev = {sc: sum(out["시나리오"][sc]["부문"][n]["매출"][k] for n in own) for sc in SC}
        rows = []
        for m in sorted(set(mu[t].values())):
            if t == "psr":
                rows.append({"배수": m, "필요 매출_억": round(ev_t / m, 1)})
                continue
            opx = ev_t / m / (1 - tax)
            rows.append({"배수": m, "필요 세후영업이익_억": round(ev_t / m, 1), "필요 영업이익_억": round(opx, 1),
                         "필요 영업이익률_%": {sc: round(opx / rev[sc] * 100, 1) if rev[sc] else None for sc in SC}})
        grid[t] = {"배수 이름": VALUE_NAME[t], "부문": own, "시나리오 매출_억": rev, "행": rows}
    return {"시총_억": round(mcap, 1), "가치연도": vy, "할인_배": round(disc, 4), "할인율": p.get("discount", 0.1),
            "가치연도말 순현금_억": round(nc, 1), "필요 EV_억": round(need, 1), "격자": grid}


def fair_value(p, out, close, mcap, disc, nc, k):
    """시나리오 × 배수별 1주당 적정가치(원) — reverse()의 반대 방향, 같은 세율·할인·순현금·주식 수. 이익·매출이 없으면 None."""
    tax, mu, segs = p.get("tax", 0.2), p["multiples"], p["segments"]
    cash = {sc: (out["시나리오"][sc].get("연말현금_억") or [0] * (k + 1))[k] for sc in SC}
    res = {}
    for sc in SC:
        d, res[sc] = out["시나리오"][sc]["부문"], {}
        rev = sum(d[n]["매출"][k] for n, s in segs.items() if s["value"] == "psr")
        op = max(sum(d[n]["영업이익"][k] for n, s in segs.items() if s["value"] != "psr"), 0)
        for m in SC:
            ev = (rev * mu["psr"][m] if rev else 0) + (op * (1 - tax) * mu["per"][m] if op else 0)
            v = (ev + nc + cash[sc] - cash["기본"]) / disc  # 시나리오 현금 차이를 순현금에 반영
            res[sc][m] = round(close * v / mcap, -2) if ev and v > 0 else None
    return res


def run(code):
    base = DATA / code
    p = json.loads((base / "estimate_plan.json").read_text(encoding="utf-8"))
    tech = json.loads((base / "tech.json").read_text(encoding="utf-8"))
    years, vy = p["years"], p["value_year"]
    if miss := {s["value"] for s in p["segments"].values()} - set(p["multiples"]):
        raise SystemExit(f"[중단] estimate_plan multiples에 {', '.join(sorted(miss))} 배수(약세·기본·강세)가 없다 — 부문 value와 같은 이름으로 적는다")
    qf = base / "quarterly.csv"
    adj, last = p.get("net_cash_adj", {}), None  # {"상각후원가·장기 금융자산 포함": 331.5, "3공장 잔금": -623} — 정의 밖 조정은 이름 붙여 적는다
    mpf = base / "model_plan.json"  # 기준 분기 뒤 확정된 자본 사건(model_plan bs.events)의 순현금 효과 = 현금 증감 − 차입 증감. net_cash_adj에 또 적지 않는다
    evs = (json.loads(mpf.read_text(encoding="utf-8")).get("bs") or {}).get("events") or [] if mpf.exists() else []
    ev_net = sum(e.get("cash", 0) - e.get("debt", 0) for e in evs)
    if qf.exists():  # 순현금은 dart_q 정의(현금+단기금융 − 차입금·사채) 하나만 — 손으로 적은 값이 다르면 멈춘다
        q = pd.read_csv(qf, index_col=0)
        nd = q.net_debt.dropna() if "net_debt" in q else pd.Series(dtype=float)
        if len(q) and (not len(nd) or nd.index[-1] != q.index[-1]):   # 옛 분기 순현금을 조용히 쓰지 않는다
            raise SystemExit(f"[중단] quarterly.csv {q.index[-1]} 순차입금이 빈칸이다 — 주석 '차입금'에서 확인한 값을 data/{code}/fill.json에 적고 fnguide_first.py를 다시 돌린다(형식은 그 파일 상단)")
        if len(nd) and abs(p["net_cash"] - (-nd.iloc[-1] + sum(adj.values()) + ev_net)) > 1:
            raise SystemExit(f"[중단] estimate_plan net_cash {p['net_cash']} ≠ quarterly.csv {nd.index[-1]} 순현금 {-nd.iloc[-1]:,.1f}억"
                             f" + net_cash_adj 합 {sum(adj.values()):,.1f}억" + (f" + model_plan bs.events 순현금 효과 {ev_net:,.1f}억" if evs else "")
                             + " — 조정은 net_cash_adj에 항목별로 적는다(bs.events에 넣은 사건은 net_cash_adj에 또 적지 않는다)")
        last = q.loc[nd.index[-1]] if len(nd) else None
        nci = q.nci.dropna() if "nci" in q else pd.Series(dtype=float)
        cap = tech["종가"] * tech["상장주식수"] / 1e8 if tech.get("상장주식수") else 0
        if len(nci) and cap and nci.iloc[-1] > 0.05 * cap and not any("비지배" in k or "다른 주주" in k for k in adj):
            print(f"[경고] 비지배지분 {nci.iloc[-1]:,.0f}억원이 시가총액의 {nci.iloc[-1] / cap:.0%}인데 net_cash_adj에 '비지배' 항목이 없다 — "
                  "연결 영업이익에는 자회사 다른 주주 몫이 들어 있어 적정가치가 부풀려진다. 상장 자회사는 시가총액 × 다른 주주 지분율, 비상장은 장부금액을 음수로 적는다")
    mo = model_run(code, base, years)
    ma = mo["annual"] if mo else None
    k = years.index(vy)
    n_yr = int(vy) - date.fromisoformat(tech["기준일"]).year
    disc = (1 + p.get("discount", 0.1)) ** n_yr
    out = {"기준일": tech["기준일"], "종가": tech["종가"], "가정": p.get("note", {}), "시나리오": {}}
    ops = {sc: cost_ops(p, mo, sc, years) for sc in SC}
    if ops["기본"]:
        out["비용구조"] = ("매출 × (1 − 변동비율) − 고정 현금비 − 감가상각(변동비율·고정 현금비는 시나리오 요약 표의 가정, 감가상각은 기본 모델과 같다)" if p.get("cost")
                       else "매출 × (1 − 변동비율) − 고정 현금비 − 감가상각(기본 모델과 같은 비용, 시나리오는 매출만 다르다)")
    for sc in SC:
        segs = {}
        for name, seg in p["segments"].items():
            rev = seg_rev(seg, sc, years)
            op = ops[sc][name] if ops[sc] else [r * m / 100 for r, m in zip(rev, seg["opm"][sc])]
            segs[name] = {"매출": [round(x) for x in rev], "영업이익": [round(x) for x in op]}
        tot_rev = [sum(segs[n]["매출"][i] for n in segs) for i in range(len(years))]
        tot_op = [sum(segs[n]["영업이익"][i] for n in segs) for i in range(len(years))]
        out["시나리오"][sc] = {"부문": segs, "매출": tot_rev, "영업이익": tot_op,
                            "영업이익률_%": [round(o / r * 100, 1) if r else None for o, r in zip(tot_op, tot_rev)]}
        if p.get("cost"):  # 선택: 시나리오별 비용 가정(요약 표에 열로 보인다)
            vg = {n: sc_cost(p, mo["plan"], sc, n) for n in p["segments"]}
            out["시나리오"][sc]["비용가정"] = {"변동비율_%": {n: x[0] for n, x in vg.items()}, "고정비_증감_%": {n: x[1] for n, x in vg.items()}}
    if not p.get("cash") and len({tuple(out["시나리오"][sc]["영업이익"]) for sc in SC}) > 1:
        print("[경고] estimate_plan에 cash가 없어 약세·강세 적정가치에도 기본 순현금이 그대로 들어간다 — 시나리오마다 이익이 다르면 "
              "cash(start·capex 등)를 적어 시나리오별 연말 현금을 굴린다")
    if p.get("cash"):
        sop = {sc: [sum(out["시나리오"][sc]["부문"][n]["영업이익"][i] for n in p["segments"]) for i in range(len(years))] if ops[sc] else None
               for sc in SC}
        own_base = cash_path(p, "기본", op=sop["기본"], gap=bool(ma))
        mc = [ma[y]["cash_end"] for y in years] if ma else None
        shift = (lambda path: [round(m + v - b, 1) for m, v, b in zip(mc, path, own_base)]) if mc else (lambda path: path)  # noqa: E731
        out["현금_출처"] = ("기본 = 추정 모델 연말 현금(단기금융상품 포함 기준이면 그 값), 약세·강세·점검 = 기본 + 이 계획의 시나리오 차이" if mc
                         else "이 계획(estimate_plan.json cash)으로 계산")
        if ma and any(ma[y].get("borrow_end") for y in years) or (mo and any(r.get("borrow") for r in mo["quarters"])):
            qs = mo["quarters"]
            lo = min(qs, key=lambda r: r["cash_pre"])
            out["기본_차입"] = {"분기_최저현금_차입전_억": round(lo["cash_pre"], 1), "분기": lo["q"],
                             "최대_차입_억": round(max(r["borrow"] for r in qs), 1),
                             "연말_차입_억": {y: round(ma[y].get("borrow_end", 0), 1) for y in years},
                             "최소현금_억": (mo["plan"].get("bs") or {}).get("min_cash") or 0}
        for sc in SC:
            path = shift(cash_path(p, sc, op=sop[sc], gap=bool(ma)))
            out["시나리오"][sc]["연말현금_억"] = path
            out["시나리오"][sc]["추가조달_필요연도"] = funding_year(p, path)
        if p["cash"].get("stress_repay"):
            sp = shift(cash_path(p, "기본", p["cash"]["stress_repay"], op=sop["기본"], gap=bool(ma)))
            out["스트레스_기본"] = {"이름": stress_name(base, p), "연말현금_억": sp, "추가조달_필요연도": funding_year(p, sp)}
    nc, nc_src = p["net_cash"], "estimate_plan net_cash"
    if ma and last is not None and ma[vy].get("net_debt_end") is not None:
        # 모델 순차입금 변화(현금 증감 − 추가 차입 − bs.events 차입 증감)에서 사건 몫을 뺀 것 = 모델 현금 변화. 사건 몫은 net_cash에 이미 들어 있다
        delta = float(last["net_debt"]) - ma[vy]["net_debt_end"] - ev_net
        manual = {n: v for n, v in adj.items() if abs(v - delta) <= 1}  # 연말 전환을 손으로 적은 조정 — 코드가 굴리므로 빼야 두 번 안 더한다
        nc = p["net_cash"] - sum(manual.values()) + delta
        nc_src = (f"{last.name} 순현금 {p['net_cash'] - sum(manual.values()):,.1f}억" + (f"(그 뒤 자본 사건 {ev_net:+,.1f}억 포함)" if evs else "")
                  + f" + 모델 현금 변화 {delta:+,.1f}억"
                  + (f"(추가 차입 {ma[vy]['borrow_end']:,.1f}억 반영)" if ma[vy].get("borrow_end") else "(차입 그대로)"))
    from facts_calc import mcap as mcap_of  # 시총 단일 정의(상장주식수) — numbers.json mcap@·valuation과 같은 값
    mcap = mcap_of(tech)
    if mcap is None:
        raise SystemExit("[중단] tech.json에 상장주식수가 없다 — market_data.py를 다시 돌린다")
    out["현재가_역산"] = {**reverse(p, out, mcap, disc, nc, vy, k), "할인_연수": n_yr, "순현금_출처": nc_src,
                      "시총_희석_억": round(tech["종가"] * p["shares_diluted"] / 1e8, 1)}  # 참고용 — 역산에는 쓰지 않는다
    out["적정가치_범위"] = fair_value(p, out, tech["종가"], mcap, disc, nc, k)
    if (v := out["적정가치_범위"]["기본"]["기본"]) and abs(v / tech["종가"] - 1) < 0.03:
        print(f"[경고] estimate_plan multiples: 기본 실적 × 기본 배수 = {v:,.0f}원이 현재가 {tech['종가']:,.0f}원과 거의 같다 — 지금 주가에서 나온 배수면 결과가 현재가로 되돌아온다. 배수의 출처를 note에 적는다")
    (base / "estimates.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    tables(base, p, out, years)
    plot(base, out, years)
    return out


def tables(base, p, out, years):
    L = ["### 부문별 추정(억원)", "", "| 부문 | 시나리오 | " + " | ".join(f"{y} 매출 | {y} 영업이익" for y in years) + " |",
         "|---|---|" + "---|---|" * len(years)]
    for name in p["segments"]:
        for sc in SC:
            d = out["시나리오"][sc]["부문"][name]
            L.append(f"| {name} | {sc} | " + " | ".join(f"{d['매출'][i]:,} | {d['영업이익'][i]:,}" for i in range(len(years))) + " |")
    costs = "비용가정" in out["시나리오"]["기본"]  # estimate_plan "cost"가 있을 때만 가정 열을 더한다

    def one(d, f, same=None):  # 부문 값이 모두 같으면 한 값, 다르면 '부문 값'을 이어 적는다
        v = list(d.values())
        return (same if same and not any(v) else f(v[0])) if len(set(v)) == 1 else "·".join(f"{n} {f(x)}" for n, x in d.items())
    L +=["", "### 시나리오 요약", "", "| 시나리오 | " + " | ".join(f"{y} 매출" for y in years) + f" | {years[-1]} 영업이익 | {years[-1]} 영업이익률 |"
          + (" 변동비율 | 고정 현금비(기본 대비) |" if costs else ""), "|---|" + "---|" * (len(years) + 2 + 2 * costs)]
    for sc in SC:
        d = out["시나리오"][sc]
        L.append(f"| {sc} | " + " | ".join(f"{v:,}억원" for v in d["매출"]) +
                 f" | {d['영업이익'][-1]:,}억원 | {d['영업이익률_%'][-1]}% |"
                 + (f" {one(d['비용가정']['변동비율_%'], '{:g}%'.format)} | {one(d['비용가정']['고정비_증감_%'], '{:+g}%'.format, '기본과 같음')} |" if costs else ""))
    if p.get("cash"):
        L += ["", "### 현금 추정(연말 기준 현금, 억원, 가정에 따른 계산)", "",
              "| 시나리오 | " + " | ".join(f"{y}말" for y in years) + " | 추가 조달 필요 연도 |", "|---|" + "---|" * (len(years) + 1)]
        for sc in SC:
            d = out["시나리오"][sc]
            L.append(f"| {sc} | " + " | ".join(f"{v:,.0f}" for v in d["연말현금_억"]) + f" | {d['추가조달_필요연도'] or '없음'} |")
        if out.get("스트레스_기본"):
            d = out["스트레스_기본"]
            L.append(f"| {d['이름']}(기본) | " + " | ".join(f"{v:,.0f}" for v in d["연말현금_억"]) + f" | {d['추가조달_필요연도'] or '없음'} |")
        L += ["", f"현금: {out['현금_출처']}." + (f" 시작값: {p['cash']['start_note']}" if p["cash"].get("start_note") else "")]
        if (bb := out.get("기본_차입")):
            L += ["", f"기본 시나리오도 추가 차입이 없으면 분기 말 현금이 {bb['분기']} {bb['분기_최저현금_차입전_억']:,.0f}억원까지 내려가, 분기 말 현금 "
                  f"{bb['최소현금_억']:,.0f}억원을 지키려면 최대 {bb['최대_차입_억']:,.0f}억원의 추가 차입이 필요하다(연말 잔액 "
                  + ", ".join(f"{y}년 {v:,.0f}억원" for y, v in bb["연말_차입_억"].items()) + "). 표의 연말 현금은 이 차입을 넣은 값이다."]
    r = out["현재가_역산"]
    L += ["", f"### 현재가 역산({r['가치연도']}년 기준)", "",
          f"지금 시총 {r['시총_억']:,.0f}억원은 {r['가치연도']}년 말 EV {r['필요 EV_억']:,.0f}억원에 해당한다"
          f"(할인율 {r['할인율'] * 100:g}%로 {r['할인_연수']}년 할인, {r['가치연도']}년 말 순현금 {r['가치연도말 순현금_억']:,.0f}억원 반영 — 음수는 순차입금)."]
    for g in r["격자"].values():
        sc_rev = g["시나리오 매출_억"]
        if "필요 영업이익_억" in g["행"][0]:
            L += ["", f"| {g['배수 이름']} | 필요 세후영업이익 | 필요 영업이익 | " + " | ".join(f"{sc} 매출 {sc_rev[sc]:,}억원일 때 필요 영업이익률" for sc in SC) + " |",
                  "|---|---|---|" + "---|" * len(SC)]
            L += [f"| {x['배수']:g}배 | {x['필요 세후영업이익_억']:,.1f}억원 | {x['필요 영업이익_억']:,.1f}억원 | "
                  + " | ".join("-" if x["필요 영업이익률_%"][sc] is None else f"{x['필요 영업이익률_%'][sc]:.1f}%" for sc in SC) + " |" for x in g["행"]]
        else:
            L += ["", f"| {g['배수 이름']} | 필요 매출 |", "|---|---|"] + [f"| {x['배수']:g}배 | {x['필요 매출_억']:,.1f}억원 |" for x in g["행"]]
    mu, f, kinds = p["multiples"], out["적정가치_범위"], list(r["격자"])
    L += ["", f"### 시나리오별 1주당 적정가치 범위({r['가치연도']}년 기준, 자체 추정)", "",
          "| 시나리오 | " + " | ".join(f"{m} 배수(" + "·".join(f"{SHORT[t]} {mu[t][m]:g}배" for t in kinds) + ")" for m in SC) + " |",
          "|---|" + "---|" * len(SC)]
    L += [f"| {sc} | " + " | ".join("산정 불가" if f[sc][m] is None else f"{f[sc][m]:,.0f}원" for m in SC) + " |" for sc in SC]
    L += ["", f"기준일 종가는 {out['종가']:,}원이다. 시나리오의 {r['가치연도']}년 실적에 배수를 곱하고 순현금을 더한 값이고"
          + (f", 할인율 {r['할인율'] * 100:g}%로 {r['할인_연수']}년 할인했다" if r["할인율"] else ", 미래 가치를 현재로 할인하지 않았다") + "(현재가 역산과 같은 가정). 가정에 따른 계산 범위이며 목표주가가 아니다. '산정 불가'는 이익이 없거나 순차입금이 더 큰 경우다."]
    if p.get("brokers"):
        L += ["", "### 증권사 가정 비교", "", "| 증권사 | 항목 | 값 | 가정 |", "|---|---|---|---|"]
        L += [f"| {b['증권사']} | {b['항목']} | {b['값']} | {b['가정']} |" for b in p["brokers"]]
    if (base / "model_plan.json").exists():  # 검수자가 '회복' 같은 서술을 분기 숫자와 대조한다(2026-12-12 삼현 외부 검토 2차)
        from facts_calc import seg_q_table
        mp = json.loads((base / "model_plan.json").read_text(encoding="utf-8"))
        q = pd.read_csv(base / "quarterly.csv", index_col=0) if (base / "quarterly.csv").exists() else None
        L += ["", "### 부문별 분기 매출과 전분기 대비", "",
              seg_q_table(mp, q.rev.get(mp["base_q"]) if q is not None and "rev" in q else None)]
    (base / "estimate_tables.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def plot(base, out, years):
    from charts import chart, BY
    x = [f"{y}F {sc}" for y in years for sc in SC]   # 본문·표와 같은 F 표기
    names = list(out["시나리오"]["기본"]["부문"])
    bars = [(n, pd.Series([out["시나리오"][sc]["부문"][n]["매출"][i] for i in range(len(years)) for sc in SC], index=x, dtype=float))
            for n in names]
    opm = pd.Series([out["시나리오"][sc]["영업이익률_%"][i] for i in range(len(years)) for sc in SC], index=x, dtype=float)
    chart(x=x, bars=bars, lines=[("영업이익률", opm)], stacked=True, unit="(억원)", size="full",
          src=f"자료: {BY} 추정(가정은 본문 표)", path=base / "charts" / "25_scenario.png")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    r = run(sys.argv[1])
    for sc in SC:
        d = r["시나리오"][sc]
        print(sc, "매출", d["매출"], "OPM", d["영업이익률_%"], "연말현금", d.get("연말현금_억"))
    v = r["현재가_역산"]
    print(f"현재가 역산: 시총 {v['시총_억']}억 → {v['가치연도']} 필요 EV {v['필요 EV_억']}억(순현금 {v['가치연도말 순현금_억']}억: {v['순현금_출처']})")
    for g in v["격자"].values():
        for x in g["행"]:
            print(f"  {g['배수 이름']} {x['배수']:g}배:", {k: x[k] for k in x if k != "배수"})

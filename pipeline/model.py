"""실적 추정 모델(회계 뼈대): 분기 부문 매출·이익률 → 연간 합산 → 영업외·지분법·세금·비지배 → 지배순이익 → EPS·BPS → 자본·현금.

    python model.py 062040   → data/{코드}/model.json (+ numbers.json에 F 키 합침은 facts_calc가 한다)

판단(부문·드라이버·가정과 이유)은 작성 애널리스트가 data/{코드}/model_plan.json에 쓰고, 계산·일관성은 이 코드가 한다.
{"base_q": "2026Q3",                       ← 마지막 확정 분기(quarterly.csv에 있어야 함)
 "quarters": ["2026Q4", "2027Q1", …],      ← 추정 분기(연도 단위로 끝까지 채운다 — 연간 = 분기 합)
 "segments": {"변압기": {"rev": [..분기별 억원..], "opm": [..%..], "driver": "수주잔고 이월", "why": "근거 …"}},
 "nonop": [..분기별 억원: 이자·외환 등 지분법 외 영업외..],
 "equity_method": {"관계사": {"ni": [..관계사 순이익..], "share": 0.3}},   ← 지분법이익 = 관계사 순이익 × 지분율(선택)
 "tax_rate": 0.22, "minority_share": 0.0,  ← 비지배 몫(순이익 대비)
 "shares": 31109697, "shares_basis": "발행 − 자사주 + 미행사 스톡옵션",   ← 생략하면 tech.json 상장주식수. 0.5% 넘게 다르면 shares_basis 필수
 "dividend": {"2027": 521},                ← 연도별 지급 배당(억원)
 "bs": {"da_q": 60 또는 [분기별], "capex_q": [..], "nwc_days": 90, "nwc0": 1984(기준 분기 순운전자본 억원 — quarterly.csv nwc가 빈칸일 때 주석 매입채무로 계산해 넣는다),   ← 분기 감가상각·CAPEX, 순운전자본 = 매출 × 일수/365
        "da_hist": {"2026": 43.2}},        ← 선택: 추정 연도 안 확정 분기의 감가상각 합(없으면 그해 EBITDA를 내지 않는다)
 "one_offs": [{"q": "2026Q1", "op": 26.1, "what": "재고평가 환입", "src": "[D18]"}]}  ← 선택: 영업이익에 든 일회성(이익 +, 손실 −)
선택 비용 구조(2026-12-09 두산테스나 센터장 S1: 부문 이익률을 손으로 정하면 감가상각이 영업이익과 따로 논다):
 "cost": {"var_pct": 8.3, "why": "회귀 근거"} 가 있으면 부문 opm 대신
   부문 영업이익(공헌이익) = 매출 × (1 − var_pct) − fixed_q(분기 고정 현금비) − 감가상각.
   부문 감가상각 = da_q(기존 자산, 분기 목록) + assets[{"name","amount","start":"2027Q2","first":0.67,"life_y":5}](정액, 첫 분기 비율 first).
   부문 var_pct로 부문별 변동비율을 바꿀 수 있다. cost.note(선택) = 부문 비용표({{table:segments_cost}}) 아래 주에 넣을 한 문장(고정비 배분 방식 등). bs.da_q는 부문 감가상각 합으로 채운다(따로 적으면 같아야 한다).
   bs.da_hist[연도](확정 분기 감가상각)가 있으면 확정 분기도 같은 식으로 나눠(고정비 = 공헌이익 − 영업이익 − 감가상각) 연간 부문표·브리지를 낸다.
 "bs": {"min_cash": 300, "borrow_rate": 0.04} → 분기 말 현금이 min_cash 아래면 그만큼 차입(이자 = 기초 차입 × rate/4, 세전에서 뺀다), 남으면 상환.
   min_cash를 안 적으면 0 — 추정 현금은 음수로 두지 않고 모자란 몫을 '추가 조달 필요'(borrow, 총차입금에 더함)로 넘긴다(2026-12-12 삼현).
현금 기준: 시작 현금 = base_q의 liquid(현금및현금성자산 + 단기금융상품 + 유동 FVPL — dart_q 순차입금과 같은 묶음), 그 열이 없으면 cash. model.json cash_basis에 적는다.
 "bs": {"events": [{"q": "2026Q4", "equity": 170.8, "debt": -170.8, "cash": 0, "shares": 0, "what": "전환사채 전환", "src": "[W03]"}]}
   ← 선택: 기준 분기 말과 기준일 사이에 확정된 자본 사건(전환사채 전환·유상증자·자기 전환사채 취득 등). 그 분기부터 지배주주지분·총차입금·현금·주식수에 더한다(억원·주, 줄면 −).
   shares는 기준 주식수(shares 또는 기준일 상장주식수)에 아직 없는 주식만 적는다(이미 상장된 신주는 0). 추정이면 what에 '추정'을 적는다.
   같은 사건을 estimate_plan.json net_cash_adj에 또 적지 않는다(estimate.py가 사건의 순현금 효과 cash − debt를 직접 더한다).
선택 필드(2026-12-12 삼현 외부 검토 2차 — 없으면 출력이 그대로다):
 "sga_q": [..분기별 판관비 억원..] → 매출총이익 = 영업이익 + 판관비, 매출원가 = 매출 − 매출총이익(영업이익은 그대로, 나누기만 한다).
 "other_op_q": [..분기별 기타영업손익 억원..] ← 선택(sga_q와 함께): 영업이익 = 매출총이익 − 판관비 + 기타영업손익인 회사(투자조합 이익 등). sga_q에는 판관비 전액을 적는다.
   분기 줄 sga·gp·cogs, 연간 cogs·gp·gpm·sga(확정 분기는 quarterly.csv 공시 값을 더한다) → numbers gp.2027F·gpm.2027F·sga.2027F·cogs.2027F, 부록 {{table:is}}.
 "bs": {"debt_rate": 0.05, "cash_rate": 0.03} → 잔액 기준 이자: 금융비용 = (base_q 총차입금 + bs.events 차입 증감) × debt_rate/4 + 추가 조달 이자,
   금융수익 = 기초 현금 × cash_rate/4(분기 줄 interest·interest_income). 이 둘을 적으면 nonop에는 이자를 빼고 외환·기타만 적는다(두 번 세지 않게).
   borrow_rate를 안 적으면 debt_rate를 쓴다(둘 다 없으면 추가 조달 이자 0 — --numbers가 경고).
 "segments": {"부문": {"rev_prev": 187.5}} → 기준 분기 부문 매출. estimate_tables.md '부문별 분기 매출과 전분기 대비' 표의 첫 칸에만 쓴다.
 추정 기간: quarters를 2030Q4까지 늘리면 numbers 키·부록 표({{table:is}}·bs·cf·ratios·nonop·financials)는 전 연도, 표지 {{table:forecast}}·02_annual 도표는 앞 3개 추정 연도,
   분기 표({{table:model}}·model_pl·model_cash)는 9개 분기를 넘으면 연도 경계에서 나눠 쌓는다. 현재가 역산 연도는 estimate_plan years·value_year를 따른다.
 {{table:nonop}}(facts_calc.nonop_table) = 영업이익 → 지배순이익 사이(금융수익·금융비용·기타·지분법·법인세·비지배) 연도별 표. 확정 연도는 사업보고서 손익계산서.
 --numbers 경고(facts_calc.model_warnings, 막지 않음): 추정 CAPEX 합 대비 상각 계획이 있는 자산(부문 assets)이 80% 미만 · 추가 조달이 있는데 금리 없음.
 "sens": [{"name","what", "rev_scale":{부문:배}, "rev_add_q":{부문:억/분기}, "rev_mult_q":{부문:[분기별 배]}, "da_add_q":{부문:억/분기}, "shift_q":{부문:분기}, "var_pct":{부문:%},
           "life_y":{자산 이름:년}, "tax_rate":x}] → 같은 모델을 다시 돌린 연도별 매출·영업이익·지배순이익 변화(model.json sens).
판정: 분기 합 = 연간, 부문 합 = 매출, 지배순이익 ≤ 세전이익(지분법 제외 시), 자본 = 기초 + 지배순이익 − 배당, 현금 증감 = 현금흐름 합.
연간 출력에 더해: op_ex1·opm_ex1(일회성 있는 해만, 영업이익 − 일회성), da·ebitda(영업이익 + 감가상각),
net_debt_end(base_q 순차입금 − 현금 증감 + 추가 차입 + bs.events 차입 증감), roic(세후영업이익 ÷ 평균 투하자본(지배주주지분 + 순차입금), %),
cfo(순이익 + 감가상각 − 운전자본 증가 − 지분법이익)·capex(확정 분기 공시 + 추정)·debt_end(base_q 차입 + 추가 차입 + bs.events 차입 증감).
"""
import json
import sys
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data"


def run(code, plan=None, last=None):
    base = DATA / code
    p = plan or json.loads((base / "model_plan.json").read_text(encoding="utf-8"))
    if last is None:
        q = pd.read_csv(base / "quarterly.csv", index_col=0)
        if p["base_q"] not in q.index:
            raise SystemExit(f"[중단] base_q {p['base_q']}가 quarterly.csv에 없다")
        last = q.loc[p["base_q"]]
    tj = base / "tech.json"  # 주식수 기준: 기준일 상장주식수(시총·PER과 같은 기준). 다르게 쓰려면 shares_basis에 이유
    listed = json.loads(tj.read_text(encoding="utf-8")).get("상장주식수") if tj.exists() else None
    if listed:
        p = {**p, "shares": p.get("shares") or listed}
        if abs(p["shares"] / listed - 1) > 0.005 and not p.get("shares_basis"):
            raise SystemExit(f"[중단] shares {p['shares']:,} ≠ 기준일 상장주식수 {listed:,} — 같게 쓰거나 shares_basis에 이유(자사주 제외·희석 등)")
    Q, n = p["quarters"], len(p["quarters"])
    years = sorted({x[:4] for x in Q})
    if any(sum(x[:4] == y for x in Q) + (int(p["base_q"][-1]) if p["base_q"][:4] == y else 0) != 4 for y in years):
        raise SystemExit("[중단] 추정 분기는 연도를 끝까지 채운다(확정 분기 + 추정 분기 = 4)")
    for k in ("nonop", "sga_q", "other_op_q"):
        if k in p and len(p[k]) != n:
            raise SystemExit(f"[중단] {k} 분기 수 {len(p[k])} ≠ {n}")
    if len(p.get("bs", {}).get("capex_q", [0] * n)) != n:
        raise SystemExit(f"[중단] bs.capex_q 분기 수 ≠ {n}")
    cost = p.get("cost")
    for name, s in p["segments"].items():
        if len(s["rev"]) != n or (not cost and len(s["opm"]) != n) or not s.get("why"):
            raise SystemExit(f"[중단] 부문 {name}: rev·opm 분기 수 {n}개와 근거(why)가 필요하다")
        if cost and (len(s.get("fixed_q", [])) != n or len(s.get("da_q", [0] * n)) != n):
            raise SystemExit(f"[중단] 부문 {name}: cost 방식은 fixed_q(분기 {n}개)가 필요하다(da_q는 있으면 {n}개)")
    for o in p.get("one_offs", []):
        if not o.get("what") or "op" not in o or str(o.get("q", ""))[:4] not in years:
            raise SystemExit(f"[중단] one_offs {o}: q(추정 연도 {years} 안 분기)·op·what이 필요하다")
    rev = [sum(s["rev"][i] for s in p["segments"].values()) for i in range(n)]
    if not cost and (zero := [q for q, r in zip(Q, rev) if not r]):  # 매출 × 이익률이라 적자가 0으로 사라진다(바이오)
        raise SystemExit(f"[중단] 매출이 0인 분기 {', '.join(zero)} — 이익률 방식으로는 비용이 빠진다. cost 방식(var_pct 0, 부문 fixed_q = 분기 비용)으로 적는다")
    b = p.get("bs", {})
    miss = [k for k, bad in (("tax_rate(세율)", "tax_rate" not in p), ("bs.capex_q(분기 설비투자)", "capex_q" not in b), ("bs.da_q(분기 감가상각)", "da_q" not in b and not cost),
                             ("minority_share(비지배 몫)", "minority_share" not in p and (last.get("nci") or 0) > 0)) if bad]
    if pd.isna(last.get("debt", 0)):
        miss.append(f"quarterly.csv {p['base_q']} 차입금")
    if b.get("nwc_days") is not None and pd.isna(last.get("nwc")) and "nwc0" not in b:
        miss.append("bs.nwc0(기준 분기 순운전자본 — 주석 '매입채무 및 기타채무'의 매입채무로 계산)")
    if miss:   # 적지 않은 값을 0으로 보면 EBITDA·순차입금·EPS가 조용히 틀린다. 정말 0이면 0이라고 적는다
        raise SystemExit(f"[중단] 추정에 필요한 값이 비었다: {', '.join(miss)} — 0이면 0으로 적고, 모르면 공시에서 확인한다")
    events = b.get("events") or []
    EV_K = ("equity", "debt", "cash", "shares")
    for e in events:
        if e.get("q") not in Q or not e.get("what") or not any(e.get(k) for k in EV_K) \
                or any(not isinstance(e.get(k, 0), (int, float)) for k in EV_K):
            raise SystemExit(f"[중단] bs.events {e}: q(추정 분기 {Q[0]}~{Q[-1]})·what과 equity·debt·cash·shares 중 하나 이상(숫자)이 필요하다")
        if abs(e.get("cash", 0) - e.get("debt", 0) - e.get("equity", 0)) > 0.5:
            print(f"[경고] bs.events '{e['what']}': 현금 증감 {e.get('cash', 0):+g} ≠ 차입 증감 {e.get('debt', 0):+g} + 자본 증감 {e.get('equity', 0):+g} — 빠진 쪽이 없는지 확인")
        if e.get("equity", 0) > 0 and not e.get("shares") and "포함" not in e["what"]:
            print(f"[경고] bs.events '{e['what']}': 자본이 늘었는데 shares가 0 — 신주가 기준 주식수에 이미 있으면 what에 '…포함'을 적고, 아니면 shares를 적는다(빠지면 BPS가 부풀고 희석이 빠진다)")
    seg_q, parts = {}, {}  # 부문별 분기 공헌이익 구성, 감가상각 구성(이름 → 분기 목록)
    if cost:
        for name, s in p["segments"].items():
            v = s.get("var_pct", cost["var_pct"]) / 100
            d = {f"{name} 기존 자산": list(s.get("da_q", [0] * n))}
            for a in s.get("assets", []):
                d[a["name"]] = asset_da(a, Q)
            parts.update({k: x for k, x in d.items() if any(x)})
            sda = [sum(x[i] for x in d.values()) for i in range(n)]
            seg_q[name] = {"rev": s["rev"], "contrib": [r * (1 - v) for r in s["rev"]], "fixed": s["fixed_q"], "da": sda,
                           "op": [s["rev"][i] * (1 - v) - s["fixed_q"][i] - sda[i] for i in range(n)]}
        op = [sum(g["op"][i] for g in seg_q.values()) for i in range(n)]
        da_c = [sum(g["da"][i] for g in seg_q.values()) for i in range(n)]
        if "da_q" in b and [round(x, 1) for x in (b["da_q"] if isinstance(b["da_q"], list) else [b["da_q"]] * n)] != [round(x, 1) for x in da_c]:
            raise SystemExit(f"[중단] bs.da_q {b['da_q']} ≠ 부문 감가상각 합 {[round(x, 1) for x in da_c]} — cost 방식은 bs.da_q를 비우거나 같게")
        b = {**b, "da_q": da_c}
    else:
        op = [sum(s["rev"][i] * s["opm"][i] / 100 for s in p["segments"].values()) for i in range(n)]
    eqm = [sum(e["ni"][i] * e["share"] for e in p.get("equity_method", {}).values()) for i in range(n)]
    nonop = p.get("nonop", [0] * n)

    da, capex = b.get("da_q", 0), b.get("capex_q", [0] * n)
    da = da if isinstance(da, list) else [da] * n  # 분기별 목록도 받는다(증설 뒤 감가상각 증가)
    if len(da) != n:
        raise SystemExit(f"[중단] bs.da_q 분기 수 {len(da)} ≠ {n}")
    if sum(capex) > 2 * sum(da[:4]) and max(da) == min(da):  # 2026-12-07 피엠티: 증설 395억인데 감가상각이 평평해 EBITDA·현금이 틀렸다
        print(f"[경고] CAPEX 합 {sum(capex):.0f}억이 감가상각 1년치의 2배를 넘는데 bs.da_q가 일정하다 — 증설 가동 뒤 분기 감가상각을 목록으로 늘리거나 note에 이유")
    days = b.get("nwc_days")
    eq0 = float(last["equity_ctrl"]) if "equity_ctrl" in last and pd.notna(last.get("equity_ctrl")) else float(last["equity"])  # BPS = 지배주주지분
    basis = "liquid" if "liquid" in last and pd.notna(last.get("liquid")) else "cash"  # 순차입금(dart_q: 차입 − liquid)과 같은 현금 기준
    cash0 = float(last[basis])
    nwc0 = last.get("nwc") if not pd.isna(last.get("nwc")) else b.get("nwc0")
    nwc_prev = float(nwc0) if days is not None and nwc0 is not None else None
    dr, cr = b.get("debt_rate") or 0.0, b.get("cash_rate") or 0.0  # 선택: 잔액 기준 이자(기존 차입·현금). 적으면 nonop에는 이자를 넣지 않는다
    min_cash, rate = b.get("min_cash") or 0, b.get("borrow_rate", dr)  # 최소 현금을 안 적어도 음수 현금은 두지 않는다(부족분 = 추가 조달)
    debt0 = float(last["debt"]) if "debt" in last and pd.notna(last.get("debt")) else 0.0
    sga = p.get("sga_q")  # 선택: 분기 판관비 → 매출총이익 = 영업이익 + 판관비, 매출원가 = 매출 − 매출총이익(영업이익은 그대로)
    oth = p.get("other_op_q") or [0] * n
    if p.get("other_op_q") and not sga:
        raise SystemExit("[중단] other_op_q는 sga_q(판관비 전액)와 함께 적는다")
    rows, eq, cash, pool, bor = [], eq0, cash0, 0.0, 0.0  # pool: 결손은 다음 분기 이익에서 먼저 공제(추정 구간 안에서만)
    dbt, sh = 0.0, p["shares"]  # bs.events 누적: 차입 증감, 주식수
    for i, qq in enumerate(Q):
        intr = bor * rate / 4  # 추가 차입 이자(기초 잔액)
        i_debt, i_cash = (debt0 + dbt) * dr / 4, cash * cr / 4  # 기초 잔액 기준: 기준 분기 차입 + 그 뒤 자본 사건, 기초 현금
        pbt = op[i] + nonop[i] + eqm[i] - intr - i_debt + i_cash
        taxable = pbt - eqm[i] - pool  # 지분법이익은 세후 금액으로 들어온다
        pool = max(-taxable, 0.0)
        ni = pbt - max(taxable, 0.0) * p["tax_rate"]
        ni_ctrl = ni * (1 - p.get("minority_share", 0))
        div = p.get("dividend", {}).get(qq[:4], 0) if qq.endswith("Q1") else 0  # 결산 배당은 이듬해 1분기 지급
        nwc = rev[i] * 4 * days / 365 if nwc_prev is not None else None
        dnwc = (nwc - nwc_prev) if nwc is not None else 0
        cf = ni + da[i] - dnwc - capex[i] - div - eqm[i]  # 지분법이익은 현금이 아니다
        ev = {k: sum(e.get(k, 0) for e in events if e["q"] == qq) for k in EV_K}
        eq += ni_ctrl - div + ev["equity"]
        cash += cf + ev["cash"]
        dbt += ev["debt"]
        sh += ev["shares"]
        draw = max(min_cash - cash, -bor)  # 모자라면 차입(+), 남으면 상환(−, 잔액까지)
        bor += draw
        cash += draw
        nwc_prev = nwc if nwc is not None else nwc_prev
        rows.append({"q": qq, "rev": rev[i], "op": op[i], "opm": op[i] / rev[i] * 100 if rev[i] else None, "equity_method": eqm[i],
                     "pbt": pbt, "ni": ni, "ni_ctrl": ni_ctrl, "dividend": div, "da": da[i], "cf": cf, "cash": cash, "equity": eq,
                     "cfo": cf + capex[i] + div, "capex": capex[i], "cash_pre": cash - bor, "borrow": bor, "interest_add": intr,
                     **({"debt_adj": dbt, "shares": sh} if events else {}),
                     **({"interest": intr + i_debt, "interest_income": i_cash} if dr or cr else {}),
                     **({"sga": sga[i], "gp": op[i] + sga[i] - oth[i], "cogs": rev[i] - op[i] - sga[i] + oth[i]} if sga else {}),
                     **({"other_op": oth[i]} if p.get("other_op_q") else {})})
    df = pd.DataFrame(rows).set_index("q")

    ann = {}
    q_hist = pd.read_csv(base / "quarterly.csv", index_col=0) if (base / "quarterly.csv").exists() else None
    nd0 = float(last["net_debt"]) if "net_debt" in last and pd.notna(last.get("net_debt")) else None
    ic_prev = eq0 + nd0 if nd0 is not None else None  # ponytail: 첫해 기초 투하자본은 base_q 값(연초가 아님)
    if sga and not p.get("other_op_q") and q_hist is not None and {"op", "gp", "sga"} <= set(q_hist):
        h4 = q_hist.loc[:p["base_q"]].iloc[-4:]
        gap = (h4.op - h4.gp + h4.sga).sum()
        if abs(gap) > 0.05 * max(abs(h4.op.sum()), 1):
            print(f"[경고] 최근 4분기 영업이익에 기타영업손익 {gap:+,.0f}억원이 들어 있다(영업이익 − 매출총이익 + 판관비) — "
                  "sga_q에는 판관비 전액을, 기타영업손익은 other_op_q에 따로 적는다(섞으면 추정 판관비가 확정 분기와 기준이 다르다)")
    for y in years:
        f = df[df.index.str.startswith(y)]
        hist = q_hist[q_hist.index.str.startswith(y) & (q_hist.index <= p["base_q"])] if q_hist is not None else None  # base_q 뒤 확정 분기를 추정과 겹쳐 더하지 않는다
        if hist is not None and len(hist) and (gone := [f"{i} {k}" for k in ("rev", "op", "ni") if k in hist for i in hist.index[hist[k].isna()]]):
            raise SystemExit(f"[중단] 확정 분기 값이 비었다: {', '.join(gone)} — 빼고 더하면 {y}년 연간이 작게 나온다. 공시에서 확인해 data/{code}/fill.json에 적는다")
        h_rev = hist.rev.sum() if hist is not None and len(hist) else 0
        h_op = hist.op.sum() if hist is not None and len(hist) else 0
        h_ni = (hist.ni_ctrl.sum() if "ni_ctrl" in hist and hist.ni_ctrl.notna().all() else hist.ni.sum() * (1 - p.get("minority_share", 0))) \
            if hist is not None and len(hist) else 0  # 확정 분기는 공시 지배순이익(없으면 비지배 비율 가정)
        sh_y = f.shares.iloc[-1] if events else p["shares"]  # ponytail: 사건으로 늘어난 주식은 그해 말 주식수 그대로(가중평균 아님)
        dbt_y = f.debt_adj.iloc[-1] if events else 0.0
        a = {"rev": h_rev + f.rev.sum(), "op": h_op + f.op.sum(), "ni_ctrl": h_ni + f.ni_ctrl.sum(),
             "eps": (h_ni + f.ni_ctrl.sum()) * 1e8 / sh_y, "equity_end": f.equity.iloc[-1], "cash_end": f.cash.iloc[-1],
             "bps_end": f.equity.iloc[-1] * 1e8 / sh_y, "확정분기": int(len(hist)) if hist is not None else 0}
        a["opm"] = a["op"] / a["rev"] * 100
        for k in ("cfo", "capex") + (("cogs", "gp", "sga") if sga else ()):  # 부록 재무표 F열: 확정 분기(공시) + 추정 분기. 확정 분기 값이 비면 그해는 내지 않는다
            h = (hist[k].sum() if k in hist and hist[k].notna().all() else None) if hist is not None and len(hist) else 0
            if h is not None:
                a[k] = h + f[k].sum()
        if p.get("other_op_q"):
            h = (hist.op - hist.gp + hist.sga).sum(skipna=False) if hist is not None and len(hist) else 0
            if pd.notna(h):
                a["other_op"] = h + f.other_op.sum()
        if "gp" in a:
            a["gpm"] = a["gp"] / a["rev"] * 100
        a["borrow_end"], a["cash_pre_min"] = f.borrow.iloc[-1], f.cash_pre.min()  # cash_pre = 추가 차입이 없었을 때 분기 말 현금
        if "debt" in last and pd.notna(last.get("debt")):
            a["debt_end"] = float(last["debt"]) + a["borrow_end"] + dbt_y  # base_q 차입 + 모델 추가 차입 + bs.events 차입 증감
        ex =[o for o in p.get("one_offs", []) if o["q"][:4] == y]
        if ex:
            a["op_ex1"] = a["op"] - sum(o["op"] for o in ex)
            a["opm_ex1"] = a["op_ex1"] / a["rev"] * 100
        h_da = b.get("da_hist", {}).get(y) if a["확정분기"] else 0
        if h_da is not None:
            a["da"] = h_da + f.da.sum()
            a["ebitda"] = a["op"] + a["da"]
        if nd0 is not None:
            a["net_debt_end"] = nd0 - (a["cash_end"] - cash0) + a["borrow_end"] + dbt_y
            ic = a["equity_end"] + a["net_debt_end"]
            nopat = a["op"] * (1 - p["tax_rate"]) if a["op"] > 0 else a["op"]
            a["roic"] = nopat / ((ic_prev + ic) / 2) * 100
            ic_prev = ic
        ann[y] = {k: v if k == "확정분기" else round(float(v), 2) for k, v in a.items()}

    seg_ann = {}
    if cost:  # 연간 부문 공헌이익표·감가상각 구성(확정 분기는 '확정'으로 따로: 고정비 = 공헌이익 − 영업이익 − 감가상각)
        idx = {qq: i for i, qq in enumerate(Q)}
        for y in years:
            ii = [idx[qq] for qq in Q if qq.startswith(y)]
            sy = {k: {m: sum(g[m][i] for i in ii) for m in ("rev", "contrib", "fixed", "da", "op")} for k, g in seg_q.items()}
            a = ann[y]
            if a["확정분기"]:
                h_da = b.get("da_hist", {}).get(y)
                if h_da is None:
                    continue
                v = cost["var_pct"] / 100
                hr = a["rev"] - sum(x["rev"] for x in sy.values())
                ho = a["op"] - sum(x["op"] for x in sy.values())
                sy = {"확정": {"rev": hr, "contrib": hr * (1 - v), "fixed": hr * (1 - v) - ho - h_da, "da": h_da, "op": ho}, **sy}
            dp = {k: sum(x[i] for i in ii) for k, x in parts.items()}
            if a["확정분기"]:
                dp = {"확정 분기": b["da_hist"][y], **dp}
            seg_ann[y] = {"segments": {k: {m: round(x, 2) for m, x in d.items()} for k, d in sy.items()},
                          "da_parts": {k: round(x, 2) for k, x in dp.items()}}

    chk = []
    for y, a in ann.items():  # 분기 합 = 연간
        f = df[df.index.str.startswith(y)]
        if q_hist is not None and a["확정분기"] + len(f) != 4:
            chk.append(f"{y} 확정 {a['확정분기']} + 추정 {len(f)} ≠ 4분기")
    if q_hist is not None and (done := [x for x in Q if x in q_hist.index]):
        chk.append(f"추정 분기 {done}가 이미 quarterly.csv에 확정 — base_q·quarters를 갱신한다")
    if abs(df.equity.iloc[-1] - (eq0 + df.ni_ctrl.sum() - df.dividend.sum() + sum(e.get("equity", 0) for e in events))) > 0.01:
        chk.append("자본 연결 불일치")
    if abs(df.cash_pre.iloc[-1] - (cash0 + df.cf.sum() + sum(e.get("cash", 0) for e in events))) > 0.01:  # 추가 차입 전 현금으로 잇는다
        chk.append("현금 연결 불일치")
    out = {"base_q": p["base_q"], "shares": p["shares"], "shares_basis": p.get("shares_basis", ""), "cash_basis": basis,
           **({"events": events} if events else {}),
           "quarters": df.round(2).reset_index().to_dict("records"), "annual": ann, "checks": chk, "one_offs": p.get("one_offs", []),
           "why": {k: {"driver": s.get("driver", ""), "why": s["why"]} for k, s in p["segments"].items()}}
    if cost:
        out["cost"] = {"var_pct": cost["var_pct"], "why": cost.get("why", ""), "seg_annual": seg_ann,
                       "seg_quarters": {k: {m: [round(x, 2) for x in g[m]] for m in g} for k, g in seg_q.items()}}
    if p.get("sens"):
        out["sens"] = [sens_one(code, p, sv, ann, last) for sv in p["sens"]]
    if plan is None:
        (base / "model.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        to_xlsx(base / "model.xlsx", p, out)
    return out


def asset_da(a, Q):
    """정액 상각 분기 목록: start 분기부터(그 분기는 first 비율), 내용연수(life_y) 끝나면 0."""
    per, life = a["amount"] / a["life_y"] / 4, a["life_y"] * 4
    out, used = [], 0.0
    for qq in Q:
        f = 0.0 if qq < a["start"] else (a.get("first", 1.0) if qq == a["start"] else 1.0)
        f = min(f, life - used)
        used += f
        out.append(per * f)
    return out


def sens_one(code, p, sv, ann, last):
    """민감도 한 줄: 계획을 바꿔 같은 모델을 다시 돌린 연도별 변화(바뀐 값 − 기본)."""
    q = json.loads(json.dumps({k: v for k, v in p.items() if k != "sens"}))
    for k, x in sv.get("rev_scale", {}).items():
        q["segments"][k]["rev"] = [r * x for r in q["segments"][k]["rev"]]
    for k, x in sv.get("rev_add_q", {}).items():
        q["segments"][k]["rev"] = [r + x for r in q["segments"][k]["rev"]]
    for k, x in sv.get("shift_q", {}).items():
        r = q["segments"][k]["rev"]
        q["segments"][k]["rev"] = [0.0] * x + r[:len(r) - x]
    for k, x in sv.get("rev_mult_q", {}).items():  # 분기별 배수(양산 초기 램프업)
        q["segments"][k]["rev"] = [r * m for r, m in zip(q["segments"][k]["rev"], x, strict=True)]
    for k, x in sv.get("da_add_q", {}).items():  # 기존 자산 상각을 분기 고정액만큼 더한다
        q["segments"][k]["da_q"] = [d + x for d in q["segments"][k].get("da_q", [0] * len(q["quarters"]))]
    for k, x in sv.get("var_pct", {}).items():
        q["segments"][k]["var_pct"] = x
    for s in q["segments"].values():
        for a in s.get("assets", []):
            a["life_y"] = sv.get("life_y", {}).get(a["name"], a["life_y"])
    if "tax_rate" in sv:
        q["tax_rate"] = sv["tax_rate"]
    o = run(code, q, last)["annual"]
    d = {y: {m: round(o[y][m] - ann[y][m], 1) for m in ("rev", "op", "ni_ctrl", "net_debt_end") if m in o[y]} for y in ann}
    return {"name": sv["name"], "what": sv.get("what", ""), "delta": d}


def to_xlsx(path, p, out):
    """사용자가 열어 보는 산출물: 가정(파랑) → 수식(검정) → 검사 시트(파이썬 값과 차이). 원천은 model.json."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter as L
    wb = Workbook()
    ws = wb.active
    ws.title = "추정"
    Q, segs, blue = p["quarters"], list(p["segments"]), Font(color="0000FF")
    ws.append(["항목", "단위"] + Q + ["드라이버", "근거"])
    cost, sq = p.get("cost"), out.get("cost", {}).get("seg_quarters", {})
    k_rows = 4 if cost else 2  # 부문당 가정 줄 수: 매출·이익률 또는 매출·변동비율·고정비·감가상각
    for name in segs:
        s = p["segments"][name]
        ws.append([f"{name} 매출", "억원"] + s["rev"] + [s.get("driver", ""), s["why"]])
        if cost:
            ws.append([f"{name} 변동비율", "%"] + [s.get("var_pct", cost["var_pct"])] * len(Q))
            ws.append([f"{name} 고정 현금비", "억원"] + s["fixed_q"])
            ws.append([f"{name} 감가상각", "억원"] + sq[name]["da"])
        else:
            ws.append([f"{name} 이익률", "%"] + s["opm"])
        for r in range(ws.max_row - k_rows + 1, ws.max_row + 1):
            for c in range(3, 3 + len(Q)):
                ws.cell(r, c).font = blue
    n = len(segs)
    col = lambda j: L(3 + j)  # noqa: E731
    ws.append(["매출", "억원"] + [f"=" + "+".join(f"{col(j)}{2 + k_rows * k}" for k in range(n)) for j in range(len(Q))])
    r_rev = ws.max_row
    if cost:
        term = lambda j, k: f"{col(j)}{2 + 4 * k}*(1-{col(j)}{3 + 4 * k}/100)-{col(j)}{4 + 4 * k}-{col(j)}{5 + 4 * k}"  # noqa: E731
    else:
        term = lambda j, k: f"{col(j)}{2 + 2 * k}*{col(j)}{3 + 2 * k}/100"  # noqa: E731
    ws.append(["영업이익", "억원"] + [f"=" + "+".join(term(j, k) for k in range(n)) for j in range(len(Q))])
    r_op = ws.max_row
    ws.append(["영업이익률", "%"] + [f"={col(j)}{r_op}/{col(j)}{r_rev}*100" for j in range(len(Q))])
    ck = wb.create_sheet("검사")
    ck.append(["분기", "항목", "파이썬", "엑셀 수식", "차이"])
    for j, row in enumerate(out["quarters"]):
        for lab, r, k in (("매출", r_rev, "rev"), ("영업이익", r_op, "op")):
            i = ck.max_row + 1
            ck.append([row["q"], lab, row[k], f"=추정!{col(j)}{r}", f"=D{i}-C{i}"])
    wb.save(path)


def check_xlsx(path):
    """엑셀로 한 번 재계산해 검사 시트 차이 최대값을 돌려준다(엑셀이 없으면 None)."""
    try:
        import win32com.client
        xl = win32com.client.DispatchEx("Excel.Application")
    except Exception:
        return None
    xl.Visible, xl.DisplayAlerts = False, False
    try:
        wb = xl.Workbooks.Open(str(Path(path).resolve()))
        xl.CalculateFull()
        ws = wb.Worksheets("검사")
        vals = [v for v in (ws.Cells(r, 5).Value for r in range(2, ws.UsedRange.Rows.Count + 1)) if isinstance(v, (int, float))]
        wb.Close(False)
    finally:
        xl.Quit()
    return max((abs(v) for v in vals), default=float("inf"))  # 숫자가 하나도 없으면(수식 오류) 실패로


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    o = run(sys.argv[1])
    print(json.dumps(o["annual"], ensure_ascii=False, indent=1))
    d = check_xlsx(DATA / sys.argv[1] / "model.xlsx")
    print("model.xlsx 엑셀 재계산:", "엑셀 없음(건너뜀)" if d is None else f"파이썬과 최대 차이 {d:.4f}")
    if d is not None and d > 0.01:
        o["checks"].append(f"엑셀 재계산 차이 {d:.4f}")
    if o["checks"]:
        print("[검사 실패]", o["checks"])
        sys.exit(1)

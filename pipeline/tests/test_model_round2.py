"""삼현(437730) 외부 검토 2차 2026-12-12 — 추정 모델 공통 수정: 매출원가·판관비 분리(sga_q), 영업외 구성 표(nonop)와
잔액 기준 이자(bs.debt_rate·cash_rate), 시나리오별 비용 가정(estimate_plan cost), 추정 기간(계획이 준 연도 수),
CAPEX와 상각 자산 대조 경고, 부문별 분기 매출과 전분기 대비 표. 새 필드는 모두 선택 — 없으면 출력이 그대로다."""
import json

import pandas as pd
import pytest

import estimate
import facts_calc
import model
from test_model_events import LAST, PLAN, _base, _row, _run

Q5 = PLAN["quarters"]
GAIN = {**PLAN, "segments": {"A": {"rev": [100] * 5, "opm": [10] * 5, "why": "x"}}}          # 분기 영업이익 +10
COST = {"base_q": "2026Q3", "quarters": Q5, "cost": {"var_pct": 10, "why": "회귀"},
        "segments": {"기존": {"rev": [100, 110, 110, 121, 121], "fixed_q": [20] * 5, "da_q": [30] * 5, "why": "x"},
                     "신규": {"rev": [0, 40, 40, 40, 50], "fixed_q": [0, 5, 5, 5, 5], "why": "y",
                            "assets": [{"name": "신규 장비", "amount": 80, "start": "2027Q1", "life_y": 5}]}},
        "tax_rate": 0.2, "shares": 10_000_000, "bs": {"capex_q": [200, 0, 0, 0, 0]}}
F_KEYS = ("cogs.", "gp.", "gpm.", "sga.")


def _files(tmp_path, monkeypatch, plan, **cols):
    """test_model_events._base 폴더에 quarterly.csv 열을 더해 모델을 다시 돌린다."""
    d = _base(tmp_path, monkeypatch, plan)
    if cols:
        q = pd.read_csv(d / "quarterly.csv", index_col=0)
        for k, v in cols.items():
            q[k] = v
        q.to_csv(d / "quarterly.csv")
        model.run("X")
    return d


# 1. 매출원가·판관비 분리: 계획의 분기 판관비(sga_q) → 매출총이익 = 영업이익 + 판관비, 매출원가 = 매출 − 매출총이익
def test_sga_split_keeps_op(tmp_path, monkeypatch):
    o0 = _run(tmp_path, monkeypatch)
    o = _run(tmp_path, monkeypatch, {**PLAN, "sga_q": [10] * 5})
    r = o["quarters"][0]
    assert (r["sga"], r["gp"], r["cogs"]) == (10, -10, 110) and r["op"] == o0["quarters"][0]["op"]
    a = o["annual"]["2027"]
    assert (a["sga"], a["gp"], a["cogs"], a["gpm"]) == (40, -40, 440, -10)
    assert "sga" not in o0["quarters"][0] and "gp" not in o0["annual"]["2027"]
    strip = lambda x: {k: v for k, v in x.items() if k not in ("sga", "gp", "cogs", "gpm")}  # noqa: E731
    assert [strip(x) for x in o["quarters"]] == o0["quarters"]
    assert {y: strip(x) for y, x in o["annual"].items()} == o0["annual"]
    with pytest.raises(SystemExit):
        _run(tmp_path, monkeypatch, {**PLAN, "sga_q": [10] * 4})


def test_sga_split_in_numbers_and_is_table(tmp_path, monkeypatch):
    d = _files(tmp_path, monkeypatch, PLAN)
    N0, T0 = facts_calc.build("X"), None
    T0 = facts_calc.irc_tables(d, N0)["is"]
    assert not any(k.startswith(F_KEYS) and k.endswith("F") for k in N0) and "매출총이익률" not in T0
    d2 = tmp_path / "s"
    d2.mkdir()
    d = _files(d2, monkeypatch, {**PLAN, "sga_q": [10] * 5}, cogs=70.0, gp=30.0, sga=20.0)
    N = facts_calc.build("X")
    assert {k: v for k, v in N.items() if not (k.startswith(F_KEYS) and k.endswith("F"))} == N0    # 기존 키 값은 그대로
    assert (N["sga.2027F"]["v"], N["gp.2027F"]["v"], N["cogs.2027F"]["v"], N["gpm.2027F"]["v"]) == (40, -40, 440, -10)
    assert N["gp.2026F"]["v"] == pytest.approx(30 * 3 - 10)                                        # 확정 3개 분기(공시) + 추정
    T = facts_calc.irc_tables(d, N)["is"]
    assert _row(T, "매출원가")[-2:] == ["320", "440"] and _row(T, "판매비와관리비")[-2:] == ["70", "40"]
    assert _row(T, "매출총이익률(%)")[-3:] == ["30.0", "20.0", "-10.0"]
    assert _row(T, "영업이익 ")[-2:] == _row(T0, "영업이익 ")[-2:]


# 2. 영업외 구성: 잔액 기준 이자(선택)와 영업이익 → 지배순이익 표
def test_interest_follows_debt_and_cash(tmp_path, monkeypatch):
    ev = [{"q": "2026Q4", "equity": 50, "debt": -50, "what": "전환사채 전환"}]
    o = _run(tmp_path, monkeypatch, {**GAIN, "bs": {**GAIN["bs"], "debt_rate": 0.04, "cash_rate": 0.02, "events": ev}})
    q0, q1 = o["quarters"][:2]
    assert q0["interest"] == pytest.approx(100 * 0.04 / 4) and q0["interest_income"] == pytest.approx(70 * 0.02 / 4)
    assert q0["pbt"] == pytest.approx(10 - 1 + 0.35)
    assert q1["interest"] == pytest.approx(50 * 0.04 / 4)                       # 전환으로 차입이 줄면 다음 분기 이자도 준다
    assert q1["interest_income"] == pytest.approx(q0["cash"] * 0.02 / 4, abs=0.01) and o["checks"] == []


def test_borrow_rate_defaults_to_debt_rate(tmp_path, monkeypatch):
    o = _run(tmp_path, monkeypatch, {**PLAN, "bs": {**PLAN["bs"], "debt_rate": 0.04}})
    q = o["quarters"]
    assert q[-2]["borrow"] > 0 and q[-1]["interest_add"] == pytest.approx(q[-2]["borrow"] * 0.04 / 4, abs=0.01)
    o0 = _run(tmp_path, monkeypatch)                                              # 금리를 안 적으면 지금처럼 0, 새 열도 없다
    assert o0["quarters"][-1]["interest_add"] == 0 and "interest" not in o0["quarters"][0]


def test_nonop_table(tmp_path, monkeypatch):
    d = _files(tmp_path, monkeypatch, {**GAIN, "nonop": [-1] * 5, "minority_share": 0.1,
                                       "bs": {**GAIN["bs"], "debt_rate": 0.04, "cash_rate": 0.02}}, opm=10.0)
    pd.DataFrame([{"rev": 950.0, "op": 8.0, "ni": 97.0, "ni_ctrl": 104.0}], index=pd.Index([2025], name="year")).to_csv(d / "annual.csv")
    (d / "raw").mkdir()
    rows = [("금융수익", 76.3), ("금융비용", 10.5), ("기타수익", 10.6), ("기타비용", 5.9), ("법인세차감전순이익", 78.5),
            ("법인세비용(수익)", -18.4), ("매출액", 950)]
    (d / "raw" / "2025_11011.json").write_text(json.dumps({"list": [
        {"sj_div": "CIS", "account_nm": n, "thstrm_amount": str(int(v * 1e8))} for n, v in rows]}), encoding="utf-8")
    t = facts_calc.nonop_table(d)
    assert [c.strip() for c in t.splitlines()[0].strip("|").split("|")][1:] == ["2025", "2026F", "2027F"]
    assert _row(t, "금융수익")[0] == "76" and _row(t, "금융비용")[0] == "11" and _row(t, "법인세비용")[0] == "-18"
    assert _row(t, "그 밖의 영업외손익")[0] == "0"                                  # 78.5 − 8 − (76.3 − 10.5 + 10.6 − 5.9) = 0
    assert _row(t, "비지배지분순이익")[0] == "-7" and _row(t, "지배주주순이익")[0] == "104"
    mq = [r for r in json.loads((d / "model.json").read_text(encoding="utf-8"))["quarters"] if r["q"].startswith("2027")]
    s = lambda k: sum(r[k] for r in mq)  # noqa: E731
    assert _row(t, "금융비용")[-1] == facts_calc._num(s("interest")) and _row(t, "그 밖의 영업외손익")[-1] == "-4"
    assert _row(t, "법인세차감전순이익")[-1] == facts_calc._num(s("pbt"))
    assert _row(t, "법인세비용")[-1] == facts_calc._num(s("pbt") - s("ni"))
    assert _row(t, "비지배지분순이익")[-1] == facts_calc._num(s("ni") - s("ni_ctrl"))
    assert _row(t, "금융비용")[1] == "-" and _row(t, "당기순이익")[1] != "-"          # 확정 분기가 섞인 해: 영업이익·순이익만
    assert t.splitlines()[-1].startswith("자료:") and facts_calc.tables("X")["nonop"] == t


def test_warns_funding_without_interest(tmp_path, monkeypatch):
    d = _files(tmp_path, monkeypatch, PLAN)                                       # 추가 조달 30억원, 금리 없음
    w = facts_calc.model_warnings(d)
    assert len(w) == 1 and "추가 조달" in w[0] and "borrow_rate" in w[0]
    d2 = tmp_path / "r"
    d2.mkdir()
    assert facts_calc.model_warnings(_files(d2, monkeypatch, {**PLAN, "bs": {**PLAN["bs"], "borrow_rate": 0.05}})) == []


# 3. 시나리오별 비용 가정(변동비율·고정 현금비 증감률)
def _estimate(tmp_path, monkeypatch, plan=COST, years=("2027",), cost=None, **cols):
    d = _files(tmp_path, monkeypatch, plan, **cols)
    monkeypatch.setattr(estimate, "DATA", tmp_path)
    monkeypatch.setattr(estimate, "plot", lambda *a: None)
    (d / "tech.json").write_text(json.dumps({"기준일": "2026-12-11", "종가": 10000, "상장주식수": 10_000_000}), encoding="utf-8")
    seg = json.loads((d / "model_plan.json").read_text(encoding="utf-8"))["segments"]
    yr = lambda s, m: [sum(r for r, q in zip(s["rev"], plan["quarters"]) if q[:4] == y) * m for y in years]  # noqa: E731
    ep = {"years": list(years), "value_year": years[-1], "discount": 0, "tax": 0.2, "shares_diluted": 10_000_000, "net_cash": -30.0,
          "segments": {k: {"rev": {"약세": yr(s, 0.5), "기본": yr(s, 1), "강세": yr(s, 2)}, "value": "psr",
                           **({"opm": {sc: [s["opm"][0]] * len(years) for sc in estimate.SC}} if "opm" in s else {})} for k, s in seg.items()},
          "multiples": {"psr": {"약세": 1, "기본": 2, "강세": 3}}, **({"cost": cost} if cost else {})}
    (d / "estimate_plan.json").write_text(json.dumps(ep), encoding="utf-8")
    return d, estimate.run("X")


def test_scenario_cost_assumptions(tmp_path, monkeypatch):
    d, o0 = _estimate(tmp_path, monkeypatch)
    md0 = (d / "estimate_tables.md").read_text(encoding="utf-8")
    assert "변동비율" not in md0 and "비용가정" not in o0["시나리오"]["약세"]
    assert o0["시나리오"]["약세"]["부문"]["기존"]["영업이익"][0] == round(231 * 0.9 - 80 - 120)   # 지금: 매출만 다르다
    d2 = tmp_path / "c"
    d2.mkdir()
    d, o = _estimate(d2, monkeypatch, cost={"약세": {"var_pct": 20, "fixed_pct": 10}, "강세": {"var_pct": {"기존": 5}}})
    assert o["시나리오"]["약세"]["부문"]["기존"]["영업이익"][0] == round(231 * 0.8 - 80 * 1.1 - 120)
    assert o["시나리오"]["강세"]["부문"]["기존"]["영업이익"][0] == round(924 * 0.95 - 80 - 120)
    assert o["시나리오"]["강세"]["부문"]["신규"]["영업이익"] == o0["시나리오"]["강세"]["부문"]["신규"]["영업이익"]
    assert {k: v for k, v in o["시나리오"]["기본"].items() if k != "비용가정"} == o0["시나리오"]["기본"]
    md = (d / "estimate_tables.md").read_text(encoding="utf-8")
    head = next(ln for ln in md.splitlines() if ln.startswith("| 시나리오 | 2027 매출"))
    assert "변동비율" in head and "고정 현금비(기본 대비)" in head
    assert _row(md, "약세 ")[-2:] == ["20%", "+10%"] and _row(md, "기본 ")[-2:] == ["10%", "기본과 같음"]
    assert _row(md, "강세 ")[-2:] == ["기존 5%·신규 10%", "기본과 같음"]
    d3 = tmp_path / "b"
    d3.mkdir()
    with pytest.raises(SystemExit):                                               # 기본 시나리오 비용은 추정 모델 계획에서만
        _estimate(d3, monkeypatch, cost={"기본": {"var_pct": 20}})


# 4. 추정 기간: 계획이 2030년까지 주면 표·numbers 키·현재가 역산이 따라간다(표지 표만 앞 3개 추정 연도)
def test_horizon_follows_plan(tmp_path, monkeypatch):
    Q = ["2026Q4"] + [f"{y}Q{i}" for y in range(2027, 2031) for i in range(1, 5)]
    long = {**GAIN, "quarters": Q, "segments": {"A": {"rev": [100] * 17, "opm": [10] * 17, "why": "x"}},
            "bs": {"da_q": 0, "capex_q": [0] * 17}}
    d, o = _estimate(tmp_path, monkeypatch, long, years=("2027", "2028", "2029", "2030"), opm=10.0)
    assert o["현재가_역산"]["가치연도"] == "2030" and o["현재가_역산"]["할인_연수"] == 4
    N = facts_calc.build("X")
    assert N["rev.2030F"]["v"] == 400 and "eps.2030F" in N and "per.2030F@2026-12-11" in N
    cols = lambda t: [c.strip() for c in t.splitlines()[0].strip("|").split("|")][1:]  # noqa: E731
    T = facts_calc.tables("X")
    assert cols(T["is"])[-5:] == ["2026F", "2027F", "2028F", "2029F", "2030F"] and cols(T["bs"])[-1] == "2030F"   # 부록: 전 연도
    assert cols(T["forecast"])[-3:] == ["2026F", "2027F", "2028F"]                                            # 표지: 앞 3개 추정 연도
    for k in ("model", "model_pl"):                                               # 분기 표는 9개 분기까지 한 줄, 넘으면 연도 경계에서 나눈다
        heads = [ln for ln in T[k].splitlines() if ln.startswith("| (억원)")]
        assert [ln.count("|") - 2 for ln in heads] == [9, 8] and T[k].count("자료:") == 1
    assert "2030Q4F" in T["model"] and "4Q30F" in T["model_pl"]


# 5. 설비투자와 상각 자산 대조
def test_capex_without_depreciation_warns(tmp_path, monkeypatch):
    d = _files(tmp_path, monkeypatch, {**COST, "bs": {**COST["bs"], "borrow_rate": 0.05}})   # 2026년 확정 3 + 추정 200 = 203, 자산 80
    assert facts_calc.model_warnings(d) == ["추정 CAPEX 합 203억원 중 상각이 잡힌 자산 80억원 — 나머지 123억원은 상각 계획이 없다"
                                            "(토지·건설중이면 why에 적는다)"]
    full = json.loads(json.dumps(COST))
    full["segments"]["신규"]["assets"][0]["amount"] = 190
    full["bs"]["borrow_rate"] = 0.05
    d2 = tmp_path / "f"
    d2.mkdir()
    assert facts_calc.model_warnings(_files(d2, monkeypatch, full)) == []


# 6. 부문별 분기 매출과 전분기 대비(서술 '회복'을 분기 숫자와 대조)
def test_segment_quarter_table(tmp_path, monkeypatch):
    plan = json.loads(json.dumps(COST))
    plan["segments"]["기존"]["rev_prev"] = 80
    d, _ = _estimate(tmp_path, monkeypatch, plan)
    md = (d / "estimate_tables.md").read_text(encoding="utf-8")
    t = md.split("### 부문별 분기 매출과 전분기 대비")[1].split("###")[0]
    assert [c.strip() for c in next(ln for ln in t.splitlines() if ln.startswith("| (억원")).strip("|").split("|")][1:] == [q + "F" for q in Q5]
    assert _row(t, "기존 ") == ["100", "110", "110", "121", "121"]
    assert _row(t, "기존 전분기 대비(%)") == ["+25.0", "+10.0", "0.0", "+10.0", "0.0"]        # 첫 칸은 계획의 rev_prev(기준 분기 부문 매출)
    assert _row(t, "신규 전분기 대비(%)") == ["-", "-", "0.0", "0.0", "+25.0"]               # 기준 분기 값이 없거나 0이면 '-'
    assert _row(t, "합계 ") == ["100", "150", "150", "161", "171"]
    assert _row(t, "합계 전분기 대비(%)")[:2] == ["0.0", "+50.0"]                            # 합계 첫 칸은 기준 분기 공시 매출(100)

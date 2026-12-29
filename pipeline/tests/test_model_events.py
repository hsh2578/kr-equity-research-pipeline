"""삼현(437730) 외부 검토 2026-12-12 — 추정 모델 공통 수정: 현금 정의(단기금융상품 포함)·음수 현금 → 추가 조달·
기준 분기 뒤 자본 사건(bs.events)·영업이익과 지배순이익의 큰 차이 경고."""
import json

import pandas as pd
import pytest

import estimate
import facts_calc
import model

Q5 = ["2026Q4", "2027Q1", "2027Q2", "2027Q3", "2027Q4"]
PLAN = {"base_q": "2026Q3", "quarters": Q5, "segments": {"A": {"rev": [100] * 5, "opm": [-20] * 5, "why": "x"}},
        "tax_rate": 0.2, "shares": 10_000_000, "bs": {"da_q": 0, "capex_q": [0] * 5}}   # 분기 순손실 20 → 분기마다 현금 -20
LAST = pd.Series({"equity": 1000.0, "cash": 30.0, "liquid": 70.0, "debt": 100.0, "net_debt": 30.0})


def _run(tmp_path, monkeypatch, plan=PLAN, last=LAST):
    monkeypatch.setattr(model, "DATA", tmp_path)
    (tmp_path / "X").mkdir(exist_ok=True)
    return model.run("X", plan, last)


# 1. 현금 정의: 순차입금과 같은 기준(현금 + 단기금융상품 = quarterly.csv liquid)에서 출발한다
def test_cash_starts_from_liquid(tmp_path, monkeypatch):
    o = _run(tmp_path, monkeypatch)
    assert o["cash_basis"] == "liquid"
    assert o["quarters"][0]["cash"] == pytest.approx(70 - 20)
    a = o["annual"]["2026"]
    assert a["net_debt_end"] == pytest.approx(a["debt_end"] - a["cash_end"])     # 순차입금 = 총차입금 − 같은 표의 현금


def test_cash_falls_back_to_cash_without_liquid(tmp_path, monkeypatch):
    o = _run(tmp_path, monkeypatch, last=LAST.drop("liquid"))
    assert o["cash_basis"] == "cash" and o["quarters"][0]["cash"] == pytest.approx(30 - 20)


# 2. 음수 현금은 인쇄하지 않는다: 부족분은 추가 조달(차입)로 넘기고 현금은 0(또는 bs.min_cash)
def test_shortfall_becomes_funding_need(tmp_path, monkeypatch):
    o = _run(tmp_path, monkeypatch)
    assert all(r["cash"] >= 0 for r in o["quarters"])
    a = o["annual"]["2027"]
    assert a["cash_end"] == 0 and a["borrow_end"] == pytest.approx(30)           # 70 − 20×5 = −30
    assert a["debt_end"] == pytest.approx(130) and a["net_debt_end"] == pytest.approx(130)
    assert o["checks"] == []                                                      # 추가 차입이 있어도 현금 연결 검사는 통과


def _base(tmp_path, monkeypatch, plan):
    """facts_calc가 읽는 종목 폴더: 2025년 4개 분기 + 2026년 3개 분기, 모델 실행 결과."""
    d = tmp_path / "X"
    d.mkdir()
    idx = ["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"]
    n = len(idx)
    pd.DataFrame({"src": ["x CFS"] * n, "rev": [100.0] * n, "op": [10.0] * n, "ni": [8.0] * n, "ni_ctrl": [8.0] * n,
                  "cfo": [5.0] * n, "capex": [1.0] * n, "equity": [1000.0] * n, "equity_ctrl": [1000.0] * n,
                  "cash": [30.0] * n, "liquid": [70.0] * n, "debt": [100.0] * n, "net_debt": [30.0] * n},
                 index=pd.Index(idx, name="q")).to_csv(d / "quarterly.csv")
    (d / "model_plan.json").write_text(json.dumps(plan), encoding="utf-8")
    monkeypatch.setattr(model, "DATA", tmp_path)
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    monkeypatch.setattr(model, "to_xlsx", lambda *a: None)
    model.run("X")
    return d


def _row(t, lab):
    return [c.strip() for c in next(ln for ln in t.splitlines() if ln.startswith(f"| {lab}")).strip("|").split("|")[1:]]


def test_funding_need_in_numbers_and_tables(tmp_path, monkeypatch):
    d = _base(tmp_path, monkeypatch, PLAN)
    N = facts_calc.build("X")
    assert N["borrow.2027F"]["v"] == pytest.approx(30) and N["cash.2027F"]["v"] == 0
    assert N["borrow.2027Q3F"]["v"] == pytest.approx(10)                         # 언제부터 얼마: 분기 키(차입이 있는 분기만)
    assert "borrow.2026Q4F" not in N and "borrow.2026F" not in N
    T = facts_calc.irc_tables(d, N)
    assert _row(T["bs"], "추가 조달 필요")[-3:] == ["-", "0", "30"]                # 확정 연도 '-', 2026F 0, 2027F 30
    assert _row(T["bs"], "현금성 자산")[-3:] == ["70", "50", "0"]                  # 확정 연도도 같은 기준(liquid), 음수 없음
    assert "| 현금및현금성자산 |" not in T["bs"]
    assert _row(facts_calc.financials_table(d), "현금")[-3:] == ["70", "50", "0"]


# 3. 기준 분기 뒤 확정된 자본 사건(bs.events)
EV = [{"q": "2026Q4", "equity": 50, "debt": -50, "what": "전환사채 전환", "src": "[D1]"},
      {"q": "2026Q4", "cash": -10, "debt": -10, "what": "자기 전환사채 취득", "src": "[D2]"},
      {"q": "2027Q1", "equity": 40, "cash": 40, "shares": 1_000_000, "what": "유상증자(추정)", "src": "[D3]"}]


def test_events_move_equity_debt_cash_shares(tmp_path, monkeypatch):
    o0 = _run(tmp_path, monkeypatch)
    o = _run(tmp_path, monkeypatch, {**PLAN, "bs": {**PLAN["bs"], "events": EV}})
    a0, a = o0["annual"], o["annual"]
    assert a["2026"]["equity_end"] == pytest.approx(a0["2026"]["equity_end"] + 50)
    assert a["2026"]["debt_end"] == pytest.approx(100 - 60) and a["2026"]["cash_end"] == pytest.approx(70 - 20 - 10)
    assert a["2026"]["net_debt_end"] == pytest.approx(a0["2026"]["net_debt_end"] - 50)        # 전환 −50, 자기사채 취득은 0
    assert a["2026"]["bps_end"] == pytest.approx(a["2026"]["equity_end"] * 1e8 / 10_000_000)   # 2026년은 주식수 그대로
    assert a["2027"]["equity_end"] == pytest.approx(a0["2027"]["equity_end"] + 90)
    assert a["2027"]["bps_end"] == pytest.approx(a["2027"]["equity_end"] * 1e8 / 11_000_000, abs=0.01)
    assert a["2027"]["eps"] == pytest.approx(a["2027"]["ni_ctrl"] * 1e8 / 11_000_000, abs=0.01)
    assert a["2027"]["cash_end"] == pytest.approx(0) and a["2027"]["borrow_end"] == pytest.approx(0)   # 70 − 100 − 10 + 40 = 0
    assert a["2027"]["net_debt_end"] == pytest.approx(a["2027"]["debt_end"] - a["2027"]["cash_end"])
    assert o["checks"] == [] and [e["what"] for e in o["events"]] == [e["what"] for e in EV]


def test_no_events_output_unchanged(tmp_path, monkeypatch):
    o0 = _run(tmp_path, monkeypatch)
    o1 = _run(tmp_path, monkeypatch, {**PLAN, "bs": {**PLAN["bs"], "events": []}})
    assert o0 == o1 and "events" not in o0 and "shares" not in o0["quarters"][0]


@pytest.mark.parametrize("bad", [{"q": "2029Q1", "equity": 1, "what": "x"}, {"q": "2026Q4", "equity": 1},
                                 {"q": "2026Q4", "what": "금액 없음"}, {"q": "2026Q4", "equity": "1", "what": "x"}])
def test_bad_event_stops(tmp_path, monkeypatch, bad):
    with pytest.raises(SystemExit):
        _run(tmp_path, monkeypatch, {**PLAN, "bs": {**PLAN["bs"], "events": [bad]}})


def test_estimate_net_cash_counts_events_once(tmp_path, monkeypatch):
    """현재가 역산 순현금 = −(모델 가치 연도 말 순차입금). bs.events를 net_cash_adj에 또 적으면 멈춘다."""
    d = _base(tmp_path, monkeypatch, {**PLAN, "bs": {**PLAN["bs"], "events": EV[:2]}})
    monkeypatch.setattr(estimate, "DATA", tmp_path)
    monkeypatch.setattr(estimate, "tables", lambda *a: None)
    monkeypatch.setattr(estimate, "plot", lambda *a: None)
    (d / "tech.json").write_text(json.dumps({"기준일": "2026-12-11", "종가": 10000, "상장주식수": 10_000_000}), encoding="utf-8")
    ep = {"years": ["2027"], "value_year": "2027", "discount": 0, "tax": 0.2, "shares_diluted": 10_000_000, "net_cash": 20.0,
          "segments": {"A": {"rev": {"약세": [400], "기본": [400], "강세": [400]}, "opm": {"약세": [-20], "기본": [-20], "강세": [-20]},
                             "value": "psr"}},
          "multiples": {"psr": {"약세": 1, "기본": 2, "강세": 3}}}   # net_cash 20 = −30(3분기 말) + 사건 50(전환) + 0(자기사채)
    (d / "estimate_plan.json").write_text(json.dumps(ep), encoding="utf-8")
    nd = json.loads((d / "model.json").read_text(encoding="utf-8"))["annual"]["2027"]["net_debt_end"]
    assert estimate.run("X")["현재가_역산"]["가치연도말 순현금_억"] == pytest.approx(-nd, abs=0.1)
    (d / "estimate_plan.json").write_text(json.dumps({**ep, "net_cash_adj": {"전환": 50}}), encoding="utf-8")   # 같은 전환을 두 곳에
    with pytest.raises(SystemExit):
        estimate.run("X")


# 4. 영업이익과 지배순이익의 큰 차이: --numbers가 경고(막지 않음)
def _annual(d, rows):
    d.mkdir(exist_ok=True)
    pd.DataFrame(rows, index=pd.Index(list(range(2026 - len(rows), 2026)), name="year")).to_csv(d / "annual.csv")


def test_nonop_gap_warns_with_accounts(tmp_path):
    d = tmp_path / "X"
    _annual(d, [{"rev": 1000.0, "op": 55.0, "ni": 83.0, "ni_ctrl": 84.0},      # 차이 29: 영업이익의 0.5배 이상이지만 매출의 3% 미만 → 조용
                {"rev": 950.0, "op": 8.0, "ni": 97.0, "ni_ctrl": 104.0}])
    (d / "raw").mkdir()
    rows = [("금융수익", 7_630_000_000), ("금융비용", 1_050_000_000), ("법인세비용(수익)", -1_840_000_000), ("매출액", 95_000_000_000)]
    (d / "raw" / "2025_11011.json").write_text(json.dumps({"list": [
        {"sj_div": "CIS", "account_nm": n, "thstrm_amount": str(v)} for n, v in rows]}), encoding="utf-8")
    w = facts_calc.nonop_gap(d)
    assert len(w) == 1 and w[0].startswith("2025년 영업이익 8억원 vs 지배순이익 104억원")
    assert "금융수익 76억원" in w[0] and "법인세비용(수익) -18억원" in w[0] and "매출액" not in w[0]


def test_nonop_gap_quiet(tmp_path):
    d = tmp_path / "X"
    _annual(d, [{"rev": 1000.0, "op": 100.0, "ni": 80.0, "ni_ctrl": 80.0}])
    assert facts_calc.nonop_gap(d) == []
    assert facts_calc.nonop_gap(tmp_path / "없음") == []


# 주식수가 바뀌는 해(2026-12-12): 추정 ROE는 주당 값(연말 주식수 EPS ÷ 해마다 주식수가 다른 BPS 평균)을 섞지 않고
# 지배순이익 ÷ 평균 지배주주지분으로 — 연말 주식수 기준이라는 것은 추정 표 아래 주로 밝힌다
def test_roe_forecast_uses_equity_when_shares_change(tmp_path, monkeypatch):
    plan = {**PLAN, "bs": {**PLAN["bs"], "events": [EV[2]]}}   # 2027Q1 유상증자 100만 주
    d = _base(tmp_path, monkeypatch, plan)
    N = facts_calc.build("X")
    a = json.loads((d / "model.json").read_text(encoding="utf-8"))["annual"]
    want = a["2027"]["ni_ctrl"] / ((a["2027"]["equity_end"] + a["2026"]["equity_end"]) / 2) * 100
    assert N["roe.2027F"]["v"] == pytest.approx(want, abs=0.01)
    assert "연말 주식수" in facts_calc.forecast_note(d)


def test_no_share_note_without_new_shares(tmp_path, monkeypatch):
    d = _base(tmp_path, monkeypatch, {**PLAN, "bs": {**PLAN["bs"], "events": EV[:2]}})
    assert facts_calc.forecast_note(d) == ""


def test_note_when_shares_changed_before_base_quarter(tmp_path, monkeypatch):
    """피엠티(2026 상장): 전년 말 주식수 ≠ 기준 주식수면 첫 추정 연도 EPS가 가중평균이 아님을 주로 밝힌다."""
    d = _base(tmp_path, monkeypatch, PLAN)   # 2025Q4 지배주주지분 1000억원, 기준 주식수 1,000만 주
    (d / "numbers.json").write_text(json.dumps({"bps.2025A": {"v": 20000.0}}), encoding="utf-8")   # → 전년 말 500만 주
    assert "전년 말(5,000,000주)" in facts_calc.forecast_note(d)
    (d / "numbers.json").write_text(json.dumps({"bps.2025A": {"v": 10000.0}}), encoding="utf-8")   # 주식수 그대로
    assert facts_calc.forecast_note(d) == ""

"""빈 값은 0이 아니다 · 부호와 식은 검산으로 정한다."""
import numpy as np
import pandas as pd
import pytest

import dart_q as Q
import model
import valuation


def rows(**v):
    ids = {"rev": ("IS", "ifrs-full_Revenue"), "cogs": ("IS", "ifrs-full_CostOfSales"), "gp": ("IS", "ifrs-full_GrossProfit"),
           "sga": ("IS", "dart_TotalSellingGeneralAdministrativeExpenses"), "op": ("IS", "dart_OperatingIncomeLoss"), "other": ("IS", "dart_OtherGains"),
           "assets": ("BS", "ifrs-full_Assets"), "liab": ("BS", "ifrs-full_Liabilities"), "equity": ("BS", "ifrs-full_Equity")}
    return [{"sj_div": ids[k][0], "account_id": ids[k][1], "account_nm": "기타영업수익" if k == "other" else k, "thstrm_amount": str(int(x * 1e8))} for k, x in v.items()]


def test_sign_is_decided_by_arithmetic():
    assert Q.audit(rows(rev=100, cogs=-60, gp=40, sga=-30, op=10))[:2] == ({"cogs", "sga"}, set())    # 비용을 음수로 적은 회사
    assert Q.audit(rows(rev=380, cogs=170, gp=210, sga=-23, op=233))[:2] == (set(), set())           # 환입으로 정말 음수(033100)
    assert Q.audit(rows(rev=1.56, cogs=-137.73, op=-136.16))[0] == {"cogs"}                          # 총이익 줄이 없는 회사(347850)


def test_unexplained_mismatch_is_blank():
    assert Q.audit(rows(rev=1000, cogs=600, gp=900, sga=100, op=300))[1] == {"cogs", "gp"}
    assert Q.audit(rows(rev=1000, cogs=600, gp=400, sga=100, op=200))[1] == {"sga"}
    flip, blank, gap = Q.audit(rows(rev=1000, cogs=600, gp=400, sga=100, op=350, other=50))          # 삼성SDI: 기타영업손익이 따로 있다
    assert not flip and not blank and gap == 50
    assert Q.audit(rows(assets=1000, liab=400, equity=500))[1] == {"equity", "equity_ctrl"}


def test_runway_needs_capex():
    q = pd.DataFrame({"src": "x CFS", "rev": 1.0, "cash": 100.0, "cfo": -10.0, "capex": [5.0, np.nan, 5.0, 5.0]}, index=["2025Q4", "2026Q1", "2026Q2", "2026Q3"])
    assert valuation.runway(q, 1000)["quarters"] is None
    assert valuation.runway(q.fillna(5.0), 1000)["quarters"] == pytest.approx(6.67)


PLAN = {"base_q": "2026Q3", "quarters": ["2026Q4"], "shares": 1_000_000, "tax_rate": 0.2, "minority_share": 0, "nonop": [0],
        "segments": {"a": {"rev": [100], "opm": [10], "why": "x"}}, "bs": {"da_q": 1, "capex_q": [1]}}


def hist(**kw):
    q = pd.DataFrame({"rev": 100.0, "op": 10.0, "ni": 8.0, "ni_ctrl": 8.0, "cash": 50.0, "liquid": 50.0, "debt": 10.0, "net_debt": -40.0, "equity": 100.0,
                      "equity_ctrl": 100.0, "nwc": 10.0, "cfo": 5.0, "capex": 1.0, "src": "x CFS"}, index=["2026Q1", "2026Q2", "2026Q3"])
    for k, v in kw.items():
        q[k] = v
    return q


@pytest.mark.parametrize("q, plan, word", [
    (hist(op=[10.0, np.nan, 10.0]), {}, "2026Q2"),                       # 확정 분기가 비면 연간이 한 분기 빠진 채 나온다
    (hist(debt=np.nan, net_debt=np.nan), {}, "차입금"),
    (hist(), {"bs": {"capex_q": [1]}}, "da_q"),
    (hist(), {"bs": {"da_q": 1}}, "capex_q"),
])
def test_model_stops_on_blank_input(tmp_path, monkeypatch, q, plan, word):
    monkeypatch.setattr(model, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    q.to_csv(tmp_path / "X" / "quarterly.csv")
    with pytest.raises(SystemExit, match=word):
        model.run("X", {**PLAN, **plan})


def test_model_runs_when_filled(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    hist().to_csv(tmp_path / "X" / "quarterly.csv")
    assert model.run("X", PLAN)["annual"]["2026"]["op"] == 40

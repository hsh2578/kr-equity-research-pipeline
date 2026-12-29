from estimate import cash_path, funding_year


def plan(repay=None):
    return {"years": ["2027", "2028"], "tax": 0.2,
            "segments": {"A": {"rev": {"기본": [100, 100]}, "opm": {"기본": [-50, -50]}, "value": "per"}},
            "cash": {"start": 100, "stub_op": 0, "capex": {"기본": [50, 50]}, "da": [10, 10],
                     "wc_pct_rev": 0.1, "repay": repay or {}, "interest": [0, 0], "dividend": [0, 0]}}


def test_deficit_runs_out_second_year():
    p = plan()
    path = cash_path(p, "기본")
    assert path == [10, -80]
    assert funding_year(p, path) == "2028"


def test_repay_first_year():
    p = plan({"2027": 30})
    path = cash_path(p, "기본")
    assert path[0] == -20
    assert funding_year(p, path) == "2027"


def test_profit_pays_tax_and_no_funding():
    p = plan()
    p["segments"]["A"]["opm"]["기본"] = [50, 50]
    path = cash_path(p, "기본")
    assert path[0] == 100 + 50 * 0.8 + 10 - 50
    assert funding_year(p, path) is None


def test_wc_with_growth():
    p = plan()
    p["segments"]["A"]["rev"]["기본"] = [100, 200]
    p["segments"]["A"]["opm"]["기본"] = [0, 0]
    # 2027: 100+0+10-50-0(rev0=100) ; 2028: +10-50-(100*0.1)
    assert cash_path(p, "기본") == [60, 10]


def test_repay_per_scenario_and_override():
    p = plan({"기본": {"2027": 30}, "약세": {"2027": 99}})
    assert cash_path(p, "기본")[0] == -20
    assert cash_path(p, "기본", {"2027": 0})[0] == 10

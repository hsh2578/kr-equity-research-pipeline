import json

from estimate import cash_path, sens_grid


def plan():
    return {"years": ["2027", "2028"], "value_year": "2028", "tax": 0.2, "net_cash": 0, "shares_diluted": 1e8,
            "multiples": {"per": {"기본": 10}, "psr": {"기본": 5}},
            "segments": {"P": {"rev": {"기본": [100, 100]}, "opm": {"기본": [10, 10]}, "value": "per"},
                         "R": {"rev": {"기본": [10, 20]}, "opm": {"기본": [0, 0]}, "value": "psr"}}}


def test_legacy_psr_grid():
    s = {"row_vals": [100], "col_vals": [5]}
    g = sens_grid(plan(), s, 1.0, 1)["주당가치_원"]
    # PER 부문 100*10%*0.8*10=80 + PSR 100*5=500 → 580억 / 1억주 = 5.8원 → round(-2)=0 ; 단위 키울려 주식수 축소
    p = plan(); p["shares_diluted"] = 1e6
    g = sens_grid(p, s, 1.0, 1)["주당가치_원"]
    assert g == {"5배": {"100억": round(580e8 / 1e6, -2)}}


def test_per_axis_not_double_counted():
    p = plan(); p["shares_diluted"] = 1e6
    s = {"row_axis": {"kind": "mult", "type": "per"}, "col_axis": {"kind": "opm", "seg": "P"},
         "row_vals": [10, 20], "col_vals": [10, 20]}
    g = sens_grid(p, s, 1.0, 1)["주당가치_원"]
    # PER 20배·OPM 20%: P=100*.2*.8*20=320, R=20*5=100 → 420억
    assert g["20%"]["20배"] == round(420e8 / 1e6, -2)
    assert g["10%"]["10배"] == round((80 + 100) * 1e8 / 1e6, -2)


def test_dividend_outflow():
    p = {"years": ["2027"], "tax": 0.2, "segments": {"A": {"rev": {"기본": [100]}, "opm": {"기본": [0]}, "value": "per"}},
         "cash": {"start": 100, "dividend": [30], "capex": {"기본": [0]}, "da": [0], "interest": [0], "wc_pct_rev": 0}}
    assert cash_path(p, "기본") == [70]


def test_clip_small_negative_residual():
    import pandas as pd
    from charts import clip_residual
    q = pd.DataFrame({"a": [100.0, 100.0], "그 외": [-1.0, -30.0]})
    r = clip_residual(q, ["a", "그 외"])
    assert list(r["그 외"]) == [0.0, -30.0] and q["그 외"].iloc[0] == -1.0


def test_capex_outflow_positive():
    from dart_q import outflow
    assert outflow(-5.0) == 5.0 and outflow(5.0) == 5.0 and outflow(None) is None

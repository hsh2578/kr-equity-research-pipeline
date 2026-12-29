"""2단계 Valuation: 밴드(실제 시총·지배 기준·공시 시차)·피어 할인율·판정어 검사·numbers 키, 리뷰 반영 회귀 시험."""
import json

import pandas as pd
import pytest

import dart_q
import facts_calc
import model
import style_lint as sl
import valuation as V


def _q(n=12):
    idx = [f"{y}Q{k}" for y in (2023, 2024, 2025) for k in (1, 2, 3, 4)][:n]
    return pd.DataFrame({"ni": [12.0] * n, "ni_ctrl": [10.0] * n, "equity": [120.0] * n, "equity_ctrl": [100.0] * n,
                         "src": ["분기 CFS"] * n}, index=idx)


def _mc():
    return pd.Series(10.0, index=pd.date_range("2023-01-31", "2025-12-31", freq="ME"))  # 시총 10억원


def test_band_lag_ctrl_basis():
    bs = V.band_series(_q(), _mc())
    assert bs.index[0] >= pd.Timestamp("2023-05-15")                 # 1Q23은 45일 뒤부터
    assert bs.per.dropna().index[0] >= pd.Timestamp("2024-03-30")    # 4Q23(TTM 첫 값)은 사업보고서 90일 뒤부터
    assert round(bs.per.dropna().iloc[-1], 3) == 0.25 and round(bs.pbr.iloc[-1], 2) == 0.1   # 지배순이익 40·지배주주지분 100


def test_stats_excludes_current_month():
    s = pd.Series(range(1, 31), dtype=float)
    st = V.stats(s, 25.0)
    assert st["pct"] == round(24 / 29 * 100, 1) and st["median"] == 15.5 and st["short"] is True
    assert V.stats(s[:20], 10.0) is None


def test_run_peer_discount(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "DATA", tmp_path)
    monkeypatch.setattr(V, "plot", lambda *a: None)
    d = tmp_path / "X"
    d.mkdir()
    (d / "tech.json").write_text(json.dumps({"기준일": "2025-12-31", "상장주식수": 1e6}), encoding="utf-8")
    _q().to_csv(d / "quarterly.csv")
    peers = pd.DataFrame({"종목명": ["A", "B"], "PER": [0.5, 0.5], "PBR": [0.2, None]})
    o = V.run("X", mc=_mc(), peers=peers)
    assert o["peer"]["discount_pbr_%"] == 50.0 and o["peer"]["discount_per_%"] == 50.0


def test_verdict_words():
    N = {"peer.discount_pbr@2026-12-01": {"v": 21.6}, "pbr.band_pct@2026-12-01": {"v": 30.8}}
    assert sl.verdict_words("현재 PBR은 피어 대비 할인되어 있고 밴드 하단에 있다.", N) == []
    msgs = " ".join(sl.verdict_words("현재 PBR은 피어 대비 할증 상태이고 밴드 상단에 있다.", N))
    assert "할인 21.6%" in msgs and "밴드 위치 31%" in msgs
    assert sl.verdict_words("최근 4분기(TTM) 기준 PBR은 피어 대비 할증이다.", N)        # TTM 문장도 본다(리뷰 지적)
    assert sl.verdict_words("KB증권은 PBR이 피어 대비 할증이라고 본다.", N) == []         # 증권사 인용은 뺀다


def _numbers_dir(tmp_path, monkeypatch, asof="2026-12-01"):
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    _q().assign(rev=50.0, op=5.0).to_csv(d / "quarterly.csv")
    (d / "tech.json").write_text(json.dumps({"기준일": asof, "종가": 1000, "상장주식수": 1e6}), encoding="utf-8")
    (d / "valuation.json").write_text(json.dumps({"asof": "2026-12-01", "per_ttm": None,
                                                  "pbr": {"min": 1, "median": 2, "max": 3, "pct": 40.0, "months": 60},
                                                  "peer": {"names": ["A"], "pbr_median": 2.5, "discount_pbr_%": 10.0}}), encoding="utf-8")
    return d


def test_numbers_take_model_and_valuation(tmp_path, monkeypatch):
    d = _numbers_dir(tmp_path, monkeypatch)
    (d / "model_plan.json").write_text("{}", encoding="utf-8")
    (d / "model.json").write_text(json.dumps({"annual": {"2026": {"rev": 300, "op": 30, "opm": 10, "ni_ctrl": 20, "eps": 2000,
                                                                  "bps_end": 15000, "확정분기": 3}}}), encoding="utf-8")
    N = facts_calc.build("X")
    assert N["eps.2026F"]["v"] == 2000 and N["bps.2026F"]["v"] == 15000
    assert N["pbr.band_pct@2026-12-01"]["v"] == 40.0 and N["pbr.band_months@2026-12-01"]["v"] == 60
    assert N["per.TTM@2026-12-01"]["v"] == 10 / 40 and N["pbr@2026-12-01"]["v"] == 0.1      # 지배 기준
    assert facts_calc.fill("{{n:pbr.band_median@2026-12-01}}", N) == "2.0배"
    assert facts_calc.fill("{{d:pbr@2026-12-01-pbr.band_median@2026-12-01|배,1}}", N) == "-1.9배"   # 키 안 날짜의 '-'
    assert facts_calc.fill("{{d:rev.2025Q4-op.2025Q4}}", N) == "+45억원"                              # 기본 단위 = 키 단위
    with pytest.raises(KeyError):
        facts_calc.fill("{{g:op.2025Q4/rev.2099Q1}}", N)
    (d / "model_plan.json").unlink()                                                             # 계획을 지우면 옛 model.json은 안 쓴다
    assert "eps.2026F" not in facts_calc.build("X")


def test_stale_valuation_ignored(tmp_path, monkeypatch):
    _numbers_dir(tmp_path, monkeypatch, asof="2026-12-08")
    assert not any("band" in k or k.startswith("peer.") for k in facts_calc.build("X"))


def test_model_no_double_count(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    q = pd.DataFrame({"rev": [100.0] * 3, "op": [10.0] * 3, "ni": [8.0] * 3, "ni_ctrl": [8.0] * 3, "equity": [500.0] * 3,
                      "equity_ctrl": [450.0] * 3, "cash": [50.0] * 3}, index=["2026Q1", "2026Q2", "2026Q3"])
    q.to_csv(d / "quarterly.csv")
    plan = {"base_q": "2026Q2", "quarters": ["2026Q3", "2026Q4"], "segments": {"A": {"rev": [100, 100], "opm": [10, 10], "why": "x"}},
            "tax_rate": 0.2, "shares": 1_000_000, "bs": {"da_q": 0, "capex_q": [0, 0]}}
    o = model.run("X", plan, q.loc["2026Q2"])
    assert o["annual"]["2026"]["rev"] == 400                                   # 3Q 실적을 추정과 겹쳐 더하지 않는다
    assert any("이미 quarterly.csv에 확정" in c for c in o["checks"])
    assert o["quarters"][0]["equity"] == pytest.approx(450 + 8)                # 기초자본 = 지배주주지분


def test_bonds_summed():
    rows = [{"sj_div": "BS", "account_id": "dart_BondsIssued", "account_nm": "사채", "thstrm_amount": "30000000000"},
            {"sj_div": "BS", "account_id": "dart_ConvertibleBondsNet", "account_nm": "전환사채", "thstrm_amount": "50000000000"}]
    assert dart_q.val(rows, "bonds", "thstrm_amount") == 800


def test_verdict_short_band_and_peer_word():
    N = {"pbr.band_pct@2026-12-01": {"v": 30.0}, "pbr.band_months@2026-12-01": {"v": 26}, "peer.discount_pbr@2026-12-01": {"v": -5.0}}
    assert any("26개월뿐" in m for m in sl.verdict_words("PBR은 밴드 하단에 있다.", N))
    assert sl.verdict_words("PBR은 상장 후 26개월 밴드의 하단에 있다.", N) == []
    assert sl.verdict_words("PBR은 Peer 대비 할인 상태다.", N)                     # 영문 Peer도 본다


def test_model_tax_loss_carryforward(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    plan = {"base_q": "2026Q2", "quarters": ["2026Q3", "2026Q4"], "segments": {"A": {"rev": [100, 100], "opm": [-100, 200], "why": "x"}},
            "tax_rate": 0.2, "shares": 1_000_000, "bs": {"da_q": 0, "capex_q": [0, 0]}}
    last = pd.Series({"equity": 1000.0, "cash": 100.0})
    o = model.run("X", plan, last)
    assert [round(q["ni"], 6) for q in o["quarters"]] == [-100, 180]     # 4분기 세금 = (200 − 3분기 결손 100) × 20%


def test_verdict_peer_within_ten_percent_is_similar():
    N = {"peer.discount_per@2026-12-01": {"v": 4.0}}
    assert any("비슷한 수준" in m for m in sl.verdict_words("PER은 피어 대비 할인 상태다.", N))
    assert sl.verdict_words("PER은 피어와 비슷한 수준이다.", N) == []


def test_forecast_table_from_numbers():
    N = {"rev.2025A": {"v": 100}, "op.2025A": {"v": 10}, "opm.2025A": {"v": 10}, "ni_ctrl.2025A": {"v": -5}, "eps.2025A": {"v": -50},
         "rev.2026F": {"v": 120}, "op.2026F": {"v": 12}, "opm.2026F": {"v": 10}, "ni_ctrl.2026F": {"v": 8}, "eps.2026F": {"v": 80},
         "price@2026-12-01": {"v": 800}, "per.2026F@2026-12-01": {"v": 10.0}, "per.2027F@2026-12-01": {"v": 99.0}}
    t = facts_calc.forecast_table(N)
    assert "| 2025A | 2026F |" in t and "| 매출액(억원) | 100 | 120 |" in t
    assert "| 증감률(%) | - | 흑전 |" in t                 # 지배순이익 적자 → 흑자
    assert "| PER(배) | 적자 | 10.0 |" in t and "99.0" not in t   # 표에 없는 연도 키는 안 쓴다, 적자 연도 PER은 '적자'
    assert facts_calc.forecast_table({"rev.2025A": {"v": 1}}) is None


def test_tables_brokers_summary_and_model(tmp_path, monkeypatch):
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    b = tmp_path / "X"
    b.mkdir()
    pd.DataFrame({"rev": [1.0], "op": [0.1], "opm": [10.0], "src": ["DART"]}, index=["2026Q3"]).to_csv(b / "quarterly.csv")
    (b / "broker_views.md").write_text("목표가 범위\n\n| 증권사 | 의견 | 어조 | 핵심 논리 |\n|---|---|---|---|\n| A | 매수 | 상향 | 긴 설명 |\n\n쟁점 격자\n| x |", encoding="utf-8")
    (b / "model_plan.json").write_text("{}", encoding="utf-8")
    (b / "model.json").write_text('{"quarters": [{"q": "2026Q4", "rev": 10, "op": 2, "opm": 20, "ni_ctrl": 1.5}]}', encoding="utf-8")
    T = facts_calc.tables("X")
    assert T["brokers_summary"] == "| 증권사 | 의견 |\n| --- | --- |\n| A | 매수 |" or T["brokers_summary"].splitlines()[2] == "| A | 매수 |"
    assert "어조" not in T["brokers_summary"] and "쟁점" not in T["brokers_summary"]
    assert "| (억원) | 2026Q4F |" in T["model"] and "| 영업이익률(%) | 20.0 |" in T["model"]


def test_fill_fixes_josa_after_unit():
    N = {"op.2026F": {"v": 2181, "unit": "억원"}, "per.TTM@d": {"v": 21.4, "unit": "배"}, "x": {"v": 12.0, "unit": "%"}}
    f = lambda s: facts_calc.fill(s, N)  # noqa: E731
    assert f("이익 {{n:op.2026F}}를 예상") == "이익 2,181억원을 예상"
    assert f("PER {{n:per.TTM@d}}은 높다") == "PER 21.4배는 높다"
    assert f("{{n:per.TTM@d}}이다") == "21.4배이다"          # 뒤가 한글이면(서술격) 건드리지 않는다
    assert f("비중 {{n:x}}가 된다") == "비중 12.0%가 된다"


def test_strip_filled_keeps_number_boundaries():
    import verify_numbers as V
    out = V.strip_filled("치환 3억원, 손으로 쓴 13억원과 19.0배", ["3억원", "9.0배"])
    assert "13억원" in out and "19.0배" in out and "치환  ," in out


def test_runway_burn_and_psr():
    q = pd.DataFrame({"cash": [100.0, 90, 80, 70], "st_dep": [None, None, None, 30.0], "rev": [5.0, 5, 5, 5],
                      "cfo": [-10.0, -12, -8, -10], "capex": [2.0, 2, 2, 2], "src": ["분기 CFS"] * 4},
                     index=["2025Q4", "2026Q1", "2026Q2", "2026Q3"])
    r = V.runway(q, 400.0)
    assert r["cash"] == 100 and r["burn_q"] == 12 and r["quarters"] == pytest.approx(100 / 12, abs=0.01)   # 70 + 30, (12+14+10+12)/4
    assert r["psr"] == 20.0                                                                         # 400 ÷ 20
    ok = V.runway(q.assign(cfo=10.0, rev=0.0), 400.0)
    assert ok["quarters"] is None and "해당 없음" in ok["note"] and ok["psr"] is None              # 현금 소진이 아님·매출 0
    assert r["quarters_ex"] is None                                                                 # 유입 분기가 없으면 따로 안 센다
    one = V.runway(q.assign(cfo=[-10.0, 20, -8, -10]), 400.0)                                       # 기술이전 선급금 같은 유입 분기 하나
    assert one["inflow_quarters"] == ["2026Q1"] and one["burn_q_ex"] == pytest.approx(34 / 3, abs=0.01)
    assert one["quarters_ex"] == pytest.approx(100 / (34 / 3), abs=0.01) and one["quarters_ex"] < one["quarters"]


def test_nav_and_discount_history():
    idx = pd.date_range("2023-12-29", periods=37, freq="BME")
    hold = pd.Series(60.0, index=idx)
    sub = {"S": pd.Series(200.0, index=idx)}
    sub["S"].iloc[:12] = 100.0
    q = pd.DataFrame({"net_debt": [-10.0], "src": ["분기 CFS"]}, index=["2026Q3"])
    vp = {"listed": [{"code": "S", "name": "자회사", "stake": 50}], "unlisted": [{"name": "U", "value": 30, "basis": "장부가", "src": "x"}]}
    n = V.nav(vp, q, hold, sub)
    assert n["total"] == 100 + 30 + 10 and "연결" in n["net_cash_basis"]                         # 200×50% + 30 + 순현금 10
    assert n["discount_%"] == pytest.approx((1 - 60 / 140) * 100, abs=0.01)
    h = n["history"]
    assert h["months"] == 36 and h["min"] == pytest.approx((1 - 60 / 90) * 100, abs=0.01)         # 자회사 100일 때 NAV 90
    assert "같은 지분율" in n["note"]
    sep = V.nav({**vp, "net_cash": {"value": 5, "src": "3Q26 별도 BS"}}, q, hold, sub)
    assert sep["net_cash"] == 5 and "별도" in sep["net_cash_basis"]


def test_run_without_method_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "DATA", tmp_path)
    monkeypatch.setattr(V, "plot", lambda *a: None)
    d = tmp_path / "X"
    d.mkdir()
    (d / "tech.json").write_text(json.dumps({"기준일": "2025-12-31", "상장주식수": 1e6}), encoding="utf-8")
    _q().to_csv(d / "quarterly.csv")
    o = V.run("X", mc=_mc(), peers=pd.DataFrame())
    assert set(o) == {"asof", "mcap_basis", "denominator", "per_ttm", "pbr"}                 # method 없음 = band, 키 그대로
    (d / "kpi_plan.json").write_text(json.dumps({"valuation": {"method": "runway"}}), encoding="utf-8")
    o = V.run("X", mc=_mc(), peers=pd.DataFrame())
    assert o["method"] == "runway" and "runway" in o and o["pbr"] is not None                   # 밴드는 그대로 두고 덧붙인다


def test_run_unknown_method_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "DATA", tmp_path)
    monkeypatch.setattr(V, "plot", lambda *a: None)
    d = tmp_path / "X"
    d.mkdir()
    (d / "tech.json").write_text(json.dumps({"기준일": "2025-12-31", "상장주식수": 1e6}), encoding="utf-8")
    _q().to_csv(d / "quarterly.csv")
    (d / "kpi_plan.json").write_text(json.dumps({"valuation": {"method": "runaway"}}), encoding="utf-8")
    with pytest.raises(SystemExit, match=r"\[중단\]"):                                        # 오타가 조용히 band로 지나가지 않게
        V.run("X", mc=_mc(), peers=pd.DataFrame())


def test_numbers_runway_nav_keys_and_loss_per(tmp_path, monkeypatch):
    d = _numbers_dir(tmp_path, monkeypatch)
    v = json.loads((d / "valuation.json").read_text(encoding="utf-8"))
    v.update({"method": "nav", "runway": {"cash": 100, "burn_q": 12, "quarters": 8.33, "psr": 20.0, "cash_q": "2025Q4", "cash_cols": ["cash"], "burn_quarters": ["2025Q1", "2025Q4"]},
              "nav": {"total": 140, "listed_total": 100, "unlisted_total": 30, "net_cash": 10, "net_cash_basis": "연결", "discount_%": 57.1, "hold_mcap": 60, "note": "같은 지분율 가정",
                      "listed": [{"code": "S", "name": "자회사", "stake": 50, "mcap": 200, "value": 100}],
                      "history": {"avg": 40.0, "min": 30.0, "max": 60.0, "pct": 90.0, "months": 37}}})
    (d / "valuation.json").write_text(json.dumps(v), encoding="utf-8")
    N = facts_calc.build("X")
    a = "@2026-12-01"
    assert N["runway.quarters" + a]["v"] == 8.33 and N["nav.total" + a]["v"] == 140 and N["nav.discount" + a]["v"] == 57.1
    assert N["nav.discount_avg3y" + a]["v"] == 40.0 and N["nav.listed.S" + a]["v"] == 100
    t = facts_calc.forecast_table({"rev.2025A": {"v": 10}, "ni_ctrl.2025A": {"v": -5}, "eps.2025A": {"v": -50},
                                   "rev.2026F": {"v": 12}, "ni_ctrl.2026F": {"v": -3}, "eps.2026F": {"v": -30}, "price@2026-12-01": {"v": 800}})
    assert "| PER(배) | 적자 | 적자 |" in t


def test_psr_needs_consecutive_quarters():
    import inspect
    assert "sq[-1] - sq[0] == 3" in inspect.getsource(facts_calc)


def test_fill_fixes_ro_euro_after_unit():
    """2026-12-09 두산테스나: '990억원로'가 6곳 — '로/으로'는 받침이 있고 ㄹ이 아닐 때만 '으로'."""
    N = {"op": {"v": 990, "unit": "억원"}, "pe": {"v": 18.5, "unit": "배"}, "x": {"v": 12.0, "unit": "%"},
         "p": {"v": 68700, "unit": "원"}, "y": {"v": 4.3, "unit": "년"}, "m": {"v": 61, "unit": "개월"}, "one": {"v": 21, "unit": "배"}}
    f = lambda s: facts_calc.fill(s, N)  # noqa: E731
    assert f("영업이익은 {{n:op}}로 늘어날") == "영업이익은 990억원으로 늘어날"
    assert f("{{n:op}}으로 늘어날") == "990억원으로 늘어날"
    assert f("PER {{n:pe}}으로 낮다") == "PER 18.5배로 낮다"
    assert f("비중은 {{n:x|%,0}}으로") == "비중은 12%로"       # '퍼센트'는 받침 없음
    assert f("{{n:x|%,0}}으로써") == "12%으로써"              # 뒤가 한글이면 건드리지 않는다
    assert f("{{n:m}}로 길다") == "61개월로 길다"              # ㄹ 받침은 '로'
    assert f("{{n:y|년,1}}로") == "4.3년으로"
    assert f("{{g:op/p}}으로").endswith("%로")                # 증감률 '%' 뒤도 같다


def test_josa_reads_trailing_digit():
    assert facts_calc.josa("7", "로") == "로" and facts_calc.josa("8", "로") == "로"     # 칠·팔은 ㄹ 받침
    assert facts_calc.josa("3", "로") == "으로" and facts_calc.josa("2", "로") == "로"
    assert facts_calc.josa("12%", "은") == "는" and facts_calc.josa("5%", "이") == "가"  # '퍼센트'로 읽는다

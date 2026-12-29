"""model.py 회계 뼈대: 합산·지분법·세금·자본/현금 연결."""
import pandas as pd
import pytest

import model

LAST = pd.Series({"equity": 1000.0, "cash": 200.0, "nwc": 100.0})
PLAN = {"base_q": "2026Q3", "quarters": ["2026Q4", "2027Q1", "2027Q2", "2027Q3", "2027Q4"],
        "segments": {"A": {"rev": [100] * 5, "opm": [10] * 5, "why": "x"}, "B": {"rev": [50] * 5, "opm": [-10] * 5, "why": "y"}},
        "nonop": [0] * 5, "equity_method": {"관계사": {"ni": [20] * 5, "share": 0.5}}, "tax_rate": 0.2, "minority_share": 0.1,
        "shares": 10_000_000, "dividend": {"2027": 10}, "bs": {"da_q": 5, "capex_q": [5] * 5, "nwc_days": 60}}


def test_chain(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    o = model.run("X", PLAN, LAST)
    q = o["quarters"][0]
    assert q["op"] == 5 and q["equity_method"] == 10 and q["pbt"] == 15
    assert q["ni"] == pytest.approx(15 - 5 * 0.2)          # 세금은 지분법 제외 이익에만
    assert q["ni_ctrl"] == pytest.approx(14 * 0.9)
    assert o["checks"] == []
    a = o["annual"]["2027"]
    assert a["rev"] == 600 and a["op"] == 20 and a["opm"] == pytest.approx(3.33, abs=0.01)
    assert o["quarters"][1]["dividend"] == 10              # 결산 배당은 1분기


def test_incomplete_year_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    bad = {**PLAN, "quarters": PLAN["quarters"][:3]}
    bad["segments"] = {k: {**v, "rev": v["rev"][:3], "opm": v["opm"][:3]} for k, v in PLAN["segments"].items()}
    with pytest.raises(SystemExit):
        model.run("X", bad, LAST)


def test_xlsx_formulas_match(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    o = model.run("X", PLAN, LAST)
    f = tmp_path / "m.xlsx"
    model.to_xlsx(f, PLAN, o)
    import openpyxl
    ws = openpyxl.load_workbook(f)["추정"]
    assert ws["C2"].font.color.rgb.endswith("0000FF") and ws["C6"].value == "=C2+C4"   # 가정 파랑, 매출 = 부문 합 수식
    assert ws["C7"].value == "=C2*C3/100+C4*C5/100"
    d = model.check_xlsx(f)  # 엑셀이 있으면 재계산 값이 파이썬과 같아야 한다
    assert d is None or d < 0.01


COST = {"base_q": "2026Q3", "quarters": ["2026Q4", "2027Q1", "2027Q2", "2027Q3", "2027Q4"],
        "cost": {"var_pct": 10, "why": "회귀"},
        "segments": {"기존": {"rev": [100] * 5, "fixed_q": [20] * 5, "da_q": [30, 28, 26, 24, 22], "why": "x"},
                     "신규": {"rev": [0, 40, 40, 40, 40], "fixed_q": [0, 5, 5, 5, 5], "why": "y",
                            "assets": [{"name": "신규 장비", "amount": 80, "start": "2027Q1", "first": 0.5, "life_y": 5}]}},
        "nonop": [0] * 5, "tax_rate": 0.2, "shares": 10_000_000,
        "bs": {"capex_q": [200, 0, 0, 0, 0], "nwc_days": 0, "min_cash": 50, "borrow_rate": 0.04},
        "sens": [{"name": "신규 1분기 지연", "shift_q": {"신규": 1}}, {"name": "내용연수 4년", "life_y": {"신규 장비": 4}}]}


def test_cost_mode(tmp_path, monkeypatch):
    """S1: 영업이익 = 매출 × (1 − 변동비율) − 고정 현금비 − 감가상각(자산 정액, 첫 분기 비율). 감가상각 = 현금흐름과 같은 값."""
    monkeypatch.setattr(model, "DATA", tmp_path)
    o = model.run("X", COST, LAST)
    q0, q1 = o["quarters"][0], o["quarters"][1]
    assert q0["op"] == pytest.approx(100 * 0.9 - 20 - 30)
    assert q1["da"] == pytest.approx(28 + 80 / 5 / 4 * 0.5)
    assert q1["op"] == pytest.approx(140 * 0.9 - 25 - q1["da"])
    seg = o["cost"]["seg_annual"]["2027"]["segments"]["신규"]
    assert seg["op"] == pytest.approx(seg["contrib"] - seg["fixed"] - seg["da"])
    assert o["cost"]["seg_annual"]["2027"]["da_parts"]["신규 장비"] == pytest.approx(4 * 3.5)


def test_revolver_keeps_min_cash(tmp_path, monkeypatch):
    """S3: 분기 말 현금이 최소 현금 아래면 차입하고, 순차입금에 차입이 들어간다."""
    monkeypatch.setattr(model, "DATA", tmp_path)
    last = pd.Series({"equity": 1000.0, "cash": 100.0, "nwc": 0.0, "debt": 500.0, "net_debt": 400.0})
    o = model.run("X", COST, last)
    q0 = o["quarters"][0]
    assert q0["cash_pre"] < 50 and q0["cash"] == pytest.approx(50) and q0["borrow"] == pytest.approx(50 - q0["cash_pre"])
    assert all(r["cash_pre"] == pytest.approx(r["cash"] - r["borrow"]) for r in o["quarters"])
    assert o["quarters"][1]["interest_add"] == pytest.approx(q0["borrow"] * 0.04 / 4)
    a = o["annual"]["2027"]
    assert a["net_debt_end"] == pytest.approx(400 - (a["cash_end"] - 100) + a["borrow_end"])
    assert a["debt_end"] == pytest.approx(500 + a["borrow_end"])


def test_sens_reruns_model(tmp_path, monkeypatch):
    """M4: 민감도는 같은 모델을 다시 돌린 값 — 지연은 매출만 빠지고 감가상각은 그대로, 내용연수 단축은 영업이익만 준다."""
    monkeypatch.setattr(model, "DATA", tmp_path)
    o = model.run("X", COST, LAST)
    d = {s["name"]: s["delta"]["2027"] for s in o["sens"]}
    assert d["신규 1분기 지연"]["rev"] == -40 and d["신규 1분기 지연"]["op"] == pytest.approx(-36, abs=0.1)
    assert d["내용연수 4년"]["rev"] == 0 and d["내용연수 4년"]["op"] == pytest.approx(-(80 / 16 - 80 / 20) * 3.5, abs=0.1)


def test_cost_xlsx(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    o = model.run("X", COST, LAST)
    f = tmp_path / "c.xlsx"
    model.to_xlsx(f, COST, o)
    import openpyxl
    ws = openpyxl.load_workbook(f)["추정"]
    assert ws["C11"].value == "=C2*(1-C3/100)-C4-C5+C6*(1-C7/100)-C8-C9"
    d = model.check_xlsx(f)
    assert d is None or d < 0.01


def test_sens_da_add_and_ramp(tmp_path, monkeypatch):
    """2026-12-09 두산테스나 이중계산 수정: 기존 자산 상각을 분기 고정액만큼 더하는 민감도(da_add_q)와
    양산 초기 분기 매출만 줄이는 민감도(rev_mult_q) — 매출은 그대로이거나 그 분기만 줄고, 감가상각·고정비는 그대로."""
    monkeypatch.setattr(model, "DATA", tmp_path)
    p = {**COST, "sens": [{"name": "상각 추가", "da_add_q": {"기존": 3}},
                          {"name": "램프업", "rev_mult_q": {"신규": [1, 0.5, 0.75, 1, 1]}}]}
    o = model.run("X", p, LAST)
    d = {s["name"]: s["delta"]["2027"] for s in o["sens"]}
    assert d["상각 추가"]["rev"] == 0 and d["상각 추가"]["op"] == pytest.approx(-12, abs=0.1)
    assert d["램프업"]["rev"] == pytest.approx(-30) and d["램프업"]["op"] == pytest.approx(-27, abs=0.1)


def test_missing_base_nwc_uses_nwc0_or_stops(tmp_path, monkeypatch):
    """매입채무를 합산으로만 공시해 nwc가 빈칸이면 운전자본 변화가 말없이 0이 됐다 — bs.nwc0을 쓰고, 없으면 멈춘다."""
    monkeypatch.setattr(model, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    want = model.run("X", PLAN, LAST)["quarters"]
    got = model.run("X", {**PLAN, "bs": {**PLAN["bs"], "nwc0": 100.0}}, LAST.drop("nwc"))["quarters"]
    assert got == want
    with pytest.raises(SystemExit, match="nwc0"):
        model.run("X", PLAN, LAST.drop("nwc"))

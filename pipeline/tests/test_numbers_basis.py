"""2026-12-08 코드 지도 5절 H1~H6·8절 S1·S2: 숫자 기준 하나(시총·연간 확정 실적·model.json 판정), 수집기 조용한 실패 → 종료코드."""
import json

import pandas as pd
import pytest

import charts
import facts_calc


def _q(d, rev=(20.0, 25.0, 25.0, 30.0), ni_ctrl=(1.0, 1.0, 1.0, 1.0)):
    q = pd.DataFrame({"src": ["x CFS"] * 4, "rev": list(rev), "op": [2.0] * 4, "ni_ctrl": list(ni_ctrl)},
                     index=[f"2025Q{i}" for i in (1, 2, 3, 4)])
    q.index.name = "q"
    q.to_csv(d / "quarterly.csv")


# ---- S1 시총 기준: 상장주식수(자사주 포함, KRX 시총과 같다). 희석은 별도 키 ----

def test_mcap_is_listed_shares():
    assert facts_calc.mcap({"종가": 10000, "상장주식수": 1_000_000}) == 100
    assert facts_calc.mcap({"종가": 10000}) is None


def test_estimate_uses_listed_mcap_and_keeps_diluted_separately(tmp_path, monkeypatch):
    import estimate
    monkeypatch.setattr(estimate, "DATA", tmp_path)
    monkeypatch.setattr(estimate, "plot", lambda *a: None)
    d = tmp_path / "X"
    d.mkdir()
    p = {"years": ["2027", "2028"], "value_year": "2028", "discount": 0.1, "tax": 0.2, "shares_diluted": 2_000_000, "net_cash": 50,
         "segments": {"A": {"rev": {"약세": [100, 100], "기본": [150, 200], "강세": [200, 400]},
                            "opm": {"약세": [0, 0], "기본": [10, 10], "강세": [20, 20]}, "value": "per"}},
         "multiples": {"per": {"약세": 10, "기본": 12, "강세": 15}}}
    (d / "estimate_plan.json").write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    (d / "tech.json").write_text(json.dumps({"기준일": "2026-12-07", "종가": 10000, "상장주식수": 1_000_000}), encoding="utf-8")
    r = estimate.run("X")["현재가_역산"]
    assert r["시총_억"] == 100                       # numbers.json mcap@와 같은 값(상장주식수)
    assert r["시총_희석_억"] == 200                  # 희석은 따로
    assert r["필요 EV_억"] == pytest.approx(100 * 1.1 ** 2 - 50, abs=0.1)


# ---- S1 연간 확정 실적: 사업보고서(annual.csv) 우선, 빈 값만 분기 합 ----

def test_annual_report_first_in_facts_calc_and_charts(tmp_path):
    _q(tmp_path)                                                     # 분기 합 rev 100, ni_ctrl 4
    pd.DataFrame({"rev": [110.0], "op": [8.0], "ni_ctrl": [None]}, index=pd.Index(["2025"], name="year")).to_csv(tmp_path / "annual.csv")
    _, full, flow, _, _ = facts_calc.annual_frames(tmp_path, 5)
    assert full == ["2025"]
    assert flow.at["2025", "rev"] == 110                             # 사업보고서 값
    assert flow.at["2025", "ni_ctrl"] == 4                           # 사업보고서에 없는 값은 분기 합
    assert charts.annual_actual(tmp_path).at["2025", "rev"] == 110   # 도표와 표가 같은 숫자


def test_annual_frames_ignores_model_without_plan(tmp_path):
    _q(tmp_path)
    (tmp_path / "model.json").write_text(json.dumps({"annual": {"2026": {"rev": 1}}}), encoding="utf-8")
    assert facts_calc.annual_frames(tmp_path, 5)[4] == {}            # 계획을 지운 옛 model.json은 안 쓴다
    (tmp_path / "model_plan.json").write_text("{}", encoding="utf-8")
    assert facts_calc.annual_frames(tmp_path, 5)[4] == {"2026": {"rev": 1}}


# ---- S2 조용한 실패 → 종료코드 ----


def test_note_tables_reconcile_mismatch_exits_1(monkeypatch):
    import note_tables
    monkeypatch.setattr(note_tables, "reconcile", lambda code: ["판관비 2025Q3: 주석 10.0 vs 재무 12.0"])
    assert note_tables.main(["X"]) == 1
    monkeypatch.setattr(note_tables, "reconcile", lambda code: [])
    assert note_tables.main(["X"]) == 0


def test_dart_q_check_failure_exits_1(monkeypatch):
    import dart_q
    d = pd.DataFrame({k: [1.0] for k in ("rev", "op", "opm", "rev_ttm", "op_ttm", "cfo", "capex", "net_debt", "inv")}, index=["2025Q3"])
    monkeypatch.setattr(dart_q, "build", lambda *a: (d, [{"year": 2025, "item": "rev", "diff": 3.0}], {"code": "X"}))
    assert dart_q.main(["X"]) == 1
    monkeypatch.setattr(dart_q, "build", lambda *a: (d, [{"year": 2025, "item": "rev", "diff": 0.1}], {"code": "X"}))
    assert dart_q.main(["X"]) == 0


# ---- H6 verify_numbers: 숫자 0개 ----

def test_verify_numbers_no_rows(tmp_path, monkeypatch):
    import importlib.util  # market_data가 sys.path 앞에 넣는 vibecoding/scripts에도 verify_numbers.py가 있다 — 파일로 직접 읽는다
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("hg_verify_numbers", Path(facts_calc.__file__).with_name("verify_numbers.py"))
    verify_numbers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify_numbers)
    monkeypatch.setattr(verify_numbers, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    (d / "report.md").write_text("# 제목\n\n숫자가 없는 본문.\n", encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"name": "없는회사"}), encoding="utf-8")
    assert verify_numbers.check("X") == []
    assert (d / "verify_trace.csv").read_text(encoding="utf-8-sig").startswith("숫자,판정,출처,문맥")
    assert verify_numbers.main(["X"]) == 0

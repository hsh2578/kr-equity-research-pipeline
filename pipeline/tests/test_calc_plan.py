"""2026-12-08 덕산네오룩스 가벼운 판: 애널리스트 자체 계산(신규수주 역산 등)을 calc_plan.json → numbers.json calc.키로 넣는 길."""
import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

import facts_calc


def _setup(tmp_path, monkeypatch, plan):
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    q = pd.DataFrame({"src": ["x CFS"] * 2, "rev": [300.0, 400.0], "op": [30.0, 40.0], "equity": [900.0, 950.0]}, index=["2025Q3", "2025Q4"])
    q.index.name = "q"
    q.to_csv(d / "quarterly.csv")
    (d / "calc_plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    return d


PLAN = {"new_orders.2025": {"식": "end - begin + sales", "단위": "억원", "설명": "신규수주 역산",
                            "항": {"end": {"v": 3500, "src": "D-12 사업보고서 수주잔고 기말"},
                                  "begin": {"v": 470, "src": "D-08 사업보고서 수주잔고 기초"},
                                  "sales": "rev.2025Q4"}}}


def test_calc_plan_goes_into_numbers(tmp_path, monkeypatch):
    d = _setup(tmp_path, monkeypatch, PLAN)
    N = facts_calc.build("X")
    x = N["calc.new_orders.2025"]
    assert x["v"] == 3500 - 470 + 400 and x["unit"] == "억원"      # 코드가 계산(손으로 쓴 결과값을 믿지 않는다)
    assert x["src"].startswith("자체 계산(end - begin + sales;")
    assert "D-12" in x["src"] and "rev.2025Q4" in x["src"] and "신규수주 역산" in x["src"]
    assert "calc.new_orders.2025" in json.loads((d / "numbers.json").read_text(encoding="utf-8"))
    assert facts_calc.fill("신규수주 {{n:calc.new_orders.2025}}를 받았다", N) == "신규수주 3,430억원을 받았다"


@pytest.mark.parametrize("bad", [
    {"k": {"식": "a - b", "단위": "억원", "항": {"a": "rev.2099Q1", "b": "rev.2025Q4"}}},   # numbers.json에 없는 키
    {"k": {"식": "a - b", "단위": "억원", "항": {"a": {"v": 1}, "b": "rev.2025Q4"}}},       # 원문 값인데 출처 ID 없음
    {"k": {"식": "a - c", "단위": "억원", "항": {"a": "rev.2025Q4"}}},                       # 식에 정의 안 된 항
    {"k": {"식": "a.__class__", "단위": "억원", "항": {"a": "rev.2025Q4"}}},                 # 사칙연산 밖
])
def test_calc_plan_rejects_bad_plan(tmp_path, monkeypatch, bad):
    _setup(tmp_path, monkeypatch, bad)
    with pytest.raises(SystemExit):
        facts_calc.build("X")


def test_verify_numbers_passes_calc_placeholder(tmp_path, monkeypatch):
    d = _setup(tmp_path, monkeypatch, PLAN)
    N = facts_calc.build("X")
    log = []
    (d / "report.md").write_text(facts_calc.fill("올해 신규수주는 {{n:calc.new_orders.2025}}이다.\n", N, log=log), encoding="utf-8")
    (d / "filled_values.json").write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")   # style_lint.join_body와 같게
    (d / "meta.json").write_text(json.dumps({"name": "없는회사"}), encoding="utf-8")
    spec = importlib.util.spec_from_file_location("hg_verify_numbers", Path(facts_calc.__file__).with_name("verify_numbers.py"))
    vn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vn)
    monkeypatch.setattr(vn, "DATA", tmp_path)
    assert not [r for r in vn.check("X") if r["판정"] == "출처없음"]
    assert vn.main(["X"]) == 0


def test_old_asset_da_is_annual(tmp_path, monkeypatch):
    """2026-12-09 두산테스나 심사 C1: calc_plan에 model.json '기존 자산' 상각을 손으로 옮기며 확정 분기(1~3Q) 몫을 빠뜨려
    '기존 자산 상각 2027년 -848억원 감소'가 나왔다. 기존 자산 연간 상각(확정 분기 + 부문 '기존 자산')을 numbers 키로 내준다 — 부록 da_parts 표와 같은 합."""
    d = _setup(tmp_path, monkeypatch, {})
    (d / "model_plan.json").write_text("{}", encoding="utf-8")
    sa = {"2026": {"da_parts": {"확정 분기": 1106.1, "기존 테스트 기존 자산": 390.4, "LPU 장비": 63.6}},
          "2027": {"da_parts": {"기존 테스트 기존 자산": 1238.7, "LPU 장비": 381.8}}}
    (d / "model.json").write_text(json.dumps({"annual": {}, "quarters": [], "cost": {"seg_annual": sa}}, ensure_ascii=False), encoding="utf-8")
    N = facts_calc.build("X")
    assert N["da_old.2026F"]["v"] == pytest.approx(1496.5)
    assert N["da_old.2027F"]["v"] == pytest.approx(1238.7)

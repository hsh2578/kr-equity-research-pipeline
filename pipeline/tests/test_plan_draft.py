"""추정 입력 초안: 과거 값만 채우고 판단 칸은 '채우기'로 남기며, 남아 있으면 계산 전에 멈춘다."""
import json

import kpi_check
import plan_draft
import research


def _base(tmp_path, code="000000"):
    b = tmp_path / code
    (b / "deep").mkdir(parents=True)
    (b / "quarterly.csv").write_text(
        "q,rev,op,opm,debt,liquid,net_debt,nwc,rev_ttm\n2026Q2,100,5,5,50,30,20,40,390\n2026Q3,110,8,7.3,50,35,15,45,400\n", encoding="utf-8")
    (b / "tech.json").write_text('{"상장주식수": 1000}', encoding="utf-8")
    (b / "biz_quarterly.csv").write_text(",보냉재,기준변경\n2026Q3,90.5,\n", encoding="utf-8")
    (b / "deep" / "analyst_primary.md").write_text("## 사업 구성\n- 부문: 보냉재 | 매출 비중 90% | 키워드: LNG\n- 부문: 가스 | 매출 비중 10% | 키워드: 냉매\n", encoding="utf-8")
    (b / "deep" / "skim_1.md").write_text("## 핵심 변수 후보\n이름 | 왜 | 근거\n1. 수주잔고 | a | b\n2. 원재료(MDI) | a | b\n\n## 다른 절\n3. 아님 | x\n", encoding="utf-8")
    (b / "broker_views.json").write_text(json.dumps({"brokers": [{"증권사": "가", "날짜": "2026-11-01", "추정": {
        "2026E": {"매출": 1, "영업이익": 1}, "2027E": {"매출": 500, "영업이익": 40}, "2028E": {"매출": "없음", "영업이익": "없음"}}}]}), encoding="utf-8")
    return b


def test_draft_fills_facts_only(tmp_path):
    b = _base(tmp_path)
    k, m, e = plan_draft.build(b).values()
    assert m["base_q"] == "2026Q3" and m["quarters"][0] == "2026Q4" and m["quarters"][-1] == "2028Q4" and len(m["quarters"]) == 9
    assert m["segments"]["보냉재"]["rev_prev"] == 90.5 and "rev_prev" not in m["segments"]["가스"]
    assert m["segments"]["보냉재"]["rev"] == plan_draft.TODO and m["shares"] == 1000
    assert e["net_cash"] == -15.0 and [x["값"] for x in e["brokers"]] == ["500억·40억원"]
    assert "da_hist" not in m["bs"] and e["cash"]["capex"]["강세"] == plan_draft.TODO   # FnGuide 값이 없으면 지어내지 않는다
    (b / "fnguide.json").write_text(json.dumps({"감가상각": {"2026Q1": 3, "2026Q2": 4, "2026Q3": 5.5}}), encoding="utf-8")
    assert plan_draft.build(b)["model_plan.json"]["bs"]["da_hist"] == {"2026": 12.5}
    assert k["cross_check"]["agent_list"] == ["수주잔고", "원재료(MDI)"]


def test_year_end_base(tmp_path):
    b = _base(tmp_path)
    f = b / "quarterly.csv"
    f.write_text(f.read_text(encoding="utf-8").replace("2026Q3", "2026Q4"), encoding="utf-8")
    m = plan_draft.build(b)["model_plan.json"]
    assert m["quarters"][0] == "2027Q1" and len(m["quarters"]) == 8


def test_unfilled_draft_stops_and_existing_kept(tmp_path, monkeypatch, capsys):
    b = _base(tmp_path)
    for mod in (plan_draft, kpi_check, research):
        monkeypatch.setattr(mod, "DATA", tmp_path)
    (b / "estimate_plan.json").write_text('{"years": []}', encoding="utf-8")
    plan_draft.main("000000")
    assert (b / "estimate_plan.json").read_text(encoding="utf-8") == '{"years": []}'
    assert "채우기" in kpi_check.check("000000", True)[0]
    assert research.numbers("000000") is False
    assert "채우기" in capsys.readouterr().out

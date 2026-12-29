import json

import pytest

import kpi_check

WHY = "가동률에 묶여 따로 볼 필요가 적다고 판단"
CHANGES = ("# 상위\n| 표 | 항목 | 값 |\n|---|---|---:|\n| 재고자산 | 원재료 | 75 |\n| 연구개발비 | 매출액 | 233 |\n"
           "| 판관비 | 기타 | 10 |\n| 주요 고객 | A사外 | 146 |\n")


def put(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def d(tmp_path, monkeypatch):
    monkeypatch.setattr(kpi_check, "DATA", tmp_path)
    b = tmp_path / "X"
    put(b / "meta.json", {"name": "테스트"})
    put(b / "tech.json", {"기준일": "2026-12-01"})
    put(tmp_path / "reports" / "테스트" / "index.json",
        [{"kind": "company", "date": "2026-01-01"}, {"kind": "company", "date": "2026-02-01"}, {"kind": "industry", "date": "2026-01-01"}])
    put(b / "deep" / "r.md", "| 가동률 | 40% |\n- 2028 가동률 10% 가정\n- ASP 70만원\n- 모터 단가 20만원\n- 매출 늘었다\n")
    put(b / "report.md", "# 제목\n\n공장 가동률은 3분기 42%로 낮다.\n\n| 판매 단가 | 70만원 |\n")
    put(b / "chart_plan.json", {"charts": [{"id": "13_capacity", "kpi": "util"}], "captures": []})
    put(b / "charts" / "13_capacity.png", "x")
    plan = {"model": ["물량×단가형"],
            "kpis": [{"id": "util", "name": "가동률", "aliases": [], "selected": True},
                     {"id": "asp", "name": "판매 단가", "aliases": ["ASP"], "selected": False, "why_not": ""}],
            "cross_check": {"agent_list": ["가동률과 고정비"], "resolved": ""},
            "questions": [{"q": "공장 가동률이 언제 손익분기를 넘나", "kpis": ["util"]}, {"q": "고정비 부담이 언제 줄어드나", "kpis": ["util"]}]}
    put(b / "kpi_plan.json", plan)
    return b, plan


def probs(b, plan):
    put(b / "kpi_plan.json", plan)
    return kpi_check.check("X")


def test_broker_drivers_from_notes(d):
    assert set(kpi_check.broker_drivers("X")) == {"가동률", "단가(ASP)"}


def test_baseline_unselected_without_reason(d):
    assert len(kpi_check.check("X")) == 1


def test_reason_given_passes(d):
    b, plan = d
    plan["kpis"][1]["why_not"] = WHY
    assert probs(b, plan) == []


def test_short_or_reused_why_and_catch_all_kpi(d):
    b, plan = d
    plan["kpis"][1]["why_not"] = "."
    assert len(probs(b, plan)) == 1  # 짧은 이유
    # 별칭 잔뜩 붙인 kpi 하나로 기준선 둘을 덮을 수 없다
    plan["kpis"] = [{"id": "util", "name": "공장", "aliases": ["가동률", "단가표", "ASP"], "selected": True}]
    assert sum("(a)" in p for p in probs(b, plan)) == 1
    plan["kpis"] = [{"id": "util", "name": "가동률", "selected": True},
                    {"id": "asp", "name": "판매 단가", "selected": False, "why_not": WHY},
                    {"id": "per", "name": "PER", "selected": False, "why_not": WHY}]
    assert any("재사용" in p for p in probs(b, plan))


def test_selected_missing_from_body(d):
    b, plan = d
    plan["kpis"][1].update(selected=True)
    plan["cross_check"] = {"agent_list": ["가동률", "ASP"], "resolved": ""}
    put(b / "report.md", "# 제목\n\n공장 가동률은 42%다.\n\nASP는 낮아진다.\n")  # ASP 문단에 숫자 없음, 연결 없음
    p = probs(b, plan)
    assert len(p) == 1 and "asp" in p[0] and "문단" in p[0] and "연결" in p[0]


def test_link_needs_drawn_chart(d):
    b, plan = d
    plan["kpis"][1]["why_not"] = WHY
    (b / "charts" / "13_capacity.png").unlink()
    assert any("util" in p and "연결" in p for p in probs(b, plan))


def test_cross_check_missing_or_pending(d):
    b, plan = d
    plan["kpis"][1]["why_not"] = WHY
    del plan["cross_check"]
    assert len(probs(b, plan)) == 1
    plan["cross_check"] = {"status": "pending", "agent_list": ["가동률"]}
    assert len(probs(b, plan)) == 1


def test_cross_check_diff_computed(d):
    b, plan = d
    plan["kpis"][1]["why_not"] = WHY
    plan["cross_check"] = {"agent_list": ["가동률", "재고 회전(원재료)"], "resolved": ""}
    assert any("재고 회전" in p for p in probs(b, plan))
    plan["cross_check"]["resolved"] = "재고 회전은 가동률과 같은 원인이라 따로 두지 않는다"
    assert probs(b, plan) == []


def test_no_coverage_falls_back_to_changes(d):
    b, plan = d
    put(kpi_check.DATA / "reports" / "테스트" / "index.json",
        [{"kind": "company", "date": "2026-01-01"}, {"kind": "company", "date": "2027-01-01"}])  # 기준일 뒤 리포트는 안 센다
    put(b / "tables" / "changes.md", CHANGES)
    assert kpi_check.broker_drivers("X") == ["가동률", "단가(ASP)", "재고자산 · 원재료", "주요 고객 · A사外"]  # 1편: 합집합
    (b / "deep" / "r.md").unlink()
    assert kpi_check.broker_drivers("X") == ["재고자산 · 원재료", "주요 고객 · A사外"]  # 노트에 동인 없음 → changes
    plan["kpis"] = [{"id": "util", "name": "가동률", "selected": True},
                    {"id": "raw", "name": "원재료", "selected": False, "why_not": WHY},  # 표 이름 없이 항목만 → 대응 안 됨
                    {"id": "cust", "name": "고객 물량", "sources": ["주요 고객 · A사外"], "selected": False, "why_not": WHY + "."}]
    p = probs(b, plan)
    assert len(p) == 1 and "재고자산 · 원재료" in p[0]


def test_questions_required_and_linked(d):
    b, plan = d
    plan["cross_check"]["resolved"] = "가동률과 고정비: 가동률에 포함"
    plan["kpis"][1]["why_not"] = WHY
    assert not any(x.startswith("(d)") for x in probs(b, plan))
    plan["questions"] = [{"q": "짧다", "kpis": ["util"]}]
    out = [x for x in probs(b, plan) if x.startswith("(d)")]
    assert len(out) == 2  # 개수 부족 + 짧은 질문
    plan["questions"] = [{"q": "공장 가동률이 언제 오르나", "kpis": ["none"]}, {"q": "고정비 부담이 언제 줄어드나", "kpis": ["util"]}]
    assert len([x for x in probs(b, plan) if x.startswith("(d)")]) == 1  # 선정 변수와 연결 안 됨

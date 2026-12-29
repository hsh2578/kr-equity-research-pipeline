"""산업현황 유형별 검사(2026-12-08 IR협의회 18편 정독): 시장 규모·CAGR이 없는 채택 변수형(HPSP)·고객 연동형(신흥에스이씨)·
통계 대체형(아가방)·공급 제약형(그린광학 저마늄, 싸이닉 8인치 — 검증 D·E)이 시장 확장형 기준(그림 3장·시장 규모 숫자·3,500자)에
오탐하지 않게 thesis.md '산업 유형'으로 기준을 바꾼다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import style_lint as sl  # noqa: E402

PARA = "고단 낸드는 층이 늘수록 계면이 늘어 저온 열처리 공정이 더 필요해지고 고객은 수율 손실을 피하려 검증된 장비를 쓴다. " * 10


def _md(body):
    return "# 가 : 나\n\n## 산업현황\n\n" + body + "\n\n## 투자포인트\n\n글.\n"


ADOPT_OK = _md("![원리](captures/a.png)\n\n자료: 회사\n\n| 방식 | 온도 |\n|---|---|\n| 열 | 600 |\n\n자료: 회사\n\n"
               "낸드 채택 고객은 1곳에서 4곳으로 늘었다.\n\n" + (PARA + "\n\n") * 4)


def test_adoption_kind_passes_without_market_size():
    assert sl.industry_depth(ADOPT_OK, "채택 변수형") == []
    out = " ".join(sl.industry_depth(ADOPT_OK))  # 유형이 없으면 시장 확장형 기준이라 막힌다
    assert "시장 확장형" in out and "시장 규모" in out


def test_adoption_kind_needs_variable_number():
    md = ADOPT_OK.replace("낸드 채택 고객은 1곳에서 4곳으로 늘었다.", "수요는 늘 전망이다.")
    assert any("채택 변수 숫자" in m for m in sl.industry_depth(md, "채택 변수형"))


def test_customer_kind():
    md = _md("| 공장 | GWh |\n|---|---|\n| A | 24 |\n\n자료: 고객사 발표\n\n![단면](captures/b.png)\n\n자료: X\n\n"
             "고객사는 2026년 4분기부터 ESS 가동 계획 24GWh를 밝혔다.\n\n" + (PARA + "\n\n") * 4)
    assert sl.industry_depth(md, "고객 연동형") == []
    bad = md.replace("가동 계획 24GWh를 밝혔다", "계획을 밝혔다")
    assert any("고객 투자" in m for m in sl.industry_depth(bad, "고객 연동형"))


def test_stats_kind():
    md = _md("![a](charts/a.png)\n\n자료: 관세청\n\n" * 3 + "관세청 HS 3304 수출은 2025년 94억달러다.\n\n" + (PARA + "\n\n") * 4)
    assert sl.industry_depth(md, "통계 대체형") == []
    assert any("통계 출처" in m for m in sl.industry_depth(md.replace("관세청", "기관").replace("HS 3304", ""), "통계 대체형"))


def test_customer_kind_anonymous_customer():
    """고객이 익명이면 고객 소재국 정책·현지화 진척이나 동종 상장사 실적으로 대신한다(2026-12-08 IR 검증 F 하나기술)."""
    md = _md("| 국가 | 목표 |\n|---|---|\n| 인도 | 50 |\n\n자료: 인도 정부\n\n![a](captures/b.png)\n\n자료: X\n\n"
             "인도 PLI 정책 목표 50GWh 대비 가동은 1.4GWh에 그친다.\n\n" + (PARA + "\n\n") * 4)
    assert sl.industry_depth(md, "고객 연동형") == []


def test_supply_kind():
    md = _md("![가격](charts/a.png)\n\n자료: SMM\n\n| 국가 | 비중 |\n|---|---|\n| 중국 | 77 |\n\n자료: USGS\n\n"
             "중국 정제 생산국 비중은 약 77%이고 저마늄 가격은 13,500위안에서 29,500위안으로 올랐다.\n\n" + (PARA + "\n\n") * 4)
    assert sl.industry_depth(md, "공급 제약형") == []
    bad = md.replace("중국 정제 생산국 비중은 약 77%이고 저마늄 가격은 13,500위안에서 29,500위안으로 올랐다.", "공급이 빠듯하다.")
    assert any("공급 제약" in m for m in sl.industry_depth(bad, "공급 제약형"))


def test_mixed_kinds_need_each_material():
    """유형은 소절마다(그린광학: 시장 확장형 + 공급 제약형) — 섞이면 유형마다 필수 재료를 본다."""
    md = _md("![a](charts/a.png)\n\n자료: F&S\n\n" * 3 + "EO/IR 시장 규모는 2025년 120억달러다.\n\n" + (PARA + "\n\n") * 6)
    assert sl.industry_depth(md, ("시장 확장형",)) == []
    assert any("공급 제약" in m for m in sl.industry_depth(md, ("시장 확장형", "공급 제약형")))


def test_coverage_market_item_accepts_other_kinds():
    import re
    import coverage
    pat = next(p for n, p, _ in coverage.ITEMS if n == "시장 규모(숫자)")
    for s in ("낸드 채택 고객은 1곳에서 4곳으로", "고객사 CAPEX는 2027년 20조원", "관세청 HS 3304 수출 94억달러", "시장 규모는 357억달러",
              "8인치 가동률은 80%에서 90%로"):
        assert re.search(pat, s), s
    assert not re.search(pat, "수요가 늘 전망이다")


def test_industry_kind_reads_thesis(tmp_path):
    assert sl.industry_kind(tmp_path) is None
    (tmp_path / "thesis.md").write_text("## 돈 버는 방식\n- 산업 유형: 고객 연동형 — 고객 1곳 96%\n", encoding="utf-8")
    assert sl.industry_kind(tmp_path) == ("고객 연동형",)
    (tmp_path / "thesis.md").write_text("## 돈 버는 방식\n- 산업 유형: 공급 제약형(소재) + 시장 확장형(방산)\n", encoding="utf-8")
    assert sl.industry_kind(tmp_path) == ("공급 제약형", "시장 확장형")


def test_evidence_placement_warning():
    md = ("# 가 : 나\n\n## 투자포인트\n\n### 고객 확장\n\n최종 수요자 MOU가 늘었다.\n\n"
          "## 실적 추이 및 전망\n\n전년 말 수주잔고 약 250억원과 올해 공급계약 49억원이 2026년 매출을 받친다.\n")
    assert any("실적 절" in m for m in sl.evidence_placement(md))
    assert sl.evidence_placement(md.replace("최종 수요자 MOU가 늘었다.", "수주잔고 250억원이 근거다.")) == []

"""본문 {{n:}} 966억원 vs 부록 표 967억원(2026-12-08 두산테스나 op.2028F 966.5) — 본문도 사사오입."""
from facts_calc import _fmt, _num


def test_fmt_rounds_half_up():
    assert _fmt(966.5, "억원", 0) == "967억원"
    assert _fmt(-966.5, "억원", 0) == "-967억원"
    assert _fmt(12.25, "%", 1) == "12.3%"
    assert _fmt(12345.0, "억원", 0) == "1.2조원"


def test_table_numbers_round_half_up():
    """표(forecast·financials·추정 모델 표)도 본문과 같은 사사오입 — 본문 967억원 vs 표 966(2026-12-08 두산테스나 블로그에서 다시 드러남)."""
    assert _num(966.5) == "967" and _num(-966.5) == "-967"
    assert _num(19.05, 1) == "19.1" and _num(1234.5) == "1,235"
    assert _num(966.5, fmt="{:,.0f}") == "967"

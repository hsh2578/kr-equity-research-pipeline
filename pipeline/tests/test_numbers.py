"""숫자 단일 원천: 자리표시 치환·본문 사후 대조."""
import pytest

import facts_calc
import style_lint

N = {"op.2026F": {"v": 875.0, "unit": "억원"}, "op.2025A": {"v": 600.0, "unit": "억원"}, "rev.2026F": {"v": 2849.0, "unit": "억원"},
     "opm.2026F": {"v": 30.71, "unit": "%"}, "opm.2025A": {"v": 25.0, "unit": "%"}, "op.2026Q3": {"v": -12.0, "unit": "억원"},
     "op.2025Q3": {"v": 30.0, "unit": "억원"}, "rev.2026Q3": {"v": 15234.0, "unit": "억원"}}


def test_fill_values_and_derived():
    t = facts_calc.fill("{{n:op.2026F}} {{n:opm.2026F}} {{g:op.2026F/op.2025A}} {{d:opm.2026F-opm.2025A|%p,1}} "
                        "{{s:op.2026F/rev.2026F}} {{g:op.2026Q3/op.2025Q3}} {{n:rev.2026Q3}} {{table:x}}", N, {"x": "|표|"})
    assert t == "875억원 30.7% +45.8% +5.7%p 30.7% 적자전환 1.5조원 |표|"


def test_fill_unknown_key_fails():
    with pytest.raises(KeyError):
        facts_calc.fill("{{n:op.2027F}}", N)


def test_body_vs_numbers_catches_internal_mismatch():
    md = "2026년 영업이익은 897억원으로 전망된다.\n\n2026F 영업이익률 30.7%로 예상한다.\n\n2025년 영업이익 600억원을 기록했다."
    r = style_lint.body_vs_numbers(md, N)
    assert len(r) == 1 and "897" in r[0]  # 2026년(전망) → 2026F, 875와 다름. 이익률·2025A는 일치


def test_body_vs_numbers_skips_quotes_and_multi_period():
    md = ("KB증권은 2026년 영업이익 950억원을 제시했다.\n\n2025년 600억원에서 2026년 영업이익 897억원으로 늘어난다.\n\n"
          "강세 시나리오에서 2026년 영업이익은 1,000억원이다.")
    assert style_lint.body_vs_numbers(md, N) == []

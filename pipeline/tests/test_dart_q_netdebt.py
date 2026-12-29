"""총차입금 정의: 사채·전환사채·RCPS 부채가 '복합금융부채'로만 공시돼도 차입금에 들어간다(덕산네오룩스 3Q26)."""
import pytest

import dart_q


def _bs(i, n, v):
    return {"sj_div": "BS", "account_id": i, "account_nm": n, "thstrm_amount": str(v)}


NO_ID = "-표준계정코드 미사용-"
D20 = [  # 덕산네오룩스 2026 3분기보고서 연결 BS(다트랩) 그대로
    _bs("ifrs-full_ShorttermBorrowings", "단기차입금", 4000000000),
    _bs("ifrs-full_CurrentPortionOfLongtermBorrowings", "유동성장기차입금", 2461360000),
    _bs("ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived", "장기차입금", 76526303851),
    _bs(NO_ID, "유동복합금융부채", 20881661804),    # 유동성전환사채
    _bs(NO_ID, "비유동복합금융부채", 95310155856),  # 카노푸스홀딩스 사채 + TMC 상환전환우선주부채
    _bs("ifrs-full_OtherCurrentFinancialLiabilities", "기타 유동 금융부채", 20743143081),
]


def test_compound_financial_liabilities_are_debt():
    assert dart_q.val(D20, "bonds", "thstrm_amount") == pytest.approx(208.82 + 953.10, abs=0.01)


def test_d20_total_debt():
    debt = sum(dart_q.val(D20, k, "thstrm_amount") or 0 for k in ("st_debt", "lt_debt", "cur_ltd", "bonds", "cur_bonds"))
    assert debt == pytest.approx(1991.8, abs=0.1)


@pytest.mark.parametrize("nm", ["상환전환우선주부채", "전환상환우선주부채", "교환사채", "신주인수권부사채"])
def test_named_hybrid_debt(nm):
    assert dart_q.val([_bs(NO_ID, nm, 10000000000)], "bonds", "thstrm_amount") == 100

import sys

_path = list(sys.path)
import dart_q  # noqa: E402  (import 때 다른 프로젝트 scripts를 sys.path 앞에 넣는다 — 다른 테스트의 verify_numbers를 가리므로 되돌린다)
sys.path[:] = _path


def test_capex_investing_activities_id():
    """덕산네오룩스: 투자활동 분류 ID('…ClassifiedAsInvestingActivities')를 못 잡아 설비투자가 전부 빈칸이었다."""
    rows = [{"sj_div": "CF", "account_id": "ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
             "account_nm": "12. 유형자산의 취득", "thstrm_amount": "-12200000000"}]
    assert dart_q.val(rows, "capex", "thstrm_amount") is not None


def _is(q, add):
    return [{"sj_div": "IS", "account_id": "ifrs-full_Revenue", "account_nm": "매출액", "thstrm_amount": str(q), "thstrm_add_amount": str(add)}]


def test_ytd_check_skips_listing_year():
    """실리콘투: 2021-09 상장이라 1·2Q 보고서가 없는데 빈 분기를 차이(+652억)로 세어 '실패한 단계'가 됐다."""
    e8 = 10 ** 8
    assert dart_q.ytd_check({1: None, 2: None, 3: _is(300 * e8, 900 * e8)}, 2021) == []
    full = {1: _is(300 * e8, 300 * e8), 2: _is(300 * e8, 600 * e8), 3: _is(300 * e8, 1000 * e8)}
    assert [r["diff"] for r in dart_q.ytd_check(full, 2022)] == [100.0]

"""차입금 줄 배정: 한 줄은 한 번만, 이름이 그냥 '차입금'인 줄도 잡는다(금액은 2026년 3분기 보고서, 억원)."""
import dart_q

CUR = "ifrs-full_CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings"
LOAN = "ifrs-full_CurrentLoansReceivedAndCurrentPortionOfNoncurrentLoansReceived"
NO_ID = "-표준계정코드 미사용-"


def total(*rows):
    rows = [{"sj_div": "BS", "account_id": i, "account_nm": n, "thstrm_amount": str(v * 10**8)} for i, n, v in rows]
    return sum(dart_q.val(rows, k, "thstrm_amount") or 0 for k in dart_q.DEBT)


def test_one_row_is_added_once():   # KCC: 단기차입금 줄에 유동성장기차입금 표준계정이 붙어 두 번 더해졌다
    assert total(("ifrs-full_CurrentPortionOfNoncurrentLoansReceived", "유동성장기차입금", 6449),
                 ("ifrs-full_CurrentBondsIssuedAndCurrentPortionOfNoncurrentBondsIssued", "유동성사채", 13161), (LOAN, "단기차입금", 8549),
                 ("ifrs-full_NoncurrentPortionOfNoncurrentBondsIssued", "비유동사채", 24181),
                 ("ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived", "장기차입금", 1905)) == 54245


def test_plain_borrowings_row_is_debt():   # POSCO홀딩스 · 한화 · 에이비엘바이오
    assert total((CUR, "차입금", 108971), ("ifrs-full_LongtermBorrowings", "장기차입금", 163707)) == 272678
    assert total((CUR, "차입금및사채", 440022), ("ifrs-full_LongtermBorrowings", "차입금및사채", 216026)) == 656048
    assert total(("ifrs-full_CurrentPortionOfNoncurrentLoansReceived", "차입금", 550)) == 550


def test_heading_with_details_is_not_added_twice():
    assert total((NO_ID, "차입부채", 300), ("ifrs-full_ShorttermBorrowings", "단기차입금", 100), ("dart_BondsIssued", "사채", 200)) == 300


def test_not_debt():
    assert total((NO_ID, "사채상환할증금", 5), (NO_ID, "차입금이자", 5), (NO_ID, "전환사채투자자산", 5), (NO_ID, "매입채무 및 단기차입금외 채무", 0)) == 0

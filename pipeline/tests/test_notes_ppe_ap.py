"""유형자산 구성(ppe_row)·매입채무(ap_row) — 동성화인텍(033500)·한국카본(017960) 실행에서 비거나 단위가 틀린 표 모양."""
import pandas as pd
import pytest

import note_tables
import notes_extract
from notes_extract import ppe_row


def tb(*rows):
    return "<TABLE>" + "".join("<TR>" + "".join(f"<TD>{c}</TD>" for c in r) + "</TR>" for r in rows) + "</TABLE>"


def th(head, *rows):
    return "<TABLE><THEAD><TR>" + "".join(f"<TH>{c}</TH>" for c in head) + "</TR></THEAD>" + tb(*rows)[7:]


def doc(cfs, ofs=""):
    return (f"<TITLE>3. 연결재무제표 주석</TITLE>{cfs}<TITLE>4. 재무제표</TITLE><TITLE>5. 재무제표 주석</TITLE>{ofs}")


HEAD = ["", "토지", "건물", "구축물", "기계장치", "기타유형자산", "건설중인자산", "유형자산의 분류 합계"]
NOW = th(HEAD, ["기초잔액", "70,700,288", "117,575,038", "16,902,727", "115,800,607", "6,071,789", "8,003,497", "335,053,946"],
         ["감가상각비", "0", "(3,177,413)", "(880,078)", "(14,851,950)", "(2,175,066)", "0", "(21,084,507)"],
         ["기말잔액", "69,626,274", "125,688,171", "16,609,020", "113,188,289", "5,335,208", "28,163,117", "358,610,079"])
OLD = th(HEAD, ["기초잔액", "67,043,023", "109,390,266", "16,503,781", "95,473,379", "6,118,812", "17,546,487", "312,075,748"],
         ["기말잔액", "70,634,194", "113,865,563", "15,885,882", "99,568,096", "4,920,881", "28,628,965", "333,503,581"])
XBRL = "9. 유형자산 (연결)" + tb(["당분기", "(단위 : 천원)"]) + NOW + tb(["전분기", "(단위 : 천원)"]) + OLD


def test_assets_in_columns():
    r = ppe_row(doc(XBRL), 3586.1)
    assert round(r["토지"], 1) == 696.3 and round(r["기계장치"], 1) == 1131.9 and round(r["합계"], 1) == 3586.1
    assert ppe_row(doc(XBRL), 3335.0) == {}            # 전분기 표는 값이 맞아도 쓰지 않는다
    assert ppe_row(doc(XBRL), 731.9) == {}             # 재무상태표와 어긋나면 비운다
    assert round(ppe_row(doc(XBRL))["합계"], 1) == 3586.1  # 기준이 없으면 연결 주석의 당기 표
    assert ppe_row(doc(XBRL.replace("단위", "")), 3586.1) == {}  # 단위를 못 읽으면 비운다
    assert ppe_row(doc("해당사항 없음", XBRL))["합계"] > 0 and ppe_row(doc("1. 일반사항" + tb(["가", "1"]), XBRL)) == {}  # 연결 회사에 별도 값을 넣지 않는다


def test_assets_in_rows_units():
    biz = "(단위 : 백만원)" + tb(["구분", "당기초", "취득", "당분기말"], ["토지", "55,568", "3,747", "59,315"], ["건물", "35,302", "4,429", "38,592"],
                             ["기계장치", "35,338", "269", "31,755"], ["건설중인자산", "1,499", "2,019", "1,434"], ["합 계", "139,404", "11,293", "142,810"])
    won = "11. 유형자산 (연결) (단위: 원)" + tb(["당분기", "당분기", "당분기"], ["구분", "기초", "기말"], ["토지", "55,567,996,059", "59,315,476,589"],
                                        ["건물", "35,301,799,542", "38,591,930,035"], ["합 계", "139,404,375,709", "142,810,481,914"])
    assert round(ppe_row(doc(biz), 1428.1)["토지"], 2) == 593.15
    assert round(ppe_row(doc(won), 1428.1)["건물"], 1) == 385.9
    assert ppe_row(doc(won.replace("당분기", "전분기")), 1428.1) == {}


def test_gross_cost_rows_rejected():
    """취득원가 묶음의 자산 행에 순액 합계를 붙이지 않는다(피엠티·147760 모양)."""
    t = "8. 유형자산 (단위 : 원)" + tb(["구분", "기초", "합계"], ["취득원가:", "취득원가:", "취득원가:"], ["토지", "6,665,889,562", "6,665,889,562"],
                                  ["기계장치", "43,895,477,543", "44,736,877,543"], ["합계", "35,419,496,204", "33,965,313,111"])
    assert ppe_row(doc(t), 339.65) == {}


def test_section_row_above_first_number():
    """첫 숫자 행 위의 묶음 행(취득원가 …, 빈 칸 nan)이 자산 이름에 붙지 않는다(코리아써키트 007810·더블유씨피 393890)."""
    t = th(["구분", "토지", "건물", "합계"], ["취득원가"] * 4, ["기말잔액", "100,000", "80,000", "180,000"], ["감가상각누계액"] * 4, ["기말잔액", "-", "(30,000)", "(30,000)"],
           ["장부금액", "100,000", "50,000", "150,000"])
    assert ppe_row(doc("11. 유형자산 (단위 : 백만원)" + t), 1500) == {"토지": 1000.0, "건물": 500.0, "합계": 1500.0}
    t = th(["", "토지", "건물", "합계"], ["변동에 대한 조정", "", "", ""], ["기말 유형자산", "100,000", "50,000", "150,000"])
    assert ppe_row(doc("11. 유형자산 (단위 : 백만원)" + t), 1500)["건물"] == 500.0


AP = ["구분", "당분기말 유동", "당분기말 비유동", "전기말 유동", "전기말 비유동"]


def ap(v, unit="(단위: 원)"):
    return f"20. 매입채무 및 기타채무 (연결) {unit}" + th(AP, ["매입채무", v, "-", "45,013,393,950", "-"], ["미지급금", "18,000,000,000", "-", "1", "-"],
                                                ["합 계", "82,009,530,055", "377,216,349", "78,427,414,063", "-"])


def test_ap_row():
    assert round(note_tables.ap_row(doc(ap("53,434,214,290"), ap("1"))), 2) == 534.34
    assert note_tables.ap_row(doc(ap("53,434,214,290", ""))) is None
    assert note_tables.ap_row(doc("1. 일반사항" + tb(["가", "1"]), ap("53,434,214,290"))) is None  # 연결 주석에 없으면 별도 값을 쓰지 않는다
    x = ["", "", "공시금액"], ["매입채무 및 기타유동채무", "매입채무 및 기타유동채무", "86,916,025,202"], ["매입채무 및 기타유동채무", "유동매입채무", "60,513,232,354"]
    assert round(note_tables.ap_row(doc("20. 매입채무 및 기타채무" + tb(["당반기말", "(단위 : 원)"]) + th(*x))), 2) == 605.13
    assert note_tables.ap_row(doc("20. 매입채무 및 기타채무" + tb(["전기말", "(단위 : 원)"]) + th(*x))) is None


def test_fill_ap_only_blanks(tmp_path, monkeypatch):
    monkeypatch.setattr(note_tables, "DATA", tmp_path)
    b = tmp_path / "X"
    (b / "biz").mkdir(parents=True)
    (b / "doc_cache").mkdir()
    (b / "biz" / "index.csv").write_text("q,rcept\n2026Q2,1\n2026Q3,2\n", encoding="utf-8")
    for n in "12":
        (b / "doc_cache" / f"{n}.html").write_text(doc(ap("53,434,214,290")), encoding="utf-8")
    pd.DataFrame({"ar": [1.0, 649.88], "inv": [1.0, 1868.15], "ap": [7.0, None], "nwc": [-5.0, None]}, index=pd.Index(["2026Q2", "2026Q3"], name="q")).to_csv(b / "quarterly.csv", encoding="utf-8-sig")
    assert note_tables.fill_ap("X") == ["2026Q3"]
    q = pd.read_csv(b / "quarterly.csv", index_col=0)
    assert q.ap.tolist() == [7.0, 534.34] and q.nwc.tolist() == [-5.0, 1983.69]


def test_sga_column_in_expense_by_nature():
    """판관비 표가 따로 없고 '매출원가 및 판매비와관리비의 성격별 분류' 표의 한 열인 회사(와이지엔터 122870): 합계(영업비용) 열이 아니라 판관비 열."""
    t = th(["구분", "3개월 매출원가", "3개월 판관비", "3개월 합계", "누적 매출원가", "누적 판관비", "누적 합계"],
           ["급여", "10", "90", "100", "20", "170", "190"], ["합 계", "490", "184", "674", "1,024", "388", "1,412"])
    s = "25. 비용의 성격별 분류 당반기 및 전반기 중 매출원가 및 판매비와관리비의 성격별 분류내역은 다음과 같습니다. (단위: 억원)"
    got = note_tables.find(s + t)
    assert got["판관비"] == ({"급여": 170.0, "합계": 388.0}, "flow")
    plain = th(["구분", "당반기"], ["급여", "190"], ["합 계", "1,412"])
    got = note_tables.find(s + plain)
    assert "판관비" not in got and got["비용의 성격별 분류"][0]["합계"] == 1412.0


def test_inventory_writedown_column_is_not_balance():
    """평가손실 열의 '당기'를 잔액으로 읽지 않는다 — 장부금액은 순실현가능가치 열(와이지엔터 122870)."""
    t = th(["구분", "평가전금액", "순실현가능가치", "평가충당금(*1) 당분기", "평가충당금(*1) 누계액"],
           ["상품", "41", "32", "(4)", "(9)"], ["제품", "203", "113", "(20)", "(90)"], ["합계", "271", "172", "(12)", "(99)"])
    assert note_tables.find("10. 재고자산 (단위: 억원)" + t)["재고자산"] == ({"상품": 32.0, "제품": 113.0, "합계": 172.0}, "stock")


def test_borrowings_mis_tagged_as_trade_payables():
    """와이지엔터 2022~2023: '단기차입부채'에 매입채무 표준계정을 붙여 공시 — 차입금 5억원이 매입채무로 들어갔다(실제 매입채무 247.9억원)."""
    import dart_q
    bad = {"sj_div": "BS", "account_id": "dart_ShortTermTradePayables", "account_nm": "단기차입부채", "v": "500000000"}
    assert dart_q.val([bad], "ap", "v") is None
    assert dart_q.val([bad, {**bad, "account_nm": "매입채무", "v": "24787408105"}], "ap", "v") == dart_q.num("24787408105")


def test_sub_row_reads_unit_and_exact_name():
    """종속법인 요약재무: 단위(원·천원)를 읽고, '잉글우드랩'이 '잉글우드랩코리아' 행에 걸리지 않는다."""
    from notes_extract import sub_row
    row = lambda n, a, b: f"<TR><TD>{n}</TD><TD>{a}</TD><TD>{b}</TD></TR>"
    html = lambda unit, a, b: (f"<P>요약 재무정보 (단위: {unit})</P><TABLE><TR><TH>종속기업명</TH><TH>매출액</TH><TH>당기순손익</TH></TR>"
                               + row("잉글우드랩코리아㈜", 7, 7) + row("잉글우드랩㈜(주1)", a, b) + "</TABLE>")
    assert sub_row(html("원", "30,000,000,000", "5,000,000,000"), "잉글우드랩 주식회사(주1)") == pytest.approx((300, 50))
    assert sub_row(html("천원", "30,000,000", "5,000,000"), "잉글우드랩 주식회사(주1)") == pytest.approx((300, 50))

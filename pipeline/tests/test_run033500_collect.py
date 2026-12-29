"""동성화인텍(033500) 실행에서 드러난 재무 수집 오류: 비유동 매입채무, 재작성 실적, 정정 공시 금액, 정기보고서 구멍, 추정 기관 수."""
import sys

import pandas as pd
import pytest

_path = list(sys.path)
import dart_q  # noqa: E402  (import 때 다른 프로젝트 scripts를 sys.path 앞에 넣는다 — 되돌린다)
import dart_doc  # noqa: E402
import filings_detail  # noqa: E402
sys.path[:] = _path


def _bs(i, n, v):
    return {"sj_div": "BS", "account_id": i, "account_nm": n, "thstrm_amount": str(v)}


# ---- 1) 매입채무: 유동 계정만, 없으면 빈칸 ----

def test_ap_skips_noncurrent_and_combined_accounts():
    rows = [_bs("ifrs-full_NoncurrentPayables", "매입채무 및 기타채무", 377216349),           # 033500 3Q26 연결 그대로
            _bs("ifrs-full_TradeAndOtherCurrentPayables", "매입채무 및 기타채무", 82009530055)]  # 미지급금이 섞인 합산(매입채무는 주석에서 534.3억)
    assert dart_q.val(rows, "ap", "thstrm_amount") is None
    assert dart_q.val([_bs("dart_LongTermTradeAndOtherNonCurrentPayables", "매입채무", 100000000)], "ap", "thstrm_amount") is None


@pytest.mark.parametrize("i,nm", [("ifrs-full_TradeAndOtherPayablesToTradeSuppliers", "유동매입채무"),  # 064350 2025Q4~
                                  ("-표준계정코드 미사용-", "유동매입채무"), ("dart_ShortTermTradePayables", "단기매입채무"),
                                  ("ifrs-full_TradeAndOtherCurrentPayables", "매입채무")])
def test_ap_current_names(i, nm):
    assert dart_q.val([_bs(i, nm, 436057640000)], "ap", "thstrm_amount") == pytest.approx(4360.58, abs=0.01)


def test_ar_skips_noncurrent():
    rows = [_bs("dart_LongTermTradeAndOtherNonCurrentReceivablesGross", "매출채권 및 기타채권", 100000000),
            _bs("ifrs-full_TradeAndOtherCurrentReceivables", "매출채권 및 기타채권", 64988191431)]
    assert dart_q.val(rows, "ar", "thstrm_amount") == pytest.approx(649.88, abs=0.01)


# ---- 2) 재작성 실적 ----

def _is(rcept, disc=None, **cols):
    """cols: {열: (매출, 영업이익, 순이익)} 억원. disc: {열: 중단영업이익}."""
    ids = (("ifrs-full_Revenue", "매출액"), ("dart_OperatingIncomeLoss", "영업이익"), ("ifrs-full_ProfitLoss", "당기순이익"))
    rows = [{"sj_div": "CIS", "account_id": i, "account_nm": n, "rcept_no": rcept, **{c: str(round(v[k] * 1e8)) for c, v in cols.items()}}
            for k, (i, n) in enumerate(ids)]
    if disc:
        rows.append({"sj_div": "CIS", "account_id": "ifrs-full_ProfitLossFromDiscontinuedOperations", "account_nm": "중단영업이익",
                     "rcept_no": rcept, **{c: str(round(v * 1e8)) for c, v in disc.items()}})
    return rows


def _year(y, qv, ann, prev=None, prev_a=None, pprev_a=None, disc=None):
    """한 해 보고서 4개. qv = 1~3분기 값, prev = 비교 열(전년 1~3분기), prev_a·pprev_a = 사업보고서 전기·전전기."""
    out = {(y, q): _is(f"{y}{q * 3 + 2:02d}14", thstrm_amount=qv[q - 1], **({"frmtrm_q_amount": prev[q - 1]} if prev else {})) for q in (1, 2, 3)}
    out[(y, 4)] = _is(f"{y + 1}0318", disc, thstrm_amount=ann, **({"frmtrm_amount": prev_a} if prev_a else {}),
                      **({"bfefrmtrm_amount": pprev_a} if pprev_a else {}))
    return out


@pytest.fixture
def cfs(monkeypatch):
    monkeypatch.setattr(dart_q, "SRC", {(y, rc): "dartlab CFS" for y in range(2020, 2027) for rc in dart_q.RPT.values()})


Q = [(10, 1, 1)] * 3


def test_annual_restated_quarters_unknown_keeps_quarters_and_warns(cfs):
    """033500 2022·2023년 꼴: 사업보고서 전기·전전기만 바뀌고 분기 비교 열은 당초 값."""
    L = {**_year(2022, Q, (43, 2, 1)), **_year(2023, Q, (53, 4, 3), prev=Q, prev_a=(43, 2, 1)),
         **_year(2024, Q, (60, 5, 4), prev=Q, prev_a=(55, 6, 5), pprev_a=(48, 4, 2))}
    ann, qtr, log = dart_q.restated(L)
    assert ann[(2022, "rev")] == 48 and ann[(2022, "op")] == 4 and ann[(2023, "rev")] == 55 and ann[(2023, "ni")] == 5
    assert not qtr
    r = next(x for x in log if x["기간"] == "2023" and x["항목"] == "매출")
    assert (r["당초"], r["재작성"], r["분기 반영"]) == (53, 55, "아니오") and "정정" in r["구분"]


def test_year_end_equity_restated(cfs):
    L = {**_year(2023, Q, (43, 4, 4)), **_year(2024, Q, (60, 5, 4), prev=Q, prev_a=(43, 4, 4))}
    eq = lambda r, **c: {"sj_div": "BS", "account_id": "ifrs-full_Equity", "account_nm": "자본총계", "rcept_no": r, **c}  # noqa: E731
    L[2023, 4].append(eq("20240318", thstrm_amount="148616000000"))
    L[2024, 4].append(eq("20250318", thstrm_amount="150000000000", frmtrm_amount="149716000000"))
    ann, qtr, log = dart_q.restated(L)
    assert ann == {(2023, "equity"): pytest.approx(1497.16)} and not qtr and log[0]["분기 반영"] == "예"


def test_restated_quarters_used_when_all_three_known(cfs):
    """분기 비교 열이 세 분기 모두 바뀌었으면 분기도 새 값 — 4분기 = 새 연간 − 새 1~3분기."""
    new = [(8, 1, 1)] * 3
    L = {**_year(2023, Q, (43, 4, 4)), **_year(2024, new, (30, 4, 4), prev=new, prev_a=(34, 4, 4), disc={"frmtrm_amount": 2})}
    ann, qtr, log = dart_q.restated(L)
    assert ann[(2023, "rev")] == 34 and [qtr[(2023, q, "rev")] for q in (1, 2, 3)] == [8, 8, 8]
    r = next(x for x in log if x["기간"] == "2023")
    assert "중단영업" in r["구분"] and r["분기 반영"] == "예"


def test_partly_restated_quarters_are_not_mixed(cfs):
    """삼성SDI 2023 꼴: 3분기만 새 기준 — 새·옛 기준을 섞으면 4분기가 틀어지므로 분기는 모두 당초 값."""
    L = {**_year(2023, Q, (43, 4, 4)), **_year(2024, Q, (30, 4, 4), prev=[Q[0], Q[1], (8, 1, 1)], prev_a=(34, 4, 4))}
    ann, qtr, log = dart_q.restated(L)
    assert ann[(2023, "rev")] == 34 and not qtr
    assert "구별 안 됨" in next(x for x in log if x["기간"] == "2023")["구분"]          # 순이익 그대로, 중단영업 줄 없음


def test_quarter_only_restatement_needs_annual_on_same_basis(cfs):
    """033500 2024Q2 꼴: 연간은 그대로이고 2분기만 바뀜 → 반영. 다음 해 사업보고서가 아직 없으면 연간 기준을 몰라 두고 알린다."""
    now = _year(2025, Q, (50, 5, 5), prev=[Q[0], (12, 2, 2), Q[2]], prev_a=(43, 4, 4))
    base = _year(2024, Q, (43, 4, 4))
    _, qtr, _ = dart_q.restated({**base, **now})
    assert qtr[(2024, 2, "rev")] == 12 and (2024, 1, "rev") not in qtr
    del now[(2025, 4)]
    _, qtr, log = dart_q.restated({**base, **now})
    assert not qtr and log[0]["기간"] == "2024Q2" and log[0]["분기 반영"] == "아니오"


def test_comparative_older_than_amended_report_is_ignored(cfs):
    """2020년 보고서를 2022-02에 정정했으면 2021-08 반기보고서의 비교 열은 더 옛 값이다. 별도↔연결 비교도 재작성이 아니다."""
    L = {**_year(2020, Q, (43, 4, 4)), **_year(2021, Q, (50, 5, 5), prev=[(12, 2, 2)] * 3, prev_a=(44, 5, 5))}
    for q in (1, 2, 3, 4):
        for r in L[(2020, q)]:
            r["rcept_no"] = "20220411000490"
    assert dart_q.restated(L) == ({}, {}, [])
    for q in (1, 2, 3, 4):
        for r in L[(2020, q)]:
            r["rcept_no"] = "20200101000000"
    dart_q.SRC.update({(2020, rc): "dartlab OFS" for rc in dart_q.RPT.values()})
    assert dart_q.restated(L) == ({}, {}, [])


def test_build_writes_restated_values(cfs, tmp_path, monkeypatch):
    new = [(8, 1, 1)] * 3
    L = {**_year(2023, Q, (43, 4, 4)), **_year(2024, new, (30, 4, 4), prev=new, prev_a=(34, 4, 4), disc={"frmtrm_amount": 2})}
    monkeypatch.setattr(dart_q, "DATA", tmp_path)
    monkeypatch.setattr(dart_q, "get_corp_code", lambda n: ("0", "X"))
    monkeypatch.setattr(dart_q, "_dartlab", lambda c: None)
    monkeypatch.setattr(dart_q, "fetch", lambda corp, y, rc, *a: L.get((y, {v: k for k, v in dart_q.RPT.items()}[rc]), []))
    monkeypatch.setattr(dart_q, "rights_issues", lambda *a: [])
    d, chk, _ = dart_q.build("종목", 2023, 2024)
    assert list(d.rev[:4]) == [8, 8, 8, 10]                                            # 분기 합 = 새 연간 34
    ann = pd.read_csv(tmp_path / "X" / "annual.csv", index_col=0)
    assert ann.rev[2023] == 34
    assert set(pd.read_csv(tmp_path / "X" / "restated.csv")["기간"]) == {"2023", "2023Q1", "2023Q2", "2023Q3"}
    assert any("2023" in w and "43.0→34.0" in w for w in d.attrs["warn"])


# ---- 3) 정정 공시는 '정정 후' ----

FIX = ("현대로템/단일판매ㆍ공급계약체결/(2026.12.09)단일판매ㆍ공급계약체결 정정신고(보고) 정정일자 2026-12-09 1. 정정관련 공시서류 단일판매ㆍ공급계약 체결 "
       "2. 정정관련 공시서류제출일 2025-12-22 3. 정정사유 계약 조건 변경 4. 정정사항 정정항목 정정전 정정후 계약금액(원) 259,116,363,636 285,166,108,182 "
       "매출액대비(%) 5.9 6.5 5. 계약기간/종료일 2029-05-21 2029-08-14 - 정정공시입니다. ")
BODY = ("단일판매ㆍ공급계약 체결 1. 판매ㆍ공급계약 구분 기타 판매ㆍ공급계약 - 체결계약명 코레일 전동차 공급사업 2. 계약내역 계약금액(원) 285,166,108,182 "
        "최근매출액(원) 4,376,597,856,611 매출액대비(%) 6.5 3. 계약상대 한국철도공사(KORAIL) - 회사와의 관계 - 4. 판매ㆍ공급지역 대한민국 "
        "5. 계약기간 시작일 2025-12-19 종료일 2029-08-14 6. 주요 계약조건")
TITLE = "[기재정정]단일판매ㆍ공급계약체결"


def test_corrected_filing_reads_after_values():
    r = filings_detail.parse(FIX + BODY, TITLE)
    assert (r["금액_억"], r["자기자본대비%"], r["종료일"], r["정정사유"]) == (2851.7, "6.5", "2029-08-14", "계약 조건 변경")
    assert filings_detail.parse(BODY, "단일판매ㆍ공급계약체결")["금액_억"] == 2851.7


def test_corrected_filing_without_body_leaves_amount_blank(capsys):
    r = filings_detail.parse(FIX, TITLE)                                               # 정정 전·후를 가릴 수 없으면 비운다
    assert "금액" not in r and r["정정사유"] == "계약 조건 변경" and "정정" in capsys.readouterr().out


# ---- 4) 정기보고서 시계열 구멍 ----

def test_periodic_reports_fills_holes(monkeypatch):
    """033500: 2022-02에 옛 보고서(2020Q4)를 정정해 접수일 2022년부터 받으면 2021Q1~Q3만 빠졌다."""
    monkeypatch.setenv("DART_API_KEY", "k")
    every = [("20200515000001", "분기보고서 (2020.03)"), ("20210316000001", "사업보고서 (2020.12)"), ("20210517000001", "분기보고서 (2021.03)"),
             ("20210817000001", "반기보고서 (2021.06)"), ("20211115000001", "분기보고서 (2021.09)"),
             ("20220211000001", "[기재정정]사업보고서 (2020.12)"), ("20220322000001", "사업보고서 (2021.12)"), ("20220516000001", "분기보고서 (2022.03)")]
    calls = []

    def get(url, params, **k):
        calls.append(params["bgn_de"])
        rows = [{"rcept_no": r, "report_nm": n} for r, n in every if r[:8] >= params["bgn_de"]]
        return type("R", (), {"json": lambda s: {"list": rows, "total_page": 1}})()
    monkeypatch.setattr(dart_doc.requests, "get", get)
    got = dart_doc.periodic_reports("0", 2022)
    assert list(got) == ["2020Q4", "2021Q1", "2021Q2", "2021Q3", "2021Q4", "2022Q1"] and got["2020Q4"] == "20220211000001"
    every[5:6] = []
    calls.clear()
    assert list(dart_doc.periodic_reports("0", 2022)) == ["2021Q4", "2022Q1"] and calls == ["20220101"]   # 구멍이 없으면 그대로


# ---- 5) 컨센서스 추정 기관 수 ----


def test_current_portion_of_loans_tag():
    """한국카본 3Q26: 유동성장기차입금을 IFRS '유동 차입금과 비유동 차입금의 유동성 부분' 계정으로만 공시 — 순현금이 23억원 크게 나왔다."""
    import dart_q
    rows = [{"sj_div": "BS", "account_id": "ifrs-full_ShorttermBorrowings", "account_nm": "단기차입금", "v": "124449000000"},
            {"sj_div": "BS", "account_id": "ifrs-full_CurrentLoansReceivedAndCurrentPortionOfNoncurrentLoansReceived",
             "account_nm": "유동 금융기관 차입금 및 비유동 금융기관 차입금(사채 제외)의 유동성 대체 부분", "v": "2335264000"}]
    assert dart_q.val(rows, "cur_ltd", "v") == dart_q.num("2335264000")
    assert dart_q.val(rows, "st_debt", "v") == dart_q.num("124449000000")


def test_inventory_total_synonym():
    import note_tables
    assert note_tables.label("총유동재고자산") == "합계" and note_tables.label("유동부재료") == "부재료"

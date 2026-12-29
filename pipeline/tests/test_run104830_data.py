"""원익머트리얼즈(104830) 실행 메모의 수집·검사 문제(차입금 0, verify_numbers가 research/를 안 읽음)."""
import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

_path = list(sys.path)
import dart_q  # noqa: E402  (import 때 다른 프로젝트 scripts를 sys.path 앞에 넣는다 — 다른 시험의 verify_numbers를 가리므로 되돌린다)
sys.path[:] = _path


def _bs(i, n, v):
    return {"sj_div": "BS", "account_id": i, "account_nm": n, "thstrm_amount": str(v), "rcept_no": "20220101000000"}


EQ = _bs("ifrs-full_Equity", "자본총계", 400000000000)
LUMP = _bs("ifrs-full_TradeAndOtherCurrentPayables", "매입채무 및 기타유동채무", 62997225621)  # 단기차입금 260억이 이 안에 들어 있다
CASH = _bs("ifrs-full_CashAndCashEquivalents", "현금및현금성자산", 10000000000)   # 100억 — 차입금이 0이면 순차입금 -100, 빈칸이면 빈칸
BORROW = _bs("ifrs-full_ShorttermBorrowings", "단기차입금", 81031334694)


def _cf(n, v):
    return {"sj_div": "CF", "account_id": "x", "account_nm": n, "thstrm_amount": str(v), "rcept_no": "20220101000000"}


def _build(L, tmp_path, monkeypatch, start=2022):
    monkeypatch.setattr(dart_q, "DATA", tmp_path)
    monkeypatch.setattr(dart_q, "get_corp_code", lambda n: ("0", "X"))
    monkeypatch.setattr(dart_q, "_dartlab", lambda c: None)
    monkeypatch.setattr(dart_q, "fetch", lambda corp, y, rc, *a: L.get((y, {v: k for k, v in dart_q.RPT.items()}[rc]), []))
    monkeypatch.setattr(dart_q, "rights_issues", lambda *a: [])
    return dart_q.build("종목", start, 2022)[0]


def test_debt_hidden_in_payables_is_blank_not_zero(tmp_path, monkeypatch):
    """104830 2021Q4~2022Q3: 재무상태표에 차입금 줄이 없고 '매입채무 및 기타유동채무'에 섞여 있다(주석상 단기차입금 260억).
    차입금 줄이 뒤 분기에 있으면 0으로 채우지 말고 빈칸 + 경고."""
    L = {(2022, q): [EQ, LUMP, CASH] for q in (1, 2, 3)}
    L[(2022, 4)] = [EQ, BORROW, CASH]
    d = _build(L, tmp_path, monkeypatch)
    assert d.debt[["2022Q1", "2022Q2", "2022Q3"]].isna().all() and d.net_debt[["2022Q1", "2022Q2", "2022Q3"]].isna().all()
    assert abs(d.debt["2022Q4"] - 810.31) < 0.01
    assert any("2022Q1" in w and "차입금" in w for w in d.attrs["warn"])


def test_debt_lump_between_debt_quarters_is_blank(tmp_path, monkeypatch):
    """차입금이 있는 분기 사이에 끼인 합산 분기도 빈칸."""
    L = {(2022, 1): [EQ, BORROW, CASH], (2022, 2): [EQ, LUMP, CASH], (2022, 3): [EQ, BORROW, CASH], (2022, 4): [EQ, BORROW, CASH]}
    d = _build(L, tmp_path, monkeypatch)
    assert pd.isna(d.debt["2022Q2"]) and d.debt[["2022Q1", "2022Q3", "2022Q4"]].notna().all()


def test_debt_line_gone_in_latest_quarters_is_blank_with_warning(tmp_path, monkeypatch):
    """차입금 줄이 사라진 최근 분기 — 다 갚았는지 '기타채무'에 섞였는지 모르니 빈칸 + 경고. 0은 fnguide_first가 이자발생부채로 확인한 뒤에만(nav·estimate는 빈칸이면 멈춘다)."""
    L = {(2022, 1): [EQ, BORROW, CASH], (2022, 2): [EQ, BORROW, CASH], (2022, 3): [EQ, LUMP, CASH], (2022, 4): [EQ, LUMP, CASH]}
    d = _build(L, tmp_path, monkeypatch)
    assert d.debt[["2022Q3", "2022Q4"]].isna().all() and pd.isna(d.net_debt["2022Q4"])
    assert any("2022Q4" in w and "빈칸" in w for w in d.attrs["warn"])


def test_year_end_debt_from_next_annual_prior_column(tmp_path, monkeypatch):
    """104830 2021년 말: 그해 재무상태표엔 차입금 줄이 없지만 2022 사업보고서 전기 칸(frmtrm)에 단기 256.5억 + 유동성장기 3.2억 — 공시 값으로 채운다."""
    nxt = [EQ, CASH, dict(BORROW, frmtrm_amount="25650818251"),
           _bs("ifrs-full_CurrentPortionOfLongtermBorrowings", "유동성장기차입금", 0) | {"frmtrm_amount": "318112043"}]
    L = {(2021, 4): [EQ, LUMP, CASH], (2022, 4): nxt}
    d = _build(L, tmp_path, monkeypatch, 2021)
    assert abs(d.debt["2021Q4"] - 259.69) < 0.01 and abs(d.st_debt["2021Q4"] - 256.51) < 0.01
    assert not any("2021Q4" in w and ("빈칸" in w or "계산값" in w) for w in d.attrs["warn"])


def test_quarter_debt_from_cash_flow(tmp_path, monkeypatch):
    """104830 2022Q1~Q3: 차입금 줄 없음 → 직전 잔액(2021년 말 259.7억) + 현금흐름표 차입·상환 누적 증감으로 계산하고 '계산값' 경고."""
    nxt = [EQ, CASH, dict(BORROW, frmtrm_amount="25650818251"),
           _bs("ifrs-full_CurrentPortionOfLongtermBorrowings", "유동성장기차입금", 0) | {"frmtrm_amount": "318112043"}]
    L = {(2021, 4): [EQ, LUMP, CASH],
         (2022, 1): [EQ, LUMP, CASH, _cf("단기차입금의 증가", ""), _cf("단기차입금의 상환", 112871880)],
         (2022, 2): [EQ, LUMP, CASH, _cf("단기차입금의 증가", 39878669209), _cf("유동성장기차입금의 상환", 318112043)],
         (2022, 3): [EQ, LUMP, CASH, _cf("단기차입금의 증가", 62803268954), _cf("유동성장기차입금의 상환", 318112043),
                     _cf("단기차입금의 상환", 0), _cf("이자의 지급", 999999999)],     # 이자는 차입·상환이 아니다
         (2022, 4): nxt}
    d = _build(L, tmp_path, monkeypatch, 2021)
    assert [round(d.debt[q], 1) for q in ("2022Q1", "2022Q2", "2022Q3")] == [258.6, 655.3, 884.5]
    assert abs(d.net_debt["2022Q2"] - 555.3) < 0.1
    assert any("계산값" in w and "2022Q1" in w and "2022Q3" in w for w in d.attrs["warn"])
    assert not any("순차입금 빈칸" in w for w in d.attrs["warn"])


def test_quarter_debt_backward_from_later_balance(tmp_path, monkeypatch):
    """앞 잔액이 없어도 뒤 분기 잔액 − 그 분기 순차입으로 거슬러 계산한다(2022Q3 = 2022Q4 810.3 − 4분기 순차입 100)."""
    L = {(2022, 3): [EQ, LUMP, CASH, _cf("단기차입금의 증가", 20000000000)],
         (2022, 4): [EQ, BORROW, CASH, _cf("단기차입금의 증가", 30000000000)]}
    d = _build(L, tmp_path, monkeypatch)
    assert round(d.debt["2022Q3"], 1) == 710.3


def test_no_debt_line_anywhere_is_unknown_not_zero(tmp_path, monkeypatch):
    """차입금 줄이 어느 분기에도 없으면 무차입으로 단정하지 않는다 — 빈칸 + 경고."""
    L = {(2022, q): [EQ, LUMP] for q in (1, 2, 3, 4)}
    d = _build(L, tmp_path, monkeypatch)
    assert d.debt.isna().all()
    assert any("차입금" in w and "빈칸" in w for w in d.attrs["warn"])


def test_verify_numbers_reads_research_notes(tmp_path, monkeypatch):
    """research/W*.md·sources_check*.md(1차 자료 조사)의 숫자도 출처로 본다."""
    # 다른 폴더(vibecoding/scripts)에도 verify_numbers.py가 있다 — 파일로 직접, 시험 안에서 읽는다(수집 때 sys.path를 바꾸지 않게)
    spec = importlib.util.spec_from_file_location("hg_verify_numbers", Path(dart_q.__file__).with_name("verify_numbers.py"))
    verify_numbers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify_numbers)
    b = tmp_path / "X"
    (b / "research").mkdir(parents=True)
    (b / "meta.json").write_text(json.dumps({"name": "없는회사"}), encoding="utf-8")
    (b / "research" / "W01.md").write_text("공시 단기차입금 26,056백만원", encoding="utf-8")
    (b / "research" / "sources_check_industry.md").write_text("라인 규모 98,765장", encoding="utf-8")
    monkeypatch.setattr(verify_numbers, "DATA", tmp_path)
    s = verify_numbers.sources("X")
    assert "research/W01.md" in s and "research/sources_check_industry.md" in s

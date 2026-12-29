import pandas as pd
import pytest

import audits

Q = pd.DataFrame({"q": ["2025Q4", "2026Q1", "2026Q2", "2026Q3"],
                  "rev": [1421.3, 1503.2, 1641.8, 1460.0], "op": [523.6, 554.8, 620.0, 445.0],
                  "ni": [429.8, 459.1, 545.8, 410.8],
                  "rev_ttm": [5019.0, 5534.4, 5893.6, 6026.4], "op_ttm": [1786.3, 1965.9, 2124.4, 2143.9]})
A = pd.DataFrame({"rev": [3340.0, 5019.0], "op": [1092.3, 1786.3], "ni": [836.8, 1489.2]},
                 index=pd.Index([2024, 2025], name="year"))


def pa(s):
    return audits.period_audit(s, Q, A)


def test_period_mismatch():
    bad = pa("3Q26 영업이익 620억원을 냈다.")
    assert len(bad) == 1 and "445" in bad[0] and "2026Q3" in bad[0]
    assert pa("3Q26 영업이익 445억원을 냈다.") == []
    assert len(pa("2026년 3분기 영업이익은 620억원이다.")) == 1
    assert pa("2026년 3분기 매출은 1,460억원, 영업이익은 445억원이다.") == []


def test_ttm_and_year():
    assert len(pa("TTM 영업이익 2,124억원이다.")) == 1
    assert pa("최근 4개 분기 영업이익 2,144억원이다.") == []
    assert pa("2025년 매출 5,019억원을 기록했다.") == []
    assert len(pa("2025년 매출 4,682억원을 기록했다.")) == 1
    assert pa("TTM 순이익 1,845억원이다.") == []  # ni 4개 분기 합 1,845.5


def test_estimates_skipped():
    assert pa("4Q26 영업이익 700억원(기본 추정)") == []          # 미공시 분기
    assert pa("KB는 3Q26 영업이익을 520억원으로 예상했다.") == []  # 증권사 전망
    assert pa("3Q26 영업이익 컨센서스 520억원을 밑돌았다.") == []
    assert pa("2027년 매출 8,300억원을 본다.") == []              # annual에 없는 해
    assert pa("2026E 매출 6,800억원, 2025년 매출 대비 늘어난다.") == []


def test_units():
    assert pa("3Q26 매출 0.146조원이다.") == []
    assert len(pa("3Q26 매출 0.164조원이다.")) == 1
    assert pa("3Q26 영업이익률 30.5%로 7.3%p 내렸다.") == []
    assert pa("3Q26 매출 146,000백만원이다.") == []  # 백만원은 대상 아님


def test_cumulative_and_delta_skipped():
    assert pa("2026년 3분기 누적 매출 4,605억원이다.") == []
    assert pa("3Q26 영업이익은 전 분기보다 175억원 줄었다.") == []  # 증감 폭은 수준이 아니다
    assert pa("2026년 12월 1일 매출 100억원 계약을 공시했다.") == []  # 날짜
    assert pa("3Q26 매출총이익 595억원이다.") == []                 # 다른 계정
    assert pa("2Q26 영업이익 620억원에서 3Q26 445억원으로 줄었다.") == []  # 기간 둘 → 대조 안 함


def test_sign():
    assert len(audits.sign_audit("영업이익은 620억원에서 445억원으로 늘었다.")) == 1
    assert audits.sign_audit("영업이익은 620억원에서 445억원으로 줄었다.") == []
    assert audits.sign_audit("매출은 1,327억원에서 1,460억원으로 증가했다.") == []
    assert len(audits.sign_audit("매출은 1,327억원에서 1,460억원으로 10% 감소했다.")) == 1
    assert audits.sign_audit("영업손실은 100억원에서 50억원으로 개선됐다.") == []  # 손실·비용의 개선/악화는 방향이 뒤집힌다


def test_check_reads_files(tmp_path, monkeypatch):
    monkeypatch.setattr(audits, "DATA", tmp_path)
    b = tmp_path / "X"
    b.mkdir()
    assert audits.check("X")  # report.md 없음
    Q.to_csv(b / "quarterly.csv", index=False, encoding="utf-8-sig")
    A.to_csv(b / "annual.csv", encoding="utf-8-sig")
    (b / "report.md").write_text("# 제목\n\n3Q26 **영업이익** 445억원.\n\n# 부록\n\n3Q26 매출 999억원이다.\n"
                                 "영업이익은 620억원에서 445억원으로 늘었다.\n", encoding="utf-8")
    probs = audits.check("X")
    assert len(probs) == 2 and any("기간" in p for p in probs) and any("방향" in p for p in probs)

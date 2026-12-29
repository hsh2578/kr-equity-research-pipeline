"""검수 반영 게이트(fixes.md)·반론 반영·coverage 범용화·--finish PDF."""
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import thesis_check  # noqa: E402
import coverage as C  # noqa: E402

FC = """# 검수

## 다시 계산해 맞은 것
1. 맞은 것은 세지 않는다

## 심각

1. body/08.md:9 — 틀림
   - 하위 항목은 세지 않는다

## 중간

2. body/07.md:8 — 3년 → 4년
3. body/07.md:18 — 85%

## 사소

4. body/07.md:12 — 사소한 것
"""


@pytest.fixture
def d(tmp_path, monkeypatch):
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    base = tmp_path / "111111"
    base.mkdir()
    (base / "thesis.md").write_text("논지", encoding="utf-8")
    old = time.time() - 100
    os.utime(base / "thesis.md", (old, old))
    return base


def test_no_factcheck_is_draft(d):
    assert thesis_check.review_missing("111111")


def test_missing_fix_items(d):
    (d / "factcheck_r1b.md").write_text(FC, encoding="utf-8")
    assert thesis_check.review_missing("111111") == ["factcheck_r1b#1", "factcheck_r1b#2", "factcheck_r1b#3"]


def test_all_fixed(d):
    (d / "factcheck_r1b.md").write_text(FC, encoding="utf-8")
    (d / "fixes.md").write_text("# 반영\n- factcheck_r1b#1: 고침 — 저가형으로\n- factcheck_r1b#2: 반박 — 원천이 3년\n"
                                "- factcheck_r1b#3: 보류 — 회사 확인 중\n", encoding="utf-8")
    assert thesis_check.review_missing("111111") == []


def test_bad_verdict_or_no_reason_counts_missing(d):
    (d / "factcheck_r1b.md").write_text(FC, encoding="utf-8")
    (d / "fixes.md").write_text("- factcheck_r1b#1: 고침 — 됨\n- factcheck_r1b#2: 몰라 — 이유\n- factcheck_r1b#3: 고침\n", encoding="utf-8")
    assert thesis_check.review_missing("111111") == ["factcheck_r1b#2", "factcheck_r1b#3"]


def test_chief_review_counts_like_factcheck(d):
    """센터장 원고 리뷰(chief_review.md)도 심각·중간마다 fixes.md 처리 줄을 센다. 검수(factcheck)를 대신하지는 않는다."""
    (d / "chief_review.md").write_text(FC, encoding="utf-8")
    assert thesis_check.review_missing("111111")[0].startswith("검수 없음")
    (d / "factcheck_r1b.md").write_text("## 심각\n", encoding="utf-8")
    assert thesis_check.review_missing("111111") == ["chief_review#1", "chief_review#2", "chief_review#3"]
    (d / "fixes.md").write_text("".join(f"- chief_review#{n}: 고침 — 됨\n" for n in (1, 2, 3)), encoding="utf-8")
    assert thesis_check.review_missing("111111") == []


def test_stale_factcheck_is_draft(d):
    (d / "factcheck_r1b.md").write_text("## 심각\n", encoding="utf-8")
    old = time.time() - 1000
    os.utime(d / "factcheck_r1b.md", (old, old))
    assert thesis_check.review_missing("111111")


def test_pdf_name_uses_gate(d, tmp_path, monkeypatch):
    import build_pdf
    monkeypatch.setattr(build_pdf, "OUT", tmp_path / "out")
    meta = {"name": "가나"}
    (d / "factcheck_r1b.md").write_text(FC, encoding="utf-8")
    assert build_pdf.out_path(meta, "111111", "2026-12-07").name == "가나_2026-12-07_초안.pdf"
    (d / "fixes.md").write_text("".join(f"- factcheck_r1b#{n}: 고침 — 됨\n" for n in (1, 2, 3)), encoding="utf-8")
    assert build_pdf.out_path(meta, "111111", "2026-12-07").name == "가나_2026-12-07.pdf"


# 2. 반론 반영
def test_rebuttal_handling(d):
    (d / "challenge.md").write_text("### 반론 1 : 가\n- 100\n\n### 반론 2 : 나\n- 200\n\n### 반론 3 : 다\n- 300\n",
                                    encoding="utf-8")
    (d / "thesis.md").write_text("## 반박 반영\n- 반론 1(가) — 받아들임.\n- 반론 3 — 일부 반박.\n반론 2는 아래에서\n",
                                 encoding="utf-8")
    assert thesis_check._answers(d) == ["thesis.md: 반론 2 처리 없음 — '반론 2 — 받아들임|반박|일부 — 이유' 한 줄"]
    assert any("반론 2 처리 없음" in p for p in thesis_check.check("111111"))


# 3. coverage 범용화
def _cov(tmp_path, monkeypatch, md):
    monkeypatch.setattr(C, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    (tmp_path / "X" / "report.md").write_text(md, encoding="utf-8")
    return dict(C.check("X"))


def test_cov_jo_won(tmp_path, monkeypatch):
    md = "2023년 매출은 1.2조원, 2024년 매출은 1.5조 원, 2025년은 1,800억 원이다. 분기 CAPEX는 2,000억 원이다.\n"
    r = _cov(tmp_path, monkeypatch, md)
    assert r["연간 흐름(3년 이상 숫자)"] == "있음"
    assert r["분기 CAPEX 규모"] == "있음"


def test_cov_fin_na(tmp_path, monkeypatch):
    md = "단일 부문이라 부문별 이익은 해당 없음.은행이라 CAPEX는 해당없음이다. 판관비율 해당 없음.\n원가율은 해당 없음\n"
    r = _cov(tmp_path, monkeypatch, md)
    for n in ("CAPEX·시설투자 공시", "분기 CAPEX 규모", "부문별 손익"):
        assert r[n] == "해당없음(명시)", n
    assert r["판관비율"] in ("있음", "해당없음(명시)")


def test_cov_fin_na_needs_same_sentence(tmp_path, monkeypatch):
    r = _cov(tmp_path, monkeypatch, "CAPEX를 본다. 그건 해당 없음.\n")
    assert r["CAPEX·시설투자 공시"] == "빠짐"


@pytest.mark.parametrize("tbl", ["{{table:financials}}", "| 영업활동현금흐름 | 1 | 2 |\n| 순차입금 | 3 | 4 |"])
def test_cov_financials_table(tmp_path, monkeypatch, tbl):
    r = _cov(tmp_path, monkeypatch, f"# 부록\n\n{tbl}\n")
    for n in C.FIN_TABLE:
        assert r[n] != "빠짐", n
    assert r["판관비율"] == "빠짐"


# 4. --finish가 PDF까지
def _finish(tmp_path, monkeypatch, pdf):
    import research
    import style_lint
    import track
    import build_pdf
    monkeypatch.setattr(research, "DATA", tmp_path)
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    (tmp_path / "X" / "body").mkdir(parents=True)
    monkeypatch.setattr(research, "run", lambda *a, **k: True)
    monkeypatch.setattr(research, "numbers", lambda code: True)
    monkeypatch.setattr(style_lint, "join_body", lambda code: False)
    monkeypatch.setattr(track, "snapshot", lambda code: None)
    monkeypatch.setattr(build_pdf, "build", pdf)
    research.finish("X")


def test_finish_builds_pdf(tmp_path, monkeypatch, capsys):
    called = []
    _finish(tmp_path, monkeypatch, lambda code: called.append(code) or tmp_path / "a.pdf")
    assert called == ["X"]
    assert "검수 반영" in capsys.readouterr().out  # factcheck 없음 → 빠진 항목 안내


def test_finish_pdf_failure_only_warns(tmp_path, monkeypatch, capsys):
    def boom(code):
        raise RuntimeError("chromium 없음")
    _finish(tmp_path, monkeypatch, boom)
    assert "[경고] PDF" in capsys.readouterr().out


def test_finish_pdf_skips_without_playwright(tmp_path, monkeypatch, capsys):
    def noimp(code):
        raise ModuleNotFoundError("No module named 'playwright'", name="playwright")
    _finish(tmp_path, monkeypatch, noimp)
    assert "건너뜀" in capsys.readouterr().out

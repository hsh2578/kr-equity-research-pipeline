"""--finish --lite(가벼운 판 평가용): 숫자 대조·출처·절 순서만 막고 나머지 관문은 경고, 결과물 이름에 '_lite', 센터장 원고 리뷰 없음 허용."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import research  # noqa: E402
import style_lint  # noqa: E402
import thesis_check  # noqa: E402

ORDER = ["기업개요", "산업현황", "투자포인트", "실적 추이 및 전망", "증권사 시각", "Valuation", "리스크", "향후 이벤트"]


def _finish(tmp_path, monkeypatch, failing, order=ORDER):
    import track
    import build_pdf
    monkeypatch.setenv("HG_LITE", "")   # 되돌릴 값을 기록(finish가 os.environ에 직접 쓴다)
    monkeypatch.setattr(research, "DATA", tmp_path)
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    (tmp_path / "X" / "body").mkdir(parents=True)
    (tmp_path / "X" / "report.md").write_text("# 제목\n\n" + "".join(f"## {h}\n\n본문.\n\n" for h in order) + "# 부록\n", encoding="utf-8")
    calls = []
    monkeypatch.setattr(research, "run", lambda step, *a, **k: calls.append(a[0]) or a[0] not in failing)
    monkeypatch.setattr(research, "numbers", lambda code: True)
    monkeypatch.setattr(style_lint, "join_body", lambda code: False)
    monkeypatch.setattr(track, "snapshot", lambda code: None)
    monkeypatch.setattr(build_pdf, "build", lambda code: tmp_path / "a.pdf")
    research.finish("X", lite=True)
    return calls


def test_lite_other_gates_only_warn(tmp_path, monkeypatch, capsys):
    calls = _finish(tmp_path, monkeypatch, {"thesis_check.py", "kpi_check.py", "coverage.py", "style_lint.py"})
    assert "build_docx.py" in calls and os.environ.get("HG_LITE") == "1"
    out = capsys.readouterr().out
    assert "[중단]" not in out and "가벼운 판" in out


def test_lite_blocks_numbers_and_sources(tmp_path, monkeypatch, capsys):
    for py in ("citations.py", "verify_numbers.py", "audits.py"):
        calls = _finish(tmp_path / py, monkeypatch, {py})
        assert "build_docx.py" not in calls, py
    assert "[중단]" in capsys.readouterr().out


def test_lite_blocks_section_order(tmp_path, monkeypatch, capsys):
    calls = _finish(tmp_path, monkeypatch, set(), order=[ORDER[2], ORDER[0], *ORDER[1:2], *ORDER[3:]])
    assert "build_docx.py" not in calls
    assert "절 순서" in capsys.readouterr().out


def test_lite_review_and_name(tmp_path, monkeypatch):
    import build_pdf
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    d = tmp_path / "111111"
    d.mkdir()
    for f in ("thesis.md", "pitch.md"):
        (d / f).write_text("논지", encoding="utf-8")
        old = time.time() - 100
        os.utime(d / f, (old, old))
    (d / "factcheck_r1.md").write_text("## 심각\n\n1. x\n", encoding="utf-8")
    (d / "fixes.md").write_text("- factcheck_r1#1: 고침 — 됨\n", encoding="utf-8")
    monkeypatch.setenv("HG_LITE", "")
    assert any("센터장 원고 리뷰 없음" in x for x in thesis_check.review_missing("111111"))   # 지금 판은 그대로
    assert not build_pdf.out_path({"name": "가"}, "111111", "2026-12-07").stem.endswith("_lite")
    monkeypatch.setenv("HG_LITE", "1")
    assert thesis_check.review_missing("111111") == []
    assert build_pdf.out_path({"name": "가"}, "111111", "2026-12-07").name == "가_2026-12-07_lite.pdf"


def test_lite_skips_direct_cover(tmp_path, monkeypatch):
    """가벼운 판에는 cards_analyst.md·cards_industry_*.md가 없다 — 직접 정독 덮음 경고를 끈다. 지금 판은 그대로 경고."""
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    (d / "reading_tasks.md").write_text("### A. 핵심\n- [R01] 심층 · [애널리스트 직접 정독] 쪽 이미지 R01:1-3\n", encoding="utf-8")
    monkeypatch.setenv("HG_LITE", "")
    assert any("직접 정독 R01" in w for w in thesis_check.direct_cover("X"))
    monkeypatch.setenv("HG_LITE", "1")
    assert thesis_check.direct_cover("X") == []


def test_lite_counts_chief_review_when_present(tmp_path, monkeypatch):
    """가벼운 판 원고 리뷰(2026-12-08 도입): chief_review.md가 있으면 심각·중간마다 fixes.md 처리 줄을 센다. 없으면 요구하지 않는다(위 테스트)."""
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    monkeypatch.setenv("HG_LITE", "1")
    d = tmp_path / "111111"
    d.mkdir()
    for f in ("thesis.md", "pitch.md"):
        (d / f).write_text("논지", encoding="utf-8")
        old = time.time() - 100
        os.utime(d / f, (old, old))
    (d / "factcheck_r1.md").write_text("## 심각\n\n1. x\n", encoding="utf-8")
    (d / "chief_review.md").write_text("## 판정\n고친 뒤 발간\n\n## 심각\n\n1. a\n\n## 중간\n\n2. b\n\n## 경미\n\n3. c\n\n"
                                       "## 피치 지시 반영\n\n| 지시 | 반영 |\n|---|---|\n| 1 | ○ |\n", encoding="utf-8")
    (d / "fixes.md").write_text("- factcheck_r1#1: 고침 — 됨\n- chief_review#1: 고침 — 됨\n", encoding="utf-8")
    assert thesis_check.review_missing("111111") == ["chief_review#2"]   # 경미(3)는 세지 않는다
    with open(d / "fixes.md", "a", encoding="utf-8") as f:
        f.write("- chief_review#2: 반박 — R03-p4 원문 값\n")
    assert thesis_check.review_missing("111111") == []


def test_lite_finish_skips_heavy_thesis_format(tmp_path, monkeypatch):
    """가벼운 판 thesis(원리·숫자 연결·증거·시점)는 지금 판 형식(돈 버는 방식·유형·동력·강도·challenge.md)과 다르다 —
    --finish --lite에서 지금 판 형식 검사 13개가 매번 '실패'로 떴다(덕산·두산테스나 2026-12-08). 지금 판은 그대로."""
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    (tmp_path / "X" / "thesis.md").write_text("## 투자포인트\n### 1. 매출이 는다\n- 원리: a\n", encoding="utf-8")
    monkeypatch.setenv("HG_LITE", "")
    assert thesis_check.check("X")
    monkeypatch.setenv("HG_LITE", "1")
    assert thesis_check.check("X") == [] and thesis_check.warnings("X") == []

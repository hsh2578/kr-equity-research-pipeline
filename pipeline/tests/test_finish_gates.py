"""--finish 관문을 끝까지 돌려 모아 멈춘다 · 검수 번호 중복 · 빈 소제목 · 부록 IR 질문 번호 목록."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import research  # noqa: E402
import style_lint  # noqa: E402
import thesis_check  # noqa: E402


# 1. --finish: 걸린 관문을 모두 돌린 뒤 한 번에 멈춘다
def _finish(tmp_path, monkeypatch, failing):
    import track
    import build_pdf
    monkeypatch.setattr(research, "DATA", tmp_path)
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    (tmp_path / "X" / "body").mkdir(parents=True)
    calls = []
    monkeypatch.setattr(research, "run", lambda step, *a, **k: calls.append(a[0]) or a[0] not in failing)
    monkeypatch.setattr(research, "numbers", lambda code: True)
    monkeypatch.setattr(style_lint, "join_body", lambda code: False)
    monkeypatch.setattr(track, "snapshot", lambda code: None)
    monkeypatch.setattr(build_pdf, "build", lambda code: tmp_path / "a.pdf")
    research.finish("X")
    return calls


def test_finish_runs_all_gates_then_stops(tmp_path, monkeypatch, capsys):
    calls = _finish(tmp_path, monkeypatch, {"thesis_check.py", "coverage.py", "style_lint.py"})
    for py in ("thesis_check.py", "kpi_check.py", "citations.py", "verify_numbers.py", "audits.py", "coverage.py", "style_lint.py"):
        assert py in calls, py
    assert "build_docx.py" not in calls
    out = capsys.readouterr().out
    assert out.count("[중단]") == 1
    assert "3개" in out and "논지·반박" in out and "문체·구성" in out


def test_finish_all_pass_builds_word_with_hint(tmp_path, monkeypatch, capsys):
    calls = _finish(tmp_path, monkeypatch, set())
    assert "build_docx.py" in calls
    out = capsys.readouterr().out
    assert thesis_check.FIX_FORMAT in out  # fixes.md 형식 예시가 --finish 출력에도


# 2. 검수 반영: factcheck_r1a~d 모두 · 파일 안 번호 중복
FC_DUP = "## 심각\n\n1. a\n2. b\n\n## 중간\n\n1. c\n\n## 경미\n\n1. d\n"


def _base(tmp_path, monkeypatch):
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    base = tmp_path / "111111"
    base.mkdir()
    (base / "thesis.md").write_text("논지", encoding="utf-8")
    old = time.time() - 100
    os.utime(base / "thesis.md", (old, old))
    return base


def test_review_four_parallel_files(tmp_path, monkeypatch):
    d = _base(tmp_path, monkeypatch)
    for s in "abcd":
        (d / f"factcheck_r1{s}.md").write_text("## 심각\n\n1. x\n", encoding="utf-8")
    assert thesis_check.review_missing("111111") == [f"factcheck_r1{s}#1" for s in "abcd"]


def test_review_duplicate_numbers_fail(tmp_path, monkeypatch):
    d = _base(tmp_path, monkeypatch)
    (d / "factcheck_r1a.md").write_text(FC_DUP, encoding="utf-8")
    (d / "fixes.md").write_text("- factcheck_r1a#1: 고침 — 됨\n- factcheck_r1a#2: 고침 — 됨\n", encoding="utf-8")
    miss = thesis_check.review_missing("111111")
    assert len(miss) == 1 and "번호를 파일 전체에서 이어 매긴다" in miss[0] and "factcheck_r1a" in miss[0]


# 3. style_lint: 빈 소제목 · IR 질문 번호 목록
def test_empty_heading():
    md = "## 투자포인트\n\n### 가\n\n### 나\n\n본문.\n\n### 다\n\n#### 세부\n\n내용\n\n### 끝\n\n# 부록\n\n## 확인이 필요한 질문\n\n1. a\n2. b\n"
    out = style_lint.empty_headings(md)
    assert len(out) == 2 and "### 가" in out[0] and "### 끝" in out[1]


def test_ir_questions_paragraph():   # 2026-12-08: 이 검사는 thesis_check.questions 한 곳
    md = "## 리스크\n\n본문.\n\n# 부록\n\n## 확인이 필요한 질문\n\n1) 가는? 2) 나는? 3) 다는?\n\n## 재무\n\n1. x\n2. y\n"
    assert any("번호 목록" in x for x in thesis_check.questions(md))
    assert style_lint.empty_headings(md) == []
    ok = md.replace("1) 가는? 2) 나는? 3) 다는?", "중요도 순.\n\n1. 가는?\n2. 나는?\n3. 다는?")
    assert thesis_check.questions(ok) == []

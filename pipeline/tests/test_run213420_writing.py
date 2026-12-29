"""덕산네오룩스(213420) 실행에서 사용자가 지적한 글쓰기 문제 — 그림·표 '자료:' 줄, 투자포인트 성격, 출처 없는 수식어,
산업현황 깊이, 도표 계획의 모르는 이름, fixes.md 형식 안내."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import style_lint as sl  # noqa: E402
import thesis_check  # noqa: E402


# 1. 그림·표 아래 3줄 안 '자료:' 줄(실패)
def _body(tmp_path, monkeypatch, files):
    monkeypatch.setattr(sl, "DATA", tmp_path)
    b = tmp_path / "X" / "body"
    b.mkdir(parents=True)
    for name, text in files.items():
        (b / name).write_text(text, encoding="utf-8")
    return sl.source_lines(tmp_path / "X")


def test_figure_without_source_line_fails(tmp_path, monkeypatch):
    out = _body(tmp_path, monkeypatch, {"02_기업개요.md": "## 기업개요\n\n![공정도](captures/a.png)\n\n해석 문단이다.\n"})
    assert len(out) == 1 and "body/02_기업개요.md:3" in out[0]


def test_figure_and_table_with_source_line_pass(tmp_path, monkeypatch):
    md = ("## 기업개요\n\n![공정도](captures/a.png)\n\n자료: 회사 IR, 한국IR협의회\n\n해석.\n\n"
          "| 항목 | 값 |\n|---|---|\n| 매출 | 1 |\n\n주: 연결 기준\n자료: DART\n")
    assert _body(tmp_path, monkeypatch, {"02_기업개요.md": md}) == []


def test_table_without_source_line_fails(tmp_path, monkeypatch):
    md = "## 실적\n\n| 항목 | 값 |\n|---|---|\n| 매출 | 1 |\n\n표 설명 문단.\n"
    out = _body(tmp_path, monkeypatch, {"05_실적.md": md})
    assert len(out) == 1 and "body/05_실적.md:5" in out[0]


def test_code_tables_with_own_source_are_exempt(tmp_path, monkeypatch):
    md = "{{table:forecast}}\n\n글.\n\n{{table:quarterly}}\n\n{{table:estimate}}\n\n글.\n"
    out = _body(tmp_path, monkeypatch, {"01_요약.md": md})
    assert len(out) == 1 and "{{table:estimate}}" in out[0]  # estimate_tables.md에는 '자료:' 줄이 없다


def test_lint_includes_source_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(sl, "negative_claims", lambda code, md: [])
    _body(tmp_path, monkeypatch, {"02_기업개요.md": "# 가 : 나\n\n## 기업개요\n\n![공정도](captures/a.png)\n\n해석.\n"})
    (tmp_path / "X" / "report.md").write_text("# 가 : 나\n\n## 기업개요\n\n![공정도](captures/a.png)\n\n해석.\n", encoding="utf-8")
    assert any("자료:" in m and "body/02_기업개요.md:5" in m for m in sl.lint("X"))


# 2. 투자포인트 소제목이 하락·제약형(경고)
def test_point_headings_negative_warns():
    md = ("# 가 : 나\n\n## 투자포인트\n\n### 단가 인하가 가를 본체 이익률\n\n글.\n\n### 폴더블 물량 확대로 늘어날 소재 매출\n\n글.\n\n"
          "### 인도 지연이 묶은 수주잔고\n\n글.\n\n## 실적\n\n### 부담 없는 실적\n")
    out = sl.point_headings(md)
    assert len(out) == 2
    assert "가를" in out[0] and "리스크·Valuation" in out[0]


# 3. 출처 없는 최상급·반복 수식어(경고)
def test_unsourced_superlatives():
    md = ("## 기업개요\n\n동사는 국내 최대 OLED 소재사다. 동사는 세계 최초로 양산했다 [D20]. "
          "신규 고객을 거듭 확보했다(신한투자증권, 2026년 2월). 매출이 늘었다. 매출은 늘 수 있고 출하도 늘 것으로 본다. 회사는 늘 1위였다.\n\n# 부록\n\n업계 최고다.\n")
    out = sl.unsourced_superlatives(md)
    assert len(out) == 2
    assert "국내 최대" in out[0] and "'늘'" in out[1]


# 4. 산업현황 깊이(실패)
def test_industry_depth_shallow():
    md = "# 가 : 나\n\n## 산업현황\n\n![a](captures/a.png)\n\n짧은 글이다.\n\n## 투자포인트\n\n글.\n"
    out = " ".join(sl.industry_depth(md))
    assert "그림 1장" in out and "시장 규모" in out and "서술" in out


def test_industry_depth_ok():
    para = "OLED 소재 시장은 패널 출하와 패널당 사용량으로 움직이며 고객의 모델 채택에 따라 공급사 순위가 바뀐다. " * 8
    md = ("# 가 : 나\n\n## 산업현황\n\n" + "![a](captures/a.png)\n\n자료: X\n\n" * 3
          + "시장 규모는 2026년 357억달러로 줄고 연평균 6.4% 성장이 전망된다.\n\n" + (para + "\n\n") * 8 + "## 투자포인트\n\n글.\n")
    assert sl.industry_depth(md) == []


# 5. plan_charts: 모르는 기본 도표 이름이면 쓸 수 있는 이름을 함께


# 6. thesis_check: fixes.md 형식 안내
def test_fix_hint_shows_format(tmp_path, monkeypatch):
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    (tmp_path / "Y").mkdir()
    msg = thesis_check.review_hint("Y")
    assert "- factcheck_r1a#1: 고침 — " in msg and "#심각1" in msg


# 7. 본문 투자포인트 수 = thesis.md 투자포인트 수(실패) — 덕산네오룩스: 논지 대신 쟁점 목록을 옮겨 4개
def test_thesis_points_count(tmp_path):
    (tmp_path / "thesis.md").write_text("## 투자포인트 후보\n| a |\n## 투자포인트\n- 재평가 변수: x\n### 가\n- 유형: x\n### 나\n- 유형: x\n## 반론 반영\n", encoding="utf-8")
    md = "# 가 : 나\n\n## 투자포인트\n\n### 가\n\n글.\n\n### 나\n\n글.\n\n### 다\n\n글.\n\n## 실적\n\n### 라\n"
    out = sl.thesis_points(md, tmp_path)
    assert len(out) == 1 and "3개" in out[0] and "2개" in out[0] and "가 / 나" in out[0]
    assert sl.thesis_points(md.replace("### 다\n\n글.\n\n", ""), tmp_path) == []
    (tmp_path / "thesis.md").write_text("## 돈 버는 방식\n글\n", encoding="utf-8")   # 옛 형식 논지는 건너뛴다
    assert sl.thesis_points(md, tmp_path) == []


# 8. '자료:' 줄 안내 — 자체 도표는 charts/{id}.json의 src를 그대로 보여 준다
def test_source_line_hint_uses_chart_sidecar(tmp_path, monkeypatch):
    (tmp_path / "X" / "charts").mkdir(parents=True)
    (tmp_path / "X" / "charts" / "01_quarterly.json").write_text(json.dumps({"src": "자료: 가 분기보고서(DART)"}, ensure_ascii=False), encoding="utf-8")
    out = _body(tmp_path, monkeypatch, {"05_실적.md": "## 실적\n\n![분기 1](charts/01_quarterly.png)\n\n해석.\n"})
    assert len(out) == 1 and "'자료: 가 분기보고서(DART)' 한 줄" in out[0]

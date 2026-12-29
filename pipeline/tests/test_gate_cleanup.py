"""2026-12-08 검사 정리: 칸 채우기 검사 15개를 실패 → 경고로, 중복 검사 한 곳으로, 코드↔문서 어긋남(A1~A6·A13·A14·A19)."""
import json
import os
import time

import pytest

import citations
import issue_cards as ic
import research
import style_lint as sl
import thesis_check as tc
from test_thesis_points import GOOD

W = tc.WARN


# 1. thesis_check: 칸 채우기는 경고(WARN 접두), 뼈대는 실패
def _fails(ps):
    return [p for p in ps if not p.startswith(W)]


def _warns(ps):
    return [p for p in ps if p.startswith(W)]


def test_points_fill_rules_are_warnings():
    assert any("원리" in p for p in _warns(tc.points(GOOD.replace("- 원리: 편광판이 빛 50% 이상 차단 → COE로 편광판 제거 → 내부 반사를 막을 검은 PDL 필요\n", ""))))
    assert any("동력" in p for p in _fails(tc.points(GOOD.replace("- 동력: 편광판을 없앤 COE 패널에 Black PDL이 들어가 고객 패널 1장당 소재가 는다 [R97-p12]\n", ""))))
    assert _fails(tc.points(GOOD.replace("COE 구조도 + 고객 제품 로드맵 표(모델 × 연도)", "COE 구조도"))) == []      # 그림 낱말
    assert _fails(tc.points(GOOD.replace("폴더블 양산 공급 → 2026 2H 바형 첫 적용", "양산 중"))) == []              # 단계 형식
    assert _fails(tc.points(GOOD.replace("2027년 1분기 실적(신제품 채택 물량)", "다음 실적"))) == []               # 확인 시점 형식
    assert any("추정 반영은" in p for p in _fails(tc.points(GOOD.replace("- 추정 반영: 반영", "- 추정 반영: 모름"))))  # 추정 반영은 실패 그대로
    one_cand = GOOD.replace("| 중저가 OLED 회복 | R97 | 믹스·마진형 | 패널 수 | +10억 | 시장 기대 | 탈락(증거 약함) |\n", "")
    assert _fails(tc.points(one_cand)) == [] and any("후보" in p for p in _warns(tc.points(one_cand)))
    norerate = GOOD.replace("- 재평가 변수: Black PDL 고마진 제품 비중 — 소재 피어 대비 PER 할인의 원인\n", "")
    assert _fails(tc.points(norerate)) == [] and any("재평가 변수" in p for p in _warns(tc.points(norerate)))
    assert all(p.startswith(W) for p in tc.turnaround(GOOD, loss=True))


def test_point_count_lives_in_style_lint():
    one = GOOD.split("### PSPI")[0]
    assert not any("2~3개" in p for p in tc.points(one))           # thesis_check.points는 개수를 안 본다
    assert any("2~3개" in p for p in sl.point_count(one))
    assert sl.point_count(GOOD) == []


def test_industry_kind_fullwidth_colon():
    md = "## 돈 버는 방식\n- 수요 단위: 매출 = 고객 팹 투자 × 적용 공정 수\n- 산업 유형： 채택 변수형 — 독점 니치\n"
    assert tc.demand(md) == []


def test_appendix_questions_need_two_numbered_lines():
    assert tc.questions("# 부록\n\n## 확인이 필요한 질문\n\n1. a\n2. b\n") == []
    assert any("번호 목록" in p for p in tc.questions("# 부록\n\n## 확인이 필요한 질문\n\n1) 가는? 2) 나는?\n"))


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    d = tmp_path / "111111"
    d.mkdir()
    return d


def test_check_splits_fails_and_warnings(base):
    (base / "thesis.md").write_text("## 돈 버는 방식\n짧다\n## 시장 쟁점\n배당 얘기만 한다\n", encoding="utf-8")
    (base / "broker_views.json").write_text(json.dumps({"갈림": [{"쟁점": "4분기 이연 물량"}]}, ensure_ascii=False), encoding="utf-8")
    fails, warns = tc.check("111111", plan=True), tc.warnings("111111", plan=True)
    assert not any("40자" in p or "갈림" in p for p in fails)
    assert any("40자" in p for p in warns) and any("갈림" in p for p in warns)
    assert not any(p.startswith(W) for p in warns)   # 접두는 떼고 돌려준다
    assert any("가치 변수" in p for p in fails)       # 소제목이 없는 것은 실패 그대로


def test_pitch_gate(base):
    assert tc.pitch_gate("111111") == (True, "")                       # 옛 종목(pitch.md 없음)
    (base / "pitch.md").write_text("피치", encoding="utf-8")
    assert tc.pitch_gate("111111")[0] is False                         # 심사 전
    (base / "chief_pitch.md").write_text("## 1차\n판정: 통과 | 반려\n", encoding="utf-8")
    assert tc.pitch_gate("111111")[0] is False                         # 빈 양식
    (base / "chief_pitch.md").write_text("## 1차\n판정: 반려\n", encoding="utf-8")
    assert tc.pitch_gate("111111")[0] is False
    (base / "chief_pitch.md").write_text("## 1차\n판정: 반려\n## 재심\n판정: 통과\n", encoding="utf-8")
    assert tc.pitch_gate("111111") == (True, "")
    (base / "chief_pitch.md").write_text("## 1차\n판정: 반려\n## 재심\n판정: 반려\n### 본문에서 고칠 것\n1. x\n", encoding="utf-8")
    ok, msg = tc.pitch_gate("111111")
    assert ok and "본문에서 고칠 것" in msg                             # 세 번째 심사는 없다 — 안고 진행


def test_chief_review_missing_is_draft_except_old_stock(base):
    """센터장 원고 리뷰가 없으면 _초안(사용자 2026-12-08). pitch.md가 없는 옛 종목은 pitch_gate처럼 건너뛰고 경고만."""
    (base / "thesis.md").write_text("논지", encoding="utf-8")
    old = time.time() - 100
    os.utime(base / "thesis.md", (old, old))
    (base / "factcheck_r1a.md").write_text("## 심각\n\n1. x\n", encoding="utf-8")
    assert tc.review_missing("111111") == ["factcheck_r1a#1"]          # 옛 종목: _초안은 검수만으로 정한다
    assert any("chief_review.md" in w for w in tc.warnings("111111"))
    (base / "pitch.md").write_text("# 피치", encoding="utf-8")
    miss = tc.review_missing("111111")
    assert miss[0] == "factcheck_r1a#1" and any("chief_review.md" in m for m in miss)   # 새 종목: 원고 리뷰 없음 → _초안
    assert not any("chief_review.md" in w for w in tc.warnings("111111"))              # 실패로 셌으니 경고는 겹쳐 내지 않는다
    (base / "chief_review.md").write_text("## 심각\n\n1. y\n", encoding="utf-8")
    assert sorted(tc.review_missing("111111")) == ["chief_review#1", "factcheck_r1a#1"]
    (base / "pitch.md").unlink()
    (base / "chief_review.md").unlink()
    (base / "factcheck_r1a.md").unlink()
    assert "factcheck_r1a.md" in tc.review_missing("111111")[0]         # 이름 규칙을 메시지에 적는다


# 2. style_lint: 경고로 내린 것은 lint()에 없고 warnings()에 있다
def test_style_lint_moved_to_warnings(tmp_path, monkeypatch):
    monkeypatch.setattr(sl, "DATA", tmp_path)
    for f in ("negative_claims", "stale_estimates", "reading_coverage", "unseen_citations"):
        monkeypatch.setattr(sl, f, lambda *a: [])
    d = tmp_path / "X"
    (d / "deep").mkdir(parents=True)
    (d / "deep" / "issue_map.md").write_text("- [핵심] 사실: 매출 999억원 [R01-p1]\n", encoding="utf-8")
    md = "\n\n".join(["# 제목에 콜론이 없다", "요약 문단.", "## 기업개요", "![a](charts/01_quarterly.png)", "글.",
                      "## 산업현황", "시장이 크다 [W01] [R01-p2].", "## 투자포인트", "### 하나", "턴키 납품.",
                      "![제목 숫자 없음](charts/02_annual.png)", "글.", "# 부록", "## 다른 것", "1. x"])
    (d / "report.md").write_text(md, encoding="utf-8")
    fails, warns = " ".join(sl.lint("X")), " ".join(sl.warnings("X"))
    for k in ("제목 형식", "산업현황 그림", "'턴키'", "[핵심] 노트"):
        assert k not in fails and k in warns, k
    assert "요약에 판정" in fails and "요약에 판정" not in warns             # 요약 판정은 실패로 되돌림(과거 실수 되살리기)
    assert "확인이 필요한 질문" not in fails                                   # thesis_check.questions가 본다
    assert not any("2개 이상" in x for x in sl.structure(md))                 # 개수는 thesis_points 한 곳
    assert fails.count("투자포인트가 2개 이상") == 1 and sl.thesis_points(md, d)


def test_nums_skip_w_citations():
    assert sl.nums("시장 24.4억달러 [W01] [W02-p3]") == ["24.4"]


# 3. 인용 정규식 한 곳(citations) — W 포함
def test_citations_w(tmp_path, monkeypatch):
    monkeypatch.setattr(citations, "DATA", tmp_path)
    d = tmp_path / "X"
    (d / "research").mkdir(parents=True)
    (d / "research" / "W01.md").write_text("w", encoding="utf-8")
    (d / "report.md").write_text("## 산업현황\n\n시장 [W01] [W09].\n", encoding="utf-8")
    out = citations.check("X", ids={})
    assert any("[W09]" in p for p in out) and not any("[W01]" in p for p in out)
    assert sl.CITE.pattern.startswith(citations.TAG.pattern) and citations.ID in ic.CITE.pattern


# 4. issue_cards ↔ card_format (A1~A3)
def test_cards_all_dash_lines_counted_and_subheads_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "cards_a.md").write_text("\n".join([
        "## K1 고객", "### [K1] a", "- 고객 로드맵: B사 2027 1H", "- 원 출처: Omdia 2025-10", "- 의미: 해석", "- 갈림: 해석",
        "#### 세부", "- 논리: 회사 몫이 움직인다", "- 사실: 1 [R01-p2]", "### 메모", "- 사실: 밖"]), encoding="utf-8")
    f, stats, _ = ic.merge("X")
    assert stats == {"K1": (1, 2)}                    # 고객 로드맵·논리(원 출처·의미·갈림은 빼고)
    t = f.read_text(encoding="utf-8")
    assert "#### 세부" in t and "회사 몫" in t and "밖" not in t


def test_direct_read_ignores_dropped_pages(tmp_path, monkeypatch):
    from research import MARK_AN
    monkeypatch.setattr(ic, "DATA", tmp_path)
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (tmp_path / "X" / "reading_tasks.md").write_text(f"### A. 핵심\n- [R02] 심층 · {MARK_AN}\n### B. 훑기\n", encoding="utf-8")
    (d / "cards_analyst.md").write_text("### [K1] a\n- 사실 [R01-p2]\n\n## 버린 쪽\nR02-p6, R02-p7\n", encoding="utf-8")
    assert ic.direct_unread("X") == ["R02(cards_analyst.md)"]
    (d / "cards_analyst.md").write_text("### [K1] a\n- 사실 [R01-p2]\n\n## 안 쓴 자료\n- R02: 다른 회사 장뿐\n", encoding="utf-8")
    assert ic.direct_unread("X") == []


# 5. research: --finish 경고 모음, verify_numbers 요약, 피치 관문
def test_verify_summary_picks_meaningful_lines():
    lines = ["숫자 3개: 원문일치 1, 출처없음 1, 우리 계산 1", "[출처없음]      123 ← …", "[우리 계산]  4 ← …"]
    assert research.verify_summary(lines) == lines[:2]


def test_finish_collects_warnings(tmp_path, monkeypatch, capsys):
    import build_pdf
    import track
    monkeypatch.setattr(research, "DATA", tmp_path)
    monkeypatch.setattr(tc, "DATA", tmp_path)
    (tmp_path / "X" / "body").mkdir(parents=True)

    def fake_run(step, *a, warns=None, **k):
        if warns is not None and a[0] == "style_lint.py":
            warns.append(f"{step}: [경고] 제목 형식")
        return True
    monkeypatch.setattr(research, "run", fake_run)
    monkeypatch.setattr(research, "numbers", lambda code: True)
    monkeypatch.setattr(sl, "join_body", lambda code: False)
    monkeypatch.setattr(track, "snapshot", lambda code: None)
    monkeypatch.setattr(build_pdf, "build", lambda code: tmp_path / "a.pdf")
    research.finish("X")
    out = capsys.readouterr().out
    assert "경고 1개" in out and "제목 형식" in out


def test_numbers_stops_on_pitch_reject(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(research, "DATA", tmp_path)
    monkeypatch.setattr(tc, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    (d / "pitch.md").write_text("피치", encoding="utf-8")
    (d / "chief_pitch.md").write_text("## 1차\n판정: 반려\n", encoding="utf-8")
    monkeypatch.setattr(research, "run", lambda *a, **k: pytest.fail("관문 전에 돌면 안 된다"))
    assert research.numbers("X") is False
    assert "피치" in capsys.readouterr().out


# 6. 실적 숫자 대조는 audits 한 곳 — body_vs_numbers는 확정 실적(매출·영업이익)을 period_audit에 넘긴다
def test_body_vs_numbers_leaves_actuals_to_period_audit():
    N = {"op.2025A": {"v": 600.0}, "op.2026F": {"v": 875.0}, "opm.2026Q3": {"v": 10.0}}
    assert sl.body_vs_numbers("2025년 영업이익 700억원을 기록했다.", N) == []
    assert len(sl.body_vs_numbers("2026년 영업이익은 897억원으로 전망된다.", N)) == 1
    assert len(sl.body_vs_numbers("3Q26 영업이익률은 12%였다.", N)) == 1


def test_lint_no_longer_runs_body_vs_numbers(tmp_path, monkeypatch):
    import audits
    monkeypatch.setattr(sl, "body_vs_numbers", lambda md, N: ["X"])
    monkeypatch.setattr(audits, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    (d / "report.md").write_text("# a : b\n", encoding="utf-8")
    (d / "numbers.json").write_text("{}", encoding="utf-8")
    assert "X" in audits.check("X")


# 7. coverage ↔ style_lint 충돌 패턴 정리
def test_coverage_patterns_do_not_require_flagged_words():
    import coverage
    pats = {n: p for n, p, _ in coverage.ITEMS}
    assert "약한 고리" not in pats["리스크"] and "우리 추정" not in pats["자체 추정(부문·시나리오)"]
    import re
    assert re.search(pats["비용 구조(원가율·판관비율)"], "원가 비중이 60%다")


# 8. 표지: 콜론 없는 제목
def test_cover_title_without_colon():
    import build_pdf
    assert build_pdf.cover_title("가나 : 핵심 사실", "가나") == "핵심 사실"
    assert build_pdf.cover_title("가나, 2027년 소재 회복", "가나") == "2027년 소재 회복"

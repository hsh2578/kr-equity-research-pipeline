"""실행 전 감사(2026-12-08, 덕산네오룩스 213420 처음부터 돌리기 전) — 막히거나 조용히 틀어지는 곳(종목 공통)."""
import os
import time
from datetime import datetime

import issue_cards as ic
import research
import sources
import style_lint as sl
import thesis_check as tc
from research import MARK_AN, MARK_IND, direct_ids
from test_reading_selection import add, save, setup


def _old(p, sec=100):
    t = time.time() - sec
    os.utime(p, (t, t))


# S1. 재실행 정리 — 판단·작성 산출물만 _이전_{시각}/으로, 수집 자료는 그대로, 같은 이름은 덮어쓰지 않는다
def test_archive_run_moves_judgment_outputs_only(tmp_path, monkeypatch):
    monkeypatch.setattr(research, "DATA", tmp_path)
    b = tmp_path / "X"
    for f in ["deep/cards_analyst.md", "deep/cards_r1.md", "deep/issue_map.md", "deep/issue_map_raw.md", "deep/edit_K1.md",
              "deep/broker_cards.md", "deep/skim_1.md", "deep/analyst_primary.md", "body/01_요약.md", "draft/02.md",
              "outline.md", "thesis.md", "pitch.md", "challenge.md", "chief_pitch.md", "chief_review.md", "factcheck_r1a.md",
              "fixes.md", "kpi_plan.json", "model_plan.json", "model.json", "panel_irc.md",
              # 수집 자료 — 남는다(numbers.json·research/는 2차 감사부터 보관 — test_audit2_fixes)
              "source_ids.json", "quarterly.csv", "reading_tasks.md", "pages/R01-p1.png", "tables/a.csv",
              "biz/2026Q3.md"]:
        (b / f).parent.mkdir(parents=True, exist_ok=True)
        (b / f).write_text("x", encoding="utf-8")
    now = datetime(2026, 12, 8, 9, 5)
    moved = research.archive_run("X", now)
    dst = tmp_path / "_이전" / "X_20261208_0905"
    assert "thesis.md" in moved and "body" in moved and "deep/analyst_primary.md" in moved
    for f in ["deep/cards_analyst.md", "deep/issue_map.md", "body/01_요약.md", "draft/02.md", "chief_review.md", "model.json", "panel_irc.md"]:
        assert (dst / f).exists() and not (b / f).exists(), f
    for f in ["source_ids.json", "quarterly.csv", "reading_tasks.md", "pages/R01-p1.png", "tables/a.csv", "biz/2026Q3.md"]:
        assert (b / f).exists(), f
    (b / "thesis.md").write_text("새 논지", encoding="utf-8")   # 같은 분에 다시 — 덮어쓰지 않고 남긴다
    assert research.archive_run("X", now) == []
    assert (b / "thesis.md").read_text(encoding="utf-8") == "새 논지" and (dst / "thesis.md").read_text(encoding="utf-8") == "x"


# S2. 최신 회사 IR 1건과 '④ 2편 미만 보충' 편은 코드가 애널리스트 직접 정독으로 표시 → RA 묶음·빠진 쪽 검사에서 빠진다
def test_latest_ir_marked_for_analyst():
    ir = [{"date": "2026-11-10", "title": "3Q26 실적", "file": "C:/x/IR/q3.pdf"},
          {"date": "2026-08-10", "title": "2Q26 실적", "file": "C:/x/IR/q2.pdf"}]
    ids = {"I01": {"file": "C:/x/IR/q3.pdf"}, "I02": {"file": "C:/x/IR/q2.pdf"}}
    assert research.latest_ir(ir, {}) == "C:/x/IR/q3.pdf"
    assert research.latest_ir(ir, {"C:/x/IR/q3.pdf": "home.pdf"}) == "C:/x/IR/q2.pdf"   # IRGO판(목록만)은 건너뛴다
    rt = "### A. 핵심\n" + research.ir_line(ir[0], ids, MARK_AN) + "\n" + research.ir_line(ir[1], ids) + "\n### B.\n"
    assert direct_ids(rt) == {"I01": MARK_AN}


def test_fill_pick_when_deep_under_two(tmp_path, monkeypatch):
    root, rows = setup(tmp_path, monkeypatch)
    add(root, rows, "company", "2026-11-10", "KB증권", "3Q Review", 6)
    add(root, rows, "company", "2026-11-09", "NH투자증권", "3Q 리뷰", 9)
    add(root, rows, "company", "2026-11-08", "메리츠증권", "3Q 실적 코멘트", 7)
    save(root, rows)
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    assert s["deep"] == []
    assert [r["broker"] for r in s["latest"] if r.get("fill")] == ["NH투자증권", "메리츠증권"]   # 합쳐 2편이 되게 긴 편부터


# S3. 원고 리뷰 뒤 투자포인트를 바꾸면 — 옛 검수는 factcheck_rp(2차 감사: r2와 이름을 나눔) + 센터장 '## 재리뷰'가 thesis보다 나중이면 산다
def test_review_survives_thesis_change_with_rp_and_rereview(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    b = tmp_path / "111111"
    b.mkdir()
    (b / "pitch.md").write_text("피치", encoding="utf-8")
    (b / "factcheck_r1a.md").write_text("## 심각\n\n1. a\n", encoding="utf-8")
    (b / "chief_review.md").write_text("## 심각\n\n1. b\n", encoding="utf-8")
    (b / "fixes.md").write_text("- factcheck_r1a#1: 고침 — 됨\n- chief_review#1: 고침 — 포인트 교체\n", encoding="utf-8")
    for f in ("factcheck_r1a.md", "chief_review.md", "fixes.md"):
        _old(b / f)
    (b / "thesis.md").write_text("## 투자포인트\n### 새 포인트\n", encoding="utf-8")   # 리뷰 뒤 포인트를 바꿨다
    _old(b / "thesis.md", 50)   # 리뷰(100초 전)보다 뒤, 아래 새 파일보다 앞 — 파일 시각 해상도에 기대지 않게
    miss = tc.review_missing("111111")
    assert miss and "factcheck_rp" in miss[0] and "재리뷰" in miss[0]
    (b / "factcheck_r2.md").write_text("## 심각\n\n1. c\n", encoding="utf-8")       # 2라운드 이름으로는 풀리지 않는다
    assert any("검수 무효" in m for m in tc.review_missing("111111"))
    (b / "factcheck_r2.md").unlink()
    (b / "factcheck_rp.md").write_text("## 심각\n\n1. c\n", encoding="utf-8")
    assert any("재리뷰" in m for m in tc.review_missing("111111"))                      # 재리뷰가 없으면 아직
    with open(b / "chief_review.md", "a", encoding="utf-8") as f:
        f.write("\n## 재리뷰\n\n## 중간\n\n2. d\n")
    assert sorted(tc.review_missing("111111")) == ["chief_review#2", "factcheck_rp#1"]  # 옛 처리 줄은 살고 새 지적만 남는다


def test_body_point_titles_must_match_thesis_words(tmp_path):
    (tmp_path / "thesis.md").write_text("## 투자포인트\n### Black PDL 적용 모델 확대\n- 유형: x\n### PSPI 반도체 신규 소재\n- 유형: x\n",
                                        encoding="utf-8")
    ok = "# 가 : 나\n\n## 투자포인트\n\n### Black PDL 채택 모델 확대\n\n글.\n\n### 반도체 PSPI 첫 매출\n\n글.\n"
    assert sl.thesis_points(ok, tmp_path) == []
    bad = ok.replace("### 반도체 PSPI 첫 매출", "### 터보기계 수주잔고 증가")
    out = sl.thesis_points(bad, tmp_path)
    assert len(out) == 1 and "터보기계" in out[0] and "PSPI" in out[0]


# S6. issue_map.md가 issue_map_raw.md보다 오래되면 --final이 다시 만들고 '## 보충'·'## 확정한 숫자'는 옮긴다
def test_final_rebuilds_stale_map_and_keeps_sections(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {"R01": {"label": "KB증권 2026-11-01 「a」"}})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "issue_map.md").write_text("# 옛\n\n## K1\n- 옛 카드\n\n## 보충\n### [K1] 보충 카드\n- 사실 [W01]\n\n## 확정한 숫자\n- 매출 100억 [R01-p1]\n",
                                    encoding="utf-8")
    _old(d / "issue_map.md")
    (d / "cards_analyst.md").write_text("## K1 a\n### [K1] 신규\n- [핵심] 사실: 매출 1,234억원 [R01-p2]\n\n## 회사 뼈대\n- 메모\n",
                                        encoding="utf-8")
    ic.merge("X")
    t = ic.final("X").read_text(encoding="utf-8")
    assert "1,234억원" in t and "옛 카드" not in t
    assert "## 보충" in t and "보충 카드" in t and "## 확정한 숫자" in t and "매출 100억" in t
    assert t.index("[K1] 신규") < t.index("## 보충")
    assert ic.final("X").read_text(encoding="utf-8").count("## 보충") == 1              # 다시 돌려도 한 벌
    assert any("1,234" in w for w in sl.core_notes(tmp_path / "X", "본문에 그 숫자가 없다"))


# M1. 피치 판정 줄은 굵게·목록·꼬리 설명·조건부도 읽는다(조건부 = 통과), 빈 양식은 여전히 막는다
def test_pitch_gate_verdict_forms(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    b = tmp_path / "111111"
    b.mkdir()
    (b / "pitch.md").write_text("피치", encoding="utf-8")
    for line, ok in [("**판정: 통과**", True), ("- 판정: 통과", True), ("판정: 통과(조건부)", True),
                     ("판정: 반려 — 포인트 1 교체", False), ("**판정**: 반려", False), ("판정: 통과 | 반려", False)]:
        (b / "chief_pitch.md").write_text(f"## 1차\n{line}\n", encoding="utf-8")
        assert tc.pitch_gate("111111")[0] is ok, line


# M3. 본문 투자포인트 소제목이 하락·제약형이면 실패(thesis는 이미 실패)
def test_negative_point_heading_fails_lint():
    md = "# 가 : 나\n\n## 투자포인트\n\n### 단가 인하가 가를 본체 이익률\n\n글.\n"
    assert sl.point_headings(md)
    assert "point_headings" in sl.lint.__code__.co_names
    assert "point_headings" not in sl.warnings.__code__.co_names


# M4. 산업 자료 담당 직접 정독 ID도 --plan에서 본다
def test_plan_checks_industry_direct_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(tc, "DATA", tmp_path)
    (tmp_path / "X" / "deep").mkdir(parents=True)
    (tmp_path / "X" / "reading_tasks.md").write_text(f"### A. 핵심\n- [R01] a · {MARK_AN}\n- [R03] 산업 · {MARK_IND}\n### B.\n",
                                                    encoding="utf-8")
    (tmp_path / "X" / "deep" / "cards_analyst.md").write_text("- 사실 [R01-p1]\n", encoding="utf-8")
    assert any("R03(cards_industry_R03.md)" in p for p in tc._direct("X", plan=True))


# M5. 매출 20% 넘는 부문마다 그 부문 키워드의 최신 산업 리포트 1편을 언급 수와 상관없이 ⑤에(산업 자료 담당 직접 정독)
def test_segment_industry_report_added(tmp_path, monkeypatch):
    root, rows = setup(tmp_path, monkeypatch)
    add(root, rows, "industry", "2026-11-01", "신한투자증권", "[디스플레이] OLED 2027 전망", 40, pages=(3, 4, 5))
    add(root, rows, "industry", "2026-10-01", "KB증권", "[디스플레이] 패널 수급", 30, pages=(2, 7))
    add(root, rows, "industry", "2026-05-01", "하나증권", "[기계] 2026 하반기 전망", 35, pages=())     # 3개월 넘음
    add(root, rows, "industry", "2026-11-20", "대신증권", "[기계] 2027년 전망", 28, pages=())         # 이 종목 언급 없음 — 그래도 최신
    save(root, rows)
    (tmp_path / "X" / "deep").mkdir()
    (tmp_path / "X" / "deep" / "analyst_primary.md").write_text(
        "섹터: OLED 소재\n## 사업 구성\n- 부문: 화학소재 | 매출 비중 61.7% | 키워드: OLED 디스플레이\n"
        "- 부문: 터보기계 | 매출 비중 38.3% | 키워드: 기계 플랜트\n- 부문: 밸브 | 매출 비중 5% | 키워드: 밸브\n", encoding="utf-8")
    assert sources.segments("X") == [("화학소재", 61.7, ["OLED", "디스플레이"]), ("터보기계", 38.3, ["기계", "플랜트"]),
                                     ("밸브", 5.0, ["밸브"])]
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    seg = [r for r in s["industry"] if r.get("segment")]
    assert [(r["broker"], r["segment"]) for r in seg] == [("대신증권", "터보기계")]


# M2. 피치 반려 뒤 재반박 — challenge.md 끝 '## 재반박'의 반론은 3~5개 상한에 세지 않는다(반영 줄은 새 번호도 받는다)
def test_rebuttal_round_two_not_counted_in_limit(tmp_path):
    body = "".join(f"### 반론 {i}\n매출 {i}0억\n\n" for i in range(1, 6))
    (tmp_path / "challenge.md").write_text(body + "## IR 질문\n1. a\n2. b\n3. c\n\n## 재반박\n\n### 반론 6\n이익 7억\n", encoding="utf-8")
    assert not [m for m in tc._challenge(tmp_path) if "절이" in m]

"""2차 실행 전 감사(2026-12-08) — 재실행 보관·산업 자료 담당 나누기·검수 무효 조건·제목 대응·표지 파일 등(종목 공통)."""
import json
import os
import time
from datetime import datetime
from pathlib import Path

import fitz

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


def _pdf(path, n, words=None):
    """n쪽 PDF, words = {쪽: 글}."""
    d = fitz.open()
    for i in range(1, n + 1):
        pg = d.new_page()
        if words and i in words:
            pg.insert_text((72, 72), words[i])
    d.save(path)
    d.close()
    return str(path)


# 심각 1. 재실행 보관 — 숫자·추정·밸류·리포트·조사·패널까지, 위치는 D 밖 data/_이전/{코드}_{시각}/
def test_archive_run_wider_and_outside_stock_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(research, "DATA", tmp_path)
    b = tmp_path / "X"
    judged = ["numbers.json", "estimates.json", "estimate_tables.md", "valuation.json", "model.xlsx", "broker_views.json",
              "broker_views.md", "issues.md", "report.md", "cite_check.md", "run_log.md", "research/W01.md",
              "research/sources_check.md", "panel/가.md", "panel/key.json", "thesis.md", "deep/cards_industry.md"]
    kept = ["source_ids.json", "quarterly.csv", "reading_tasks.md", "pages/R01-p1.png", "tables/a.csv", "biz/2026Q3.md",
            "recipe.json", "meta.json", "notes_digest.md", "consensus.json"]
    for f in judged + kept:
        (b / f).parent.mkdir(parents=True, exist_ok=True)
        (b / f).write_text("x", encoding="utf-8")
    moved = research.archive_run("X", datetime(2026, 12, 8, 9, 5))
    dst = tmp_path / "_이전" / "X_20261208_0905"
    assert "research" in moved and "panel" in moved
    for f in judged:
        assert (dst / f).exists() and not (b / f).exists(), f
    for f in kept:
        assert (b / f).exists(), f
    assert not list(b.glob("_이전*"))


# 심각 2. 직접 정독 — 글은 txt 전 쪽, 이미지는 읽은 사람이 고른 쪽만(산업 자료 담당 한 명, 코드가 쪽을 자르지 않는다)
def _txt(pdf, n, per=150):
    t = Path(pdf).with_suffix(".txt")
    t.write_text("\f".join("가" * per for _ in range(n)), encoding="utf-8")
    return t


def test_direct_line_txt_full_images_picked(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "read_plan", lambda f, name, code, pat=None: {"read": list(range(1, 31)), "skip": list(range(31, 41))})
    f = str(tmp_path / "a.pdf")
    t = _txt(f, 40)
    line = "- [R05] 산업" + research.full_read({"id": "R05", "file": f, "n_pages": 40, "pages": [3]}, "회사", "X", None) + f" · {MARK_IND}"
    assert research.TXT_MARK in line and str(t) in line and "(40쪽)" in line and "31-40" in line
    assert "쪽 이미지 R05" not in line
    g = str(tmp_path / "b.pdf")   # txt 없음 → 예전처럼 쪽 이미지(다른 회사 장 빼고)
    old = "- [R06] 산업" + research.full_read({"id": "R06", "file": g, "n_pages": 40, "pages": []}, "회사", "X", None) + f" · {MARK_IND}"
    assert research.TXT_MARK not in old and "쪽 이미지 R06:1-30" in old
    specs = research.image_specs(f"### A. 핵심\n{line}\n{old}\n### B.\n")
    assert specs == ["R06:1-30"]   # txt 편은 미리 이미지를 만들지 않는다


def test_txt_pages_detects_scan(tmp_path):
    f = str(tmp_path / "s.pdf")
    assert research.txt_pages(f) is None              # txt 없음
    _txt(f, 5, per=3)
    assert research.txt_pages(f) is None              # 쪽당 글자가 적다 = 스캔
    Path(f).with_suffix(".txt").write_text("가" * 5000, encoding="utf-8")
    assert research.txt_pages(f) is None              # 쪽 구분 없음
    _txt(f, 5)
    assert research.txt_pages(f)[1] == 5
    assert research.TXT_MARK in research.direct_tail(f)


def test_plan_defers_segment_report_to_finish(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(tc, "DATA", tmp_path)
    (tmp_path / "X" / "deep").mkdir(parents=True)
    (tmp_path / "X" / "reading_tasks.md").write_text(
        f"### A. 핵심\n- [R03] 산업 · {MARK_IND}\n- [R08] 기계 · [부문 '터빈' 산업 — x] · {MARK_IND}\n### B.\n", encoding="utf-8")
    (tmp_path / "X" / "deep" / "cards_industry.md").write_text("- 사실 [R03-p1]\n", encoding="utf-8")
    assert not [p for p in tc._direct("X", plan=True) if "R08" in p]
    assert any("R08" in p for p in tc._direct("X", plan=False))


# 경미 3. 표시 이름 — 새 이름, 옛 표시도 읽힌다
def test_industry_mark_renamed_old_still_read():
    assert MARK_IND == "[산업 자료 담당 직접 정독]"
    rt = "### A. 핵심\n- [R03] 산업 · [산업현황 담당 직접 정독]\n- [R04] 산업 · [산업 자료 담당 직접 정독]\n### B.\n"
    assert set(direct_ids(rt)) == {"R03", "R04"}
    assert {research.DIRECT_CARDS[m] for m in direct_ids(rt).values()} == {"cards_industry*.md"}   # 3차 감사: 편마다 cards_industry_{ID}.md


# 중간 1. 부문 편 후보 — 쪽수 상한 이하, 키워드가 제목·앞쪽에 많은 편 우선
def test_segment_candidate_capped_and_keyword_heavy(tmp_path, monkeypatch):
    root, rows = setup(tmp_path, monkeypatch)
    add(root, rows, "industry", "2026-11-01", "신한투자증권", "[디스플레이] OLED 2027 전망", 40, pages=(3, 4, 5))
    add(root, rows, "industry", "2026-10-01", "KB증권", "[디스플레이] 패널 수급", 30, pages=(2, 7))
    add(root, rows, "industry", "2026-11-25", "대신증권", "[기계] 2027년 산업 전망", 200, pages=())      # 쪽수 상한 넘음
    add(root, rows, "industry", "2026-11-20", "하나증권", "[기계] 하반기 점검", 28, pages=())
    add(root, rows, "industry", "2026-11-10", "유진투자증권", "[기계] 플랜트 기계 수주", 30, pages=())
    for r, txt in ((rows[3], "자동차 \f 반도체"), (rows[4], "플랜트 기계 \f 기계 발주 \f 기계")):
        sources.Path(r["file"]).with_suffix(".txt").write_text(txt, encoding="utf-8")
    save(root, rows)
    (tmp_path / "X" / "deep").mkdir()
    (tmp_path / "X" / "deep" / "analyst_primary.md").write_text(
        "## 사업 구성\n- 부문: 소재 | 매출 비중 61.7% | 키워드: OLED 디스플레이\n- 부문: 기계 | 매출 비중 38.3% | 키워드: 기계 플랜트\n",
        encoding="utf-8")
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    seg = [r for r in s["industry"] if r.get("segment")]
    assert [r["broker"] for r in seg] == ["유진투자증권"]


def test_segment_lines_zero_warns(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "DATA", tmp_path)
    (tmp_path / "X" / "deep").mkdir(parents=True)
    assert "사업 구성" in research.segment_warning("X")[0]
    (tmp_path / "X" / "deep" / "analyst_primary.md").write_text("## 사업 구성\n- 부문: 가 | 매출 비중 70% | 키워드: 로봇\n", encoding="utf-8")
    assert research.segment_warning("X") == []


# 중간 2·3. 투자포인트 변경용 재검수는 factcheck_rp.md, 검수·리뷰는 투자포인트 해시로 산다(제목 다듬기는 무효 아님)
def _review_setup(tmp_path, monkeypatch, thesis):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    b = tmp_path / "111111"
    b.mkdir()
    (b / "pitch.md").write_text("피치", encoding="utf-8")
    (b / "thesis.md").write_text(thesis, encoding="utf-8")
    h = tc.point_hash(thesis)
    (b / "factcheck_r1a.md").write_text(f"투자포인트 해시: {h}\n\n## 심각\n\n1. a\n", encoding="utf-8")
    (b / "chief_review.md").write_text(f"투자포인트 해시: {h}\n\n## 심각\n\n2. b\n", encoding="utf-8")
    (b / "fixes.md").write_text("- factcheck_r1a#1: 고침 — 됨\n- chief_review#2: 고침 — 됨\n", encoding="utf-8")
    for f in ("factcheck_r1a.md", "chief_review.md", "fixes.md"):
        _old(b / f)
    return b


TH = "## 투자포인트\n### 신규 고객 채택 확대\n- 유형: 기술 채택형\n- 동력: 고객 2곳 채택 [R01-p2]\n### 증설 효과\n- 유형: 고객 투자형\n- 동력: 2공장 [I01-p3]\n"


def test_title_polish_keeps_review_valid(tmp_path, monkeypatch):
    b = _review_setup(tmp_path, monkeypatch, TH)
    (b / "thesis.md").write_text(TH.replace("### 신규 고객 채택 확대", "### 고객 두 곳이 쓰기 시작한 신소재"), encoding="utf-8")
    assert tc.point_hash(TH) == tc.point_hash((b / "thesis.md").read_text(encoding="utf-8"))
    assert tc.review_missing("111111") == []


def test_point_change_needs_rp_and_rereview(tmp_path, monkeypatch):
    b = _review_setup(tmp_path, monkeypatch, TH)
    new = TH.replace("- 동력: 2공장 [I01-p3]", "- 동력: 해외 고객 [R02-p4]")
    (b / "thesis.md").write_text(new, encoding="utf-8")
    _old(b / "thesis.md", 50)
    miss = tc.review_missing("111111")
    assert miss and "factcheck_rp" in miss[0] and "재리뷰" in miss[0]
    h = tc.point_hash(new)
    (b / "factcheck_rp.md").write_text(f"투자포인트 해시: {h}\n\n## 심각\n\n3. c\n", encoding="utf-8")
    with open(b / "chief_review.md", "a", encoding="utf-8") as f:
        f.write(f"\n## 재리뷰\n투자포인트 해시: {h}\n\n## 중간\n\n4. d\n")
    assert sorted(tc.review_missing("111111")) == ["chief_review#4", "factcheck_rp#3"]


def test_hash_cli_line():
    assert tc.point_hash("") == tc.point_hash("## 투자포인트\n")
    assert len(tc.point_hash(TH)) == 12


# 중간 6. 제목 대응 — outline.md '- 포인트 n: 본문 제목 ↔ thesis 제목'이 있으면 그 대응을 본다(쉬운 말 제목도 통과)
def test_outline_mapping_allows_plain_titles(tmp_path):
    (tmp_path / "thesis.md").write_text(TH, encoding="utf-8")
    md = "# 가 : 나\n\n## 투자포인트\n\n### 고객 두 곳이 쓰기 시작한 신소재\n\n글.\n\n### 새 공장이 늘리는 물량\n\n글.\n"
    assert sl.thesis_points(md, tmp_path)   # 대응 줄이 없으면 낱말 겹침 — '증설 효과' vs '새 공장이 늘리는 물량'은 안 겹친다
    (tmp_path / "outline.md").write_text("## 투자포인트\n- 포인트 1: 고객 두 곳이 쓰기 시작한 신소재 ↔ 신규 고객 채택 확대\n"
                                         "- 포인트 2: 새 공장이 늘리는 물량 ↔ 증설 효과\n", encoding="utf-8")
    assert sl.thesis_points(md, tmp_path) == []
    (tmp_path / "outline.md").write_text("- 포인트 1: 고객 두 곳이 쓰기 시작한 신소재 ↔ 신규 고객 채택 확대\n"
                                         "- 포인트 2: 새 공장이 늘리는 물량 ↔ 해외 고객\n", encoding="utf-8")
    out = sl.thesis_points(md, tmp_path)
    assert len(out) == 1 and "포인트 2" in out[0] and "증설 효과" in out[0]


# 중간 5. 제목 불일치 안내 — 검수 전이면 thesis·--plan·--numbers, 검수 뒤면 factcheck_rp·재리뷰
def test_point_mismatch_hint_before_and_after_review(tmp_path):
    (tmp_path / "thesis.md").write_text(TH, encoding="utf-8")
    md = "# 가 : 나\n\n## 투자포인트\n\n### 터보기계 수주\n\n글.\n\n### 증설 효과\n\n글.\n"
    before = sl.thesis_points(md, tmp_path)[0]
    assert "--plan" in before and "factcheck_rp" not in before
    (tmp_path / "factcheck_r1a.md").write_text("## 심각\n", encoding="utf-8")
    assert "factcheck_rp" in sl.thesis_points(md, tmp_path)[0]


# 중간 4. 표지는 body/00_표지.md — 합치면 맨 앞, 옛 01_요약.md 안 표지도 그대로, 두 곳이면 막는다
def test_cover_file_joined_first(tmp_path, monkeypatch):
    monkeypatch.setattr(sl, "DATA", tmp_path)
    b = tmp_path / "X" / "body"
    b.mkdir(parents=True)
    (b / "01_요약.md").write_text("## 요약\n\n글.\n", encoding="utf-8")
    (b / "00_표지.md").write_text("# 회사 : 제목\n\n■ 하나\n■ 둘\n■ 셋\n", encoding="utf-8")
    sl.join_body("X")
    assert (tmp_path / "X" / "report.md").read_text(encoding="utf-8").startswith("# 회사 : 제목\n\n■ 하나")
    assert not list((tmp_path / "X").glob("*.tmp"))
    (b / "01_요약.md").write_text("# 회사 : 옛 제목\n\n■ a\n\n## 요약\n\n글.\n", encoding="utf-8")
    try:
        sl.join_body("X")
        assert False, "표지 두 곳"
    except ValueError as e:
        assert "표지" in str(e)
    (b / "00_표지.md").unlink()
    sl.join_body("X")   # 옛 방식(01_요약.md 안 표지)은 그대로
    assert (tmp_path / "X" / "report.md").read_text(encoding="utf-8").startswith("# 회사 : 옛 제목")


# 경미 6. --plan: 지도가 카드보다 오래되면 막는다(3차 감사부터 모은 시각 issue_map_raw.md 기준 — test_audit3_fixes)
def test_plan_blocks_stale_issue_map(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "issue_map_raw.md").write_text("# 지도\n", encoding="utf-8")
    _old(d / "issue_map_raw.md")
    (d / "cards_industry.md").write_text("- a\n", encoding="utf-8")
    msg = tc._stale_map(tmp_path / "X")
    assert msg and "cards_industry.md" in msg[0] and "--final" in msg[0]
    (d / "issue_map_raw.md").write_text("# 새 지도\n", encoding="utf-8")
    assert tc._stale_map(tmp_path / "X") == []


# 경미 7. 재심 머리글 — '## 2차 재심'도 재심
def test_pitch_gate_any_rereview_heading(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    b = tmp_path / "111111"
    b.mkdir()
    (b / "pitch.md").write_text("피치", encoding="utf-8")
    (b / "chief_pitch.md").write_text("## 1차\n판정: 반려\n\n## 2차 재심\n판정: 반려\n", encoding="utf-8")
    assert tc.pitch_gate("111111")[0] is True


# 중간 9(조정자 지시로 바뀜). 직접 정독 덮음 — 인용 쪽 + '버린 쪽' 범위가 맡은 쪽을 다 덮는지 경고로
def test_direct_cover_warns_uncovered_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    f = str(tmp_path / "r01.pdf")
    _txt(f, 10)
    (tmp_path / "X" / "source_ids.json").write_text(json.dumps({"R01": {"file": f, "pages": 10}, "R03": {"file": "", "pages": 90}}), encoding="utf-8")
    (tmp_path / "X" / "reading_tasks.md").write_text(
        f"### A. 핵심\n- [R01] 심층 · {MARK_AN}\n- [R03] 산업 · 쪽 이미지 R03:1-5 · {MARK_IND}\n### B.\n", encoding="utf-8")
    (d / "cards_analyst.md").write_text("- a [R01-p2] [R01-p3-5]\n\n## 버린 쪽\n- 버린 쪽: R01-p6-8 — 조선 업황, 이 종목 무관\n", encoding="utf-8")
    (d / "cards_industry.md").write_text("- c [R03-p1] [R03-p2~5]\n", encoding="utf-8")
    ws = tc.direct_cover("X")
    assert len(ws) == 1 and ws[0].startswith(tc.WARN) and "R01" in ws[0] and "1,9-10" in ws[0]
    with open(d / "cards_analyst.md", "a", encoding="utf-8") as h:
        h.write("- 버린 쪽: R01-p1 — 표지\n- 버린 쪽: R01-p9-10 — 고지\n")
    assert tc.direct_cover("X") == []


# 되살리기 2. [핵심] 중 K8 회사 계획·20% 넘는 부문 매출 금액은 실패, 나머지는 경고; 요약 판정은 실패
def test_core_notes_hard_split(tmp_path):
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "analyst_primary.md").write_text(
        "## 사업 구성\n- 부문: 소재 | 매출 비중 70% | 키워드: 가\n- 부문: 기타 | 매출 비중 10% | 키워드: 나\n", encoding="utf-8")
    (tmp_path / "deep" / "issue_map.md").write_text(
        "## K8 회사가 밝힌 계획\n### [K8] 증설 : 2공장\n- [핵심] 사실: 2공장 투자 1,200억원 [I01-p3]\n"
        "## K1 제품\n### [K1] 소재 매출 : 증가\n- [핵심] 사실: 소재 매출 812억원 [D01]\n- [핵심] 사실: 기타 매출 55억원 [D01]\n"
        "- [핵심] 사실: 점유율 34% [R01-p2]\n", encoding="utf-8")
    hard = " ".join(sl.core_notes(tmp_path, "본문", hard=True))
    soft = " ".join(sl.core_notes(tmp_path, "본문", hard=False))
    assert "1,200억원" in hard and "812억원" in hard and "55억원" not in hard and "34%" not in hard
    assert "55억원" in soft and "34%" in soft and "1,200" not in soft
    assert len(sl.core_notes(tmp_path, "본문")) == 4


# 되살리기 3. 사라진 논리는 실패(WARN 접두 없음), skim 없으면 건너뜀
def test_lost_logic_fails_and_skips_without_skim(tmp_path):
    (tmp_path / "deep").mkdir()
    (tmp_path / "thesis.md").write_text("## 투자포인트\n", encoding="utf-8")
    assert tc._lost(tmp_path) == []
    (tmp_path / "deep" / "skim_1.md").write_text("## 사라진 논리\n- 배수 36배\n", encoding="utf-8")
    out = tc._lost(tmp_path)
    assert out and not out[0].startswith(tc.WARN)


# 되살리기 11. join_body는 BOM 붙은 절 파일도 읽는다
def test_join_body_reads_bom(tmp_path, monkeypatch):
    monkeypatch.setattr(sl, "DATA", tmp_path)
    b = tmp_path / "X" / "body"
    b.mkdir(parents=True)
    (b / "00_표지.md").write_bytes("﻿# 회사 : 제목\n\n■ 하나\n".encode("utf-8"))
    (b / "01_요약.md").write_text("## 요약\n\n글.\n", encoding="utf-8")
    sl.join_body("X")
    assert (tmp_path / "X" / "report.md").read_text(encoding="utf-8").startswith("# 회사 : 제목")

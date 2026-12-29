"""3차 실행 전 감사(2026-12-08) — 요약 절 판정, 산업 자료 담당 편마다 카드, RA 카드 지도, 표지 지적, core_notes 실패 몫,
issue_map_raw 기준 지도 신선도, 사라진 논리, 투자포인트 해시, IR txt, 부문 편 경고, 보관(종목 공통)."""
import json
import os
import time
from datetime import datetime
from pathlib import Path

import fitz

import issue_cards as ic
import research
import style_lint as sl
import thesis_check as tc
from research import MARK_AN, MARK_IND


def _old(p, sec=100):
    t = time.time() - sec
    os.utime(p, (t, t))


def _pdf(path, n, text=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    d = fitz.open()
    for _ in range(n):
        pg = d.new_page()
        if text:
            pg.insert_text((72, 72), "\n".join(["abcdefghij klmnopqrst " * 2] * 5))
    d.save(path)
    d.close()
    return path


# 심각 1. '## 요약' 소제목이 있어도 그 절을 요약으로 읽는다
GOOD = "현재가는 2027년 영업이익 300억원을 반영해 자체 추정보다 높다. 2027년 1분기 실적에서 신규 고객 매출이 확인되면 판단이 바뀐다."


def test_summary_verdict_reads_summary_heading():
    md = f"# 회사 : 제목\n\n■ 하나\n■ 둘\n■ 셋\n\n## 요약\n\n{GOOD}\n\n## 기업개요\n\n글.\n"
    assert sl.summary_verdict(md) == []
    assert len(sl.summary_verdict(md.replace(GOOD, "회사는 소재를 만든다."))) == 2
    assert sl.summary_verdict(f"# 회사 : 제목\n\n■ 하나\n\n{GOOD}\n\n## 기업개요\n\n글.\n") == []   # 소제목 없는 요약(기본)


# 중간 2. 산업 자료 담당은 편마다 한 실행 → deep/cards_industry_{ID}.md, 코드는 cards_industry*.md를 모두 읽는다
def _industry(tmp_path, monkeypatch):
    for m in (ic, tc, sl, research):
        monkeypatch.setattr(m, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (tmp_path / "X" / "reading_tasks.md").write_text(
        f"### A. 핵심\n- [R03] 산업 · {MARK_IND}\n- [R08] 기계 · [부문 '터빈' 산업 — x] · {MARK_IND}\n### B.\n", encoding="utf-8")
    return d


def test_industry_cards_per_report_read_everywhere(tmp_path, monkeypatch):
    d = _industry(tmp_path, monkeypatch)
    assert ic.direct_unread("X") == ["R03(cards_industry_R03.md)", "R08(cards_industry_R08.md)"]
    (d / "cards_industry_R03.md").write_text("## 산업 재료\n### [산업] 시장\n- 시장 숫자: 4,321억원 [R03-p1] [R03-p2~3]\n"
                                             "\n## 깔때기 재료\n- [핵심] 사실: 점유 41% [R03-p2]\n", encoding="utf-8")
    assert ic.direct_unread("X") == ["R08(cards_industry_R08.md)"] and tc._direct("X", plan=True) == []
    f = _pdf(tmp_path / "r03.pdf", 3)
    Path(f).with_suffix(".txt").write_text("\f".join("가" * 150 for _ in range(3)), encoding="utf-8")
    (tmp_path / "X" / "source_ids.json").write_text(json.dumps({"R03": {"file": str(f), "pages": 3}}), encoding="utf-8")
    assert not [w for w in tc.direct_cover("X") if "R03" in w]
    (d / "issue_map.md").write_text("# 지도\n", encoding="utf-8")
    assert any("41%" in w for w in sl.core_notes(tmp_path / "X", "본문"))   # 직접 정독 카드 밖 절의 [핵심]도 읽는다


# 중간 3. RA 카드만 담은 deep/issue_map_ra.md(애널리스트는 자기 카드·cards_industry를 원본 파일로 본다)
def test_issue_map_ra_has_only_ra_cards(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "cards_analyst.md").write_text("## K1 a\n### [K1] 애널 카드\n- 사실 [R01-p1]\n\n## 산업 재료\n### [산업] 애널 산업\n- 시장 [R01-p2]\n",
                                        encoding="utf-8")
    (d / "cards_dart.md").write_text("## K0 a\n### [K0] 공시 카드\n- 사실 [D01]\n", encoding="utf-8")
    (d / "cards_industry_R03.md").write_text("## 산업 재료\n### [산업] 담당 산업\n- 시장 [R03-p1]\n", encoding="utf-8")
    (d / "cards_r1.md").write_text("## K1 a\n### [K1] RA 카드\n- 사실 [R05-p1]\n\n## 산업 재료\n### [산업] RA 산업\n- 시장 [R05-p2]\n",
                                   encoding="utf-8")
    ic.merge("X")
    ic.final("X")
    ra = (d / "issue_map_ra.md").read_text(encoding="utf-8")
    assert "RA 카드" in ra and "RA 산업" in ra
    assert not any(w in ra for w in ("애널", "공시 카드", "담당 산업"))
    assert "애널 카드" in (d / "issue_map.md").read_text(encoding="utf-8")


# 중간 4. 검수 파일 '## 표지' 절의 번호 항목도 fixes.md 관문에 센다
def test_cover_section_items_counted(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    b = tmp_path / "111111"
    b.mkdir()
    (b / "thesis.md").write_text("## 투자포인트\n", encoding="utf-8")
    _old(b / "thesis.md")
    (b / "factcheck_r1a.md").write_text("## 심각\n\n1. a\n\n## 경미\n\n2. b\n\n## 표지\n\n3. ■ 2 숫자가 본문과 다름\n", encoding="utf-8")
    (b / "fixes.md").write_text("- factcheck_r1a#1: 고침 — 됨\n", encoding="utf-8")
    assert tc.review_missing("111111") == ["factcheck_r1a#3"]
    (b / "factcheck_r1a.md").write_text("## 심각\n\n1. a\n\n## 표지\n\n1. ■ 2\n", encoding="utf-8")
    assert any("중복" in m for m in tc.review_missing("111111"))


# 중간 5. core_notes 실패 몫 = 공시·회사 발표 출처 줄만(증권사 추정·K6 제외), 부문은 이름 첫 낱말·키워드도
def test_core_notes_hard_official_only(tmp_path):
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "analyst_primary.md").write_text(
        "## 사업 구성\n- 부문: 화학소재 사업 | 매출 비중 60% | 키워드: OLED 디스플레이\n- 부문: 터보기계 | 매출 비중 35% | 키워드: 압축기\n",
        encoding="utf-8")
    (tmp_path / "deep" / "issue_map.md").write_text(
        "## K6 증권사\n### [K6] KB : 추정\n- [핵심] 사실: 화학소재 매출 2027F 1,500억원 [D02]\n"
        "## K1 제품\n### [K1] 소재 : 증가\n- [핵심] 사실: 화학소재 매출 812억원 [D01]\n"
        "- [핵심] 사실(회사 발표, 매체 2026-11-01): OLED 매출 700억원 [news x 2026-11-01]\n"
        "- [핵심] 사실: 압축기 매출 300억원 [R02-p3]\n"
        "## K8 계획\n### [K8] 증설\n- [핵심] 사실: 2공장 투자 1,200억원 [R03-p1]\n- [핵심] 사실: 3공장 투자 900억원 [I01-p3]\n",
        encoding="utf-8")
    hard = " ".join(sl.core_notes(tmp_path, "본문", hard=True))
    soft = " ".join(sl.core_notes(tmp_path, "본문", hard=False))
    assert "812억원" in hard and "700억원" in hard and "900억원" in hard
    assert not any(n in hard for n in ("1,500억원", "300억원", "1,200억원"))
    assert all(n in soft for n in ("1,500억원", "300억원", "1,200억원"))


# 중간 6. --plan 지도 신선도는 issue_map_raw.md 기준(--final만 다시 돌려 시각을 올려도 풀리지 않는다), --final은 같은 내용이면 다시 쓰지 않는다
def test_stale_map_uses_raw(tmp_path, monkeypatch):
    for m in (ic, tc):
        monkeypatch.setattr(m, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "cards_analyst.md").write_text("### [K1] a\n- 사실 [R01-p1]\n", encoding="utf-8")
    _old(d / "cards_analyst.md", 300)
    ic.merge("X")
    ic.final("X")
    assert tc._stale_map(tmp_path / "X") == []
    _old(d / "issue_map_raw.md", 200)
    _old(d / "issue_map.md", 200)
    (d / "cards_industry_R03.md").write_text("### [산업] b\n- 시장 [R03-p1]\n", encoding="utf-8")
    ic.final("X")
    msg = tc._stale_map(tmp_path / "X")
    assert msg and "cards_industry_R03.md" in msg[0] and "issue_cards.py X" in msg[0] and "--final" in msg[0]
    ic.merge("X")
    ic.final("X")
    assert tc._stale_map(tmp_path / "X") == []


def test_final_keeps_file_when_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "cards_r1.md").write_text("### [K1] a\n- 사실 [R01-p1]\n", encoding="utf-8")
    ic.merge("X")
    ic.final("X")
    _old(d / "issue_map_raw.md", 200)
    _old(d / "issue_map.md", 100)
    t0 = (d / "issue_map.md").stat().st_mtime
    ic.final("X")
    assert (d / "issue_map.md").stat().st_mtime == t0


# 중간 7. 사라진 논리 — '없음' 줄은 세지 않고, 제목이 '사라진 논리'인 절만
def test_lost_logic_none_lines_and_exact_heading(tmp_path):
    (tmp_path / "deep").mkdir()
    sk, th = tmp_path / "deep" / "skim_1.md", tmp_path / "thesis.md"
    th.write_text("## 투자포인트\n", encoding="utf-8")
    sk.write_text("## 사라진 논리\n- 없음\n- 해당 없음\n", encoding="utf-8")
    assert tc._lost(tmp_path) == []
    sk.write_text("## 사라진 논리 후보\n- 배수 36배\n\n## 논리의 흐름과 사라진 논리\n- x\n", encoding="utf-8")
    assert tc._lost(tmp_path) == []
    sk.write_text("## 사라진 논리\n- 배수 36배\n", encoding="utf-8")
    th.write_text("## 사라진 논리 메모\n- 배수: 깨짐 — 이유\n", encoding="utf-8")
    assert tc._lost(tmp_path)
    th.write_text("## 사라진 논리\n- 없음\n", encoding="utf-8")
    assert tc._lost(tmp_path)
    th.write_text("## 사라진 논리\n- 배수: 깨짐 — 이유\n", encoding="utf-8")
    assert tc._lost(tmp_path) == []


# 중간 8. 투자포인트 해시는 동력 줄의 [출처]·숫자를 빼고, 무효면 '검수 무효(이유)'
TH = "## 투자포인트\n### 신규 고객 채택 확대\n- 유형: 기술 채택형\n- 동력: 고객 2곳 채택 [R01-p2]\n"


def test_point_hash_ignores_sources_and_numbers():
    assert tc.point_hash(TH) == tc.point_hash(TH.replace("고객 2곳 채택 [R01-p2]", "고객  3곳 채택 [R01-p2] [R05-p4]"))
    assert tc.point_hash(TH) != tc.point_hash(TH.replace("고객 2곳 채택", "해외 고객 채택"))
    assert tc.point_hash(TH) != tc.point_hash(TH.replace("기술 채택형", "수주형"))


def test_invalid_review_says_invalid_with_reason(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    b = tmp_path / "111111"
    b.mkdir()
    (b / "factcheck_r1a.md").write_text("투자포인트 해시: 000000000000\n\n## 심각\n\n1. a\n", encoding="utf-8")
    _old(b / "factcheck_r1a.md")
    (b / "thesis.md").write_text(TH, encoding="utf-8")
    miss = tc.review_missing("111111")
    assert miss[0].startswith("검수 무효(") and "factcheck_r1a.md" in miss[0] and "000000000000" in miss[0]


# 경미. IR 폴더 PDF도 txt를 만들어 같은 방식, 못 만들면 원인대로 표시


# 경미. direct_cover 안내 — 쓸 게 없던 쪽만 버린 쪽, 예시는 실제 빠진 쪽 범위
def test_direct_cover_hint_uses_real_range(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    f = tmp_path / "r01.pdf"
    f.with_suffix(".txt").write_text("\f".join("가" * 150 for _ in range(10)), encoding="utf-8")
    (tmp_path / "X" / "source_ids.json").write_text(json.dumps({"R01": {"file": str(f), "pages": 10}}), encoding="utf-8")
    (tmp_path / "X" / "reading_tasks.md").write_text(f"### A. 핵심\n- [R01] 심층 · {MARK_AN}\n### B.\n", encoding="utf-8")
    (d / "cards_analyst.md").write_text("- a [R01-p2-8]\n", encoding="utf-8")
    w = tc.direct_cover("X")[0]
    assert "- 버린 쪽: R01-p1 — " in w and "쓸 게 없던 쪽" in w and "p12-20" not in w


# 경미. 실행 B 전 관문 — 부문 편 카드가 아직 없으면 --numbers가 경고
def test_numbers_warns_pending_segment_cards(tmp_path, monkeypatch, capsys):
    d = _industry(tmp_path, monkeypatch)
    (d / "cards_industry_R03.md").write_text("- 시장 [R03-p1]\n", encoding="utf-8")
    assert "R08" in research.segment_pending("X")
    research.numbers("X")   # 계획 파일이 없어 멈추지만 경고는 먼저 낸다
    assert "R08" in capsys.readouterr().out
    (d / "cards_industry_R08.md").write_text("- 시장 [R08-p1]\n", encoding="utf-8")
    assert research.segment_pending("X") == ""


# 경미. 보관에 그림 노트·캡처(plan_charts가 만든 판단 산출물)
def test_archive_figures_and_captures(tmp_path, monkeypatch):
    monkeypatch.setattr(research, "DATA", tmp_path)
    b = tmp_path / "X"
    for f in ("deep/figures_a.md", "captures/c1.png"):
        (b / f).parent.mkdir(parents=True, exist_ok=True)
        (b / f).write_text("x", encoding="utf-8")
    research.archive_run("X", datetime(2026, 12, 8, 10, 0))
    dst = tmp_path / "_이전" / "X_20261208_1000"
    assert (dst / "deep/figures_a.md").exists() and (dst / "captures/c1.png").exists() and not (b / "captures").exists()

"""덕산네오룩스(213420) 실행 메모에서 나온 수집·정독 목록 고침."""
import json
import os
import time

import issue_cards as ic
import page_images as pi
import research
import sources
from test_citations import add, setup


# 1) IR 찾기 결과(ir_found.json)를 --tasks가 IR/ 로 복사하고 ir_index.json에 md5 중복 없이 합친다
def test_merge_ir_found(tmp_path, monkeypatch):
    monkeypatch.setattr(research, "H", tmp_path)
    monkeypatch.setattr(research, "DATA", tmp_path / "data")
    rep = tmp_path / "data" / "reports" / "회사"
    (rep / "IR").mkdir(parents=True)
    (rep / "IR_found").mkdir()
    (tmp_path / "data" / "X").mkdir(parents=True)
    old = rep / "IR" / "2026-11-12_IRGO.pdf"
    old.write_bytes(b"same")
    import hashlib
    (tmp_path / "data" / "X" / "ir_index.json").write_text(json.dumps(
        [{"date": "2026-11-12", "title": "IRGO", "file": str(old), "src": "https://m.irgo.co.kr/x",
          "md5": hashlib.md5(b"same").hexdigest()}], ensure_ascii=False), encoding="utf-8")
    (rep / "IR_found" / "2026-11-23_3분기 IR Book.pdf").write_bytes(b"new")
    (rep / "IR_found" / "2026-05-15_dup.pdf").write_bytes(b"same")
    (tmp_path / "data" / "X" / "ir_found.json").write_text(json.dumps([
        {"date": "2026-11-23", "title": "2026년 3분기 IR Book", "file": "data/reports/회사/IR_found/2026-11-23_3분기 IR Book.pdf", "src": "https://co.kr/a.pdf"},
        {"date": "2026-05-15", "title": "dup", "file": "data/reports/회사/IR_found/2026-05-15_dup.pdf", "src": "https://co.kr/b.pdf"}],
        ensure_ascii=False), encoding="utf-8")
    assert research.merge_ir_found("X", "회사") == 1
    assert research.merge_ir_found("X", "회사") == 0   # 다시 돌려도 늘지 않는다
    idx = json.loads((tmp_path / "data" / "X" / "ir_index.json").read_text(encoding="utf-8"))
    assert [x["date"] for x in idx] == ["2026-11-23", "2026-11-12"]
    assert idx[0]["file"] == str(rep / "IR" / "2026-11-23_3분기 IR Book.pdf") and os.path.isabs(idx[0]["file"])
    assert (rep / "IR" / "2026-11-23_3분기 IR Book.pdf").read_bytes() == b"new" and idx[0]["md5"]


# 2) 같은 분기 IR이 IRGO와 회사 홈페이지 두 곳에서 오면 홈페이지판만 정독
def test_quarter_and_irgo_superseded():
    q = research.ir_quarter
    assert q("2026년 3분기 IR Book") == q("덕산네오룩스, 2026년 3분기 경영실적") == "2026Q3"
    assert q("23년 3분기 실적 코멘트") == "2023Q3" and q("2023년 4Q 실적 코멘트") == "2023Q4" and q("3Q26 Review") == "2026Q3"
    assert q("회사 소개 및 주요 경영현황 설명") is None
    ir = [{"date": "2026-11-23", "title": "2026년 3분기 IR Book", "file": "h3", "src": "https://www.dsnl.co.kr/a.pdf"},
          {"date": "2026-11-12", "title": "덕산네오룩스, 2026년 3분기 경영실적", "file": "g3", "src": "https://m.irgo.co.kr/IR자료/1"},
          {"date": "2026-05-21", "title": "덕산네오룩스, 2026년 1분기 경영실적 발표", "file": "g1", "src": "https://m.irgo.co.kr/IR자료/2"}]
    assert research.irgo_superseded(ir) == {"g3": "h3"}
    ir[0]["title"] = "잉글우드랩(자회사) 2026년 3분기 IR Book"  # 자회사 IR은 모회사 IR을 대신하지 못한다
    assert research.irgo_superseded(ir) == {}


# 3) 산업 리포트 정독자 나눔: 마지막 조각이 15쪽 미만이면 앞 조각에 붙인다(R97 90쪽 → 1-40 / 41-90)
def test_read_plan_last_small_chunk_merged():
    plan = sources.plan_pages(["산업 " + "글 " * 200] * 90, "피엠티", "147760")
    assert [(c[0], c[-1]) for c in plan["chunks"]] == [(1, 40), (41, 90)]


# 4) 정독 기간 밖 증권사의 12개월 안 최신 리포트는 1편씩 훑기에(상한 6)
def test_stale_brokers_latest_to_skim(tmp_path, monkeypatch):
    b, root, rows = setup(tmp_path, monkeypatch, [])
    for br in ("KB증권", "NH투자증권", "DS투자증권"):
        add(root, rows, "company", "2026-08-10", br, "리뷰", 6, [1])
    add(root, rows, "company", "2026-05-13", "BNK투자증권", "새", 5, [1])
    add(root, rows, "company", "2026-02-12", "BNK투자증권", "옛", 5, [1])
    for k, br in enumerate(("교보증권", "키움증권", "SK증권", "하나증권", "스터닝밸류리서치", "유진투자증권")):
        add(root, rows, "company", f"2026-03-{10 - k:02d}", br, "리뷰", 6, [1])
    add(root, rows, "company", "2025-11-01", "신한투자증권", "아주 옛", 6, [1])   # 12개월 밖
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    s = sources.reading_split("X", "2026-12-02", "2026-11-12")
    stale = [(r["broker"], r["date"]) for r in s["helpers"] if r.get("why") == "상한 밖 증권사 최신"]
    assert stale == [("BNK투자증권", "2026-05-13"), ("교보증권", "2026-03-10"), ("키움증권", "2026-03-09"),
                     ("SK증권", "2026-03-08"), ("하나증권", "2026-03-07"), ("스터닝밸류리서치", "2026-03-06")]
    assert {r["broker"] for r in s["latest"]} == {"KB증권", "NH투자증권", "DS투자증권"}
    assert "신한투자증권" not in {r["broker"] for r in s["helpers"]}


# 5) 빠진 쪽 검사는 정독 목록 A의 쪽 이미지만 본다
def test_coverage_only_reading_list_a(tmp_path, monkeypatch):
    monkeypatch.setattr(pi, "DATA", tmp_path)
    (tmp_path / "X" / "pages").mkdir(parents=True)
    (tmp_path / "X" / "deep").mkdir()
    for n in ("R01-p1", "R01-p2", "R05-p3", "R05-p4", "R118-p112"):
        (tmp_path / "X" / "pages" / f"{n}.png").write_bytes(b"x")
    (tmp_path / "X" / "reading_tasks.md").write_text(
        "### A. 핵심\n- [R01] KB\n- [R05] 산업 · 쪽 이미지 R05:3\n### B. 훑기\n- [R118] x · 볼 쪽 R118:112\n", encoding="utf-8")
    (tmp_path / "X" / "deep" / "cards_a.md").write_text("### [K1] a\n- 사실 [R01-p1]\n", encoding="utf-8")
    assert pi.coverage("X") == ["R01-p2", "R05-p3"]


# 7) --final: edit_K*.md를 K순으로 합쳐 issue_map.md를 만든다(issue_map.md가 더 새로우면 두고 표만)
def test_final_joins_edits(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {"R01": {"label": "KB 2026-11-01 「a」"}})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "edit_K10.md").write_text("# K10 새\n- z [R01-p1]\n", encoding="utf-8")
    (d / "edit_K2.md").write_text("# K2 둘\n- b\n", encoding="utf-8")
    (d / "edit_K0_K9.md").write_text("# K0 영\n- a\n", encoding="utf-8")
    t = ic.final("X").read_text(encoding="utf-8")
    assert "## 출처별 발간일" in t and t.index("# K0 영") < t.index("# K2 둘") < t.index("# K10 새")
    f = d / "issue_map.md"
    f.write_text(t + "\n## 보충\n- 메인이 붙임\n", encoding="utf-8")
    later = time.time() + 5
    os.utime(f, (later, later))
    t2 = ic.final("X").read_text(encoding="utf-8")
    assert "## 보충" in t2 and t2.count("## 출처별 발간일") == 1


# 8) raw: 뉴스 선별의 공시·복수 보도 기사를 카드처럼 맨 끝에
def test_raw_appends_news_cards(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "cards_a.md").write_text("### [K1] a\n- 사실 [R01-p1]\n", encoding="utf-8")
    (tmp_path / "X" / "news").mkdir()
    items = [{"date": "2026-12-07", "title": "대여금 812억원 3년 연장", "url": "https://www.vegannews.co.kr/n?no=1", "보도수": 1, "flag": "",
              "lead": "지난 4일 금전대여 기간 연장 공시를 통해 잔액 812억원의 기간을 연장했다."},
             {"date": "2026-12-03", "title": "가족친화인증 획득", "url": "https://n.news.naver.com/a", "보도수": 6, "flag": "", "lead": "인증 기간 3년"},
             {"date": "2026-11-09", "title": "삼성증권 목표가 하향", "url": "https://x.kr/a", "보도수": 1,
              "flag": "커버리지 누락(라이브러리에 없는 리포트 인용: 삼성)", "lead": "5일 공시한 잠정실적"},
             {"date": "2026-08-16", "title": "부품株 고공행진", "url": "https://y.kr/a", "보도수": 1, "flag": "", "lead": "업계에 따르면"}]
    (tmp_path / "X" / "news" / "triage.json").write_text(json.dumps({"items": items}, ensure_ascii=False), encoding="utf-8")
    f, stats, _ = ic.merge("X")
    t = f.read_text(encoding="utf-8")
    news = t.split("## 뉴스(triage A·B)", 1)[1]
    assert "812억원" in news and "[news vegannews.co.kr 2026-12-07]" in news and "가족친화" in news
    assert "삼성증권" not in news and "고공행진" not in news
    assert stats == {"K1": (1, 0)}

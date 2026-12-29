import json
import fitz
from style_lint import number_conflicts, reading_coverage

KPI = ["2공장 투자"]


def test_conflict_same_item_different_numbers():
    md = "2공장 투자 400억원이 잡혀 있다.\n\n다른 자료는 2공장 투자 1,000억원이라고 쓴다."
    assert len(number_conflicts(md, KPI)) == 1


def test_no_conflict_when_years_differ():
    md = "2024년 매출 100억원을 기록했다.\n\n2025년 매출 200억원으로 늘었다."
    assert number_conflicts(md, ["매출"]) == []


def test_no_conflict_in_table_or_same_value():
    md = "| 2공장 투자 400억원 |\n\n2공장 투자 1,000억원이다.\n\n2공장 투자 1,000억원이다."
    assert number_conflicts(md, KPI) == []


def _setup(tmp_path, cite):
    base = tmp_path / "data" / "999999"
    (base / "deep").mkdir(parents=True)
    (base / "meta.json").write_text(json.dumps({"name": "테스트"}), encoding="utf-8")
    rep = tmp_path / "data" / "reports" / "테스트"
    rep.mkdir(parents=True)
    doc = fitz.open()
    for _ in range(4):
        doc.new_page()
    doc.save(str(rep / "2026-01-02_NH투자증권_테스트 리포트.pdf"))
    (base / "deep" / "n.md").write_text(f"NH투자증권 테스트 리포트 2026-01-02 정독. 핵심은 {cite}.", encoding="utf-8")
    return base


def test_coverage_half_ok(tmp_path):
    assert reading_coverage(_setup(tmp_path, "(p.1-2)")) == []  # 2/4 = 50%


def test_coverage_low_warns(tmp_path):
    w = reading_coverage(_setup(tmp_path, "(p.1)"))  # 1/4 = 25%
    assert len(w) == 1 and "25%" in w[0]


def test_no_conflict_estimate_years():
    md = "25E 매출 100억원으로 본다.\n\n26E 매출 200억원으로 본다."
    assert number_conflicts(md, ["매출"]) == []


def test_unread_pdf_not_warned(tmp_path):
    base = _setup(tmp_path, "(p.1-2)")
    (base / "deep" / "n.md").write_text("다른 얘기만 있다.", encoding="utf-8")
    assert reading_coverage(base) == []


def test_named_pdf_without_pages_warns(tmp_path):
    base = _setup(tmp_path, "(p.1-2)")
    (base / "deep" / "n.md").write_text("읽은 쪽: NH투자증권 테스트 리포트 2026-01-02 | 요약만", encoding="utf-8")
    assert len(reading_coverage(base)) == 1


def test_core_note_excluded_line(tmp_path):
    from style_lint import core_notes
    base = tmp_path / "d"
    (base / "deep").mkdir(parents=True)
    (base / "deep" / "n.md").write_text("[핵심] 매출 98765억\n[핵심][제외: 다른 종목] 매출 55555억", encoding="utf-8")
    out = core_notes(base, "본문 없음")
    assert len(out) == 1 and "98765" in out[0]


def test_stale_cutoff_uses_earnings_release(tmp_path):
    import json
    from style_lint import stale_estimates
    base = tmp_path / "d"
    (base / "doc_cache").mkdir(parents=True)
    (base / "doc_cache" / "20261116000001.html").write_text("x", encoding="utf-8")
    md = "NH(11/05)는 올해 영업이익을 100억원으로 추정했다."
    assert stale_estimates(base, md) == []  # 폴백 11/02 이후 → 통과
    (base / "facts.json").write_text(json.dumps({"filings": [{"date": "20261110", "title": "영업(잠정)실적(공정공시)"}]}), encoding="utf-8")
    w = stale_estimates(base, md)  # 발표 11/10 이전 추정
    assert len(w) == 1 and "11/10" in w[0] and "14일" not in w[0]


def test_company_pdfs_skips_industry_and_noise(tmp_path):
    import json
    from sources import company_pdfs
    for n in ["2026-11-01_NH투자증권_종목.pdf", "2026-11-02_DS투자증권_[산업] 전망.pdf", "2026-11-03_KB증권_데일리.pdf"]:
        (tmp_path / n).write_bytes(b"x")
    rows = [{"kind": "company", "file": str(tmp_path / "2026-11-01_NH투자증권_종목.pdf")},
            {"kind": "industry", "file": str(tmp_path / "2026-11-02_DS투자증권_[산업] 전망.pdf")},
            {"kind": "company", "file": str(tmp_path / "2026-11-03_KB증권_데일리.pdf")}]
    (tmp_path / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    assert [p.name for p in company_pdfs(tmp_path)] == ["2026-11-01_NH투자증권_종목.pdf"]


def test_readability_gates(tmp_path, monkeypatch):
    import style_lint
    monkeypatch.setattr(style_lint, "DATA", tmp_path)
    b = tmp_path / "X"
    b.mkdir()
    monkeypatch.setattr(style_lint, "negative_claims", lambda code, md: [])  # 원문 대조는 따로 테스트한다
    bad = ("# 회사 : 매출 100억원·이익 20억원·잔고 300억원\n\n매출은 1, 2, 3, 4, 5억원이고 이익은 6, 7, 8, 9억원이다.\n\n"
           "자세한 값은 deep/notes.md 참고.\n\n## 지금 무슨 일이 : 가\n\n글.\n")
    (b / "report.md").write_text(bad, encoding="utf-8")
    msgs = " ".join(style_lint.lint("X"))
    for k in ["제목 숫자 3개", "'# 부록' 없음", "첫 두 문단 숫자", "내부 파일명", "지어낸 이름표"]:
        assert k in msgs, k
    good = "# 회사 : 북미 첫 출하 12월 시작\n\n회사는 감속기를 만든다.\n\n로봇 고객이 늘고 있다.\n\n## 수급 현황\n\n글.\n\n# 부록\n\n| 표 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |\n"
    (b / "report.md").write_text(good, encoding="utf-8")
    msgs = " ".join(style_lint.lint("X"))
    for k in ["제목 숫자", "'# 부록' 없음", "첫 두 문단 숫자", "내부 파일명", "지어낸 이름표"]:
        assert k not in msgs, k


def test_structure_sections_now_and_events():
    from style_lint import structure, jargon
    good = ("# A : B\n\n■ 회사는 변압기 제조\n■ 투자포인트는 수주\n■ 실적 개선 전망\n\n## 기업개요\n\n설명.\n\n## 산업현황\n\n시장 [W01] [R110-p5].\n\n"
            "## 투자포인트\n\n### 1) 수주 확대\n\n가.\n\n### 2) 생산능력 상한\n\n나.\n\n## 실적 추이 및 전망\n\n배가 늦어 매출 1건이 밀렸다.\n\n"
            "## 증권사 시각 : 매수 유지\n\n갈린다.\n\n## Valuation\n\n다.\n\n"
            "## 리스크\n\n- 마진.\n\n## 향후 확인 사항\n\n| 날짜 | 이벤트 | 확인할 것 | 기본 가정 | 다르게 나오면 |\n|---|---|---|---|---|\n"
            "| 2027-02 | 4Q 실적 | 이연 회수 | 매출 2,150억원 | 1,900억원 미만이면 약세 |\n\n# 부록\n\n## 확인이 필요한 질문\n\n1. 질문\n")
    assert structure(good, "2026-12-01") == []
    bad = good.replace("## 증권사 시각 : 매수 유지\n\n갈린다.\n\n", "").replace("2027-02", "2026-10").replace("매출 2,150억원", "")
    msgs = " ".join(structure(bad, "2026-12-01"))
    for k in ["'증권사 시각' 절", "기준일 이전", "빈 칸"]:
        assert k in msgs, k
    one = good.replace("### 2) 생산능력 상한\n\n나.\n\n", "")
    from pathlib import Path
    from style_lint import thesis_points
    assert any("투자포인트가 2개 이상" in m for m in thesis_points(one, Path("없는 폴더")))   # 개수는 thesis_points 한 곳(2026-12-08)
    assert any("체크포인트가 3줄" in m for m in structure(good.replace("■ 실적 개선 전망\n", ""), "2026-12-01"))
    assert jargon("## 3분기 실적\n\n운전자본이 늘었다.\n\n# 부록\n\n재공품") == ["회계 용어 '운전자본' 본문 사용 — 사업 언어로 풀거나 같은 문장에서 설명"]


def test_nums_skips_labels():
    from style_lint import nums
    s = "2027년 3분기(3Q26) 12개월 선행 PER은 11월 5일 14.8배, HS 850422 단가 9달러, 154kV, 2027E 매출 8,300억원"
    assert nums(s) == ["14.8", "9", "8,300"]
    assert nums("매출 100억원 [R03-p12], 범위 [I04-p5-9], 공시 [D02]") == ["100"]  # 출처 ID는 숫자로 세지 않는다


def test_industry_section_needs_two_sources():
    md = "# A : B\n\n## 기업개요\n\n설명.\n\n## 산업현황\n\n시장 규모는 크다.\n"
    from style_lint import structure
    assert any("산업현황' 절 출처" in x for x in structure(md))


def test_new_stock_false_blocks():
    """2026-12-19 새 종목 점검: 날짜를 숫자로 세어 '자료:' 줄이, 부품·사업 이름이 비유·하락형으로 막혔다."""
    import style_lint as sl
    assert sl.nums("자료: 현대차증권(2026-12-01), 신한투자증권(2026-10-07)") == []
    for ok in ("글로벌 제약사 위탁생산 수주", "할인점 입점 확대", "묶음 상품 판매 증가", "지연 시간을 줄인 스위치"):
        assert not sl.POINT_NEG.search(ok), ok
    for bad in ("공급 제약", "인도 지연", "할인 요인", "이익을 묶는 구조"):
        assert sl.POINT_NEG.search(bad), bad
    assert not any(m in "로봇의 발목 관절과 풍력 터빈의 날개" for m in sl.METAPHOR)
    assert "[핵심]" in sl.TRACE


def test_event_table_after_other_table():
    """체크포인트 절에 생산능력 같은 표가 먼저 와도 일정 표를 찾고, 빈 '기본 가정' 칸은 계속 막는다."""
    import style_lint
    md = ("# 회사\n\n## 향후 이벤트·체크포인트\n\n| 생산능력 | 1분기 |\n|---|---|\n| D램 | 750 |\n\n"
          "| 날짜 | 이벤트 | 확인할 것 | 기본 가정 | 다르게 나오면 |\n|---|---|---|---|---|\n| 2027-01 | CES | 공개 | %s | 상향 |\n")
    hit = lambda s: [x for x in style_lint.structure(md % s, "2026-12-18") if "향후 확인 표" in x]
    assert hit("추정에 넣지 않음") == []
    assert len(hit("")) == 1

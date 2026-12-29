import json

import fitz

import citations
import sources


def pdf(path, pages):
    path.parent.mkdir(parents=True, exist_ok=True)
    d = fitz.open()
    for _ in range(pages):
        d.new_page()
    d.save(path)
    d.close()


def setup(tmp_path, monkeypatch, files):
    monkeypatch.setattr(sources, "DATA", tmp_path)
    monkeypatch.setattr(citations, "DATA", tmp_path)
    b = tmp_path / "X"
    (b / "deep").mkdir(parents=True)
    (b / "meta.json").write_text(json.dumps({"name": "테스트"}, ensure_ascii=False), encoding="utf-8")
    root = tmp_path / "reports" / "테스트"
    root.mkdir(parents=True)
    rows = []
    for name, pages in files:
        pdf(root / name, pages)
        d, br = name.split("_")[:2]
        rows.append({"kind": "company", "broker": br, "date": d, "title": "제목", "file": str(root / name)})
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return b, root, rows


def test_ids_stable_and_append(tmp_path, monkeypatch):
    b, root, rows = setup(tmp_path, monkeypatch, [("2026-10-01_KB증권_a.pdf", 3), ("2026-11-01_NH투자증권_b.pdf", 5)])
    ids = sources.source_ids("X")
    assert ids["R01"]["label"].startswith("KB증권 2026-10-01") and ids["R02"]["pages"] == 5
    pdf(root / "2026-01-01_신한투자증권_c.pdf", 2)  # 날짜가 가장 이른 새 파일
    rows.append({"kind": "company", "broker": "신한투자증권", "date": "2026-01-01", "title": "제목", "file": str(root / "2026-01-01_신한투자증권_c.pdf")})
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    ids2 = sources.source_ids("X")
    assert ids2["R01"]["file"] == ids["R01"]["file"] and ids2["R02"]["file"] == ids["R02"]["file"]
    assert ids2["R03"]["label"].startswith("신한투자증권")
    (root / "2026-10-01_KB증권_a.pdf").unlink()
    assert sources.source_ids("X")["R01"]["missing"] is True


def test_check_unknown_page_and_points(tmp_path, monkeypatch):
    b, _, _ = setup(tmp_path, monkeypatch, [("2026-10-01_KB증권_a.pdf", 3)])
    (b / "deep" / "n.md").write_text("- 매출 100억원 [R01-p2]\n", encoding="utf-8")
    md = ("# T : x\n\n## 증권사 시각\n\n표.\n\n## 티빙 손익 : 가\n\n근거 [R01-p2] 그리고 [R09-p1], [R01-p99].\n\n"
          "## TV 광고 : 나\n\n근거 없음.\n\n## 밸류에이션\n\n값.\n\n# 부록\n\n## 부록 절 : 세지 않는다\n")
    (b / "report.md").write_text(md, encoding="utf-8")
    msgs = citations.check("X")
    assert sum("모르는 출처 ID [R09-p1]" in m for m in msgs) == 1
    assert sum("쪽 범위 밖 [R01-p99]" in m for m in msgs) == 1
    assert sum("TV 광고" in m for m in msgs) == 1 and not any("티빙 손익" in m or "부록 절" in m or "밸류에이션" in m for m in msgs)
    (b / "report.md").write_text("# T : x\n\n## 증권사 시각\n\n표.\n\n## 티빙 손익\n\n근거 [R01-p1] [R01-p2-3].\n\n## 밸류에이션\n\n값.\n", encoding="utf-8")
    assert citations.check("X") == []
    ir = ("# T : x\n\n## 투자포인트\n\n### 1) 티빙 손익\n\n근거 [R01-p1] [R01-p2].\n\n### 2) TV 광고\n\n근거 [R01-p1].\n\n"
          "## 실적 추이 및 전망\n\n가.\n\n## 증권사 시각\n\n표.\n\n## Valuation\n\n값.\n")  # IR 양식: 투자포인트 ### 하나하나
    (b / "report.md").write_text(ir, encoding="utf-8")
    msgs = citations.check("X")
    assert len(msgs) == 1 and "2) TV 광고" in msgs[0]


def test_notes_without_ids_flagged_and_legacy(tmp_path, monkeypatch):
    b, _, _ = setup(tmp_path, monkeypatch, [("2026-10-01_KB증권_a.pdf", 3)])
    (b / "deep" / "n.md").write_text("- 매출 100억원 (p.2)\n", encoding="utf-8")
    (b / "report.md").write_text("# T : x\n\n본문.\n", encoding="utf-8")
    assert citations.legacy("X")  # 목록 파일도 인용도 없음 → 옛 방식
    sources.source_ids("X")       # 수집 단계가 목록을 만든 뒤에는 검사 대상
    assert not citations.legacy("X")
    assert any("정독 노트" in m for m in citations.check("X"))


def test_no_reports_uses_filings(tmp_path, monkeypatch):
    b, _, _ = setup(tmp_path, monkeypatch, [])
    (b / "doc_cache").mkdir()
    (b / "doc_cache" / "20261114000001.html").write_text("<p>x</p>", encoding="utf-8")
    (b / "sec").mkdir()
    (b / "sec" / "20240717000410.md").write_text("x", encoding="utf-8")
    ids = sources.source_ids("X")
    assert set(ids) == {"D01", "S01"}
    (b / "deep" / "n.md").write_text("- 매출 [D01]\n", encoding="utf-8")
    (b / "report.md").write_text("# T : x\n\n## 증권사 시각\n\n없음.\n\n## 수주 : 가\n\n공시 [D01], 신고서 [S01].\n\n## 밸류에이션\n\n값.\n", encoding="utf-8")
    assert citations.check("X") == []


def test_cite_text():
    assert citations.cite_text("매출 증가 [R03-p12], 범위 [R03-p12-14], 공시 [D02]") == "매출 증가 (R03 p.12), 범위 (R03 p.12-14), 공시 (D02)"


def test_source_list_does_not_create_registry(tmp_path, monkeypatch):
    b, _, _ = setup(tmp_path, monkeypatch, [("2026-10-01_KB증권_a.pdf", 3)])
    assert citations.source_list("X", "인용 없는 본문") == []
    assert not (b / "source_ids.json").exists()


def test_reading_split(tmp_path, monkeypatch):
    files = [("2026-11-06_KB증권_리뷰.pdf", 6), ("2026-11-05_NH투자증권_리뷰.pdf", 6), ("2026-10-10_KB증권_프리뷰.pdf", 5),
             ("2026-08-10_삼성증권_리뷰.pdf", 8), ("2026-03-02_키움증권_개시.pdf", 30), ("2025-01-02_하나증권_옛날.pdf", 5),
             ("2026-11-24_한국IR협의회_기업.pdf", 28)]
    b, root, rows = setup(tmp_path, monkeypatch, files)
    pdf(root / "2026-09-01_DS투자증권_[산업] 전망.pdf", 60)
    rows.append({"kind": "industry", "broker": "DS투자증권", "date": "2026-09-01", "title": "전망", "hits": 9, "pages": [3, 4, 5], "file": str(root / "2026-09-01_DS투자증권_[산업] 전망.pdf")})
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    s = sources.reading_split("X", "2026-12-02", "2026-11-05")
    names = lambda k: [r["broker"] for r in s[k]]
    assert names("latest") == ["KB증권", "NH투자증권", "삼성증권"]      # 최근 6개월 증권사별 최신 1편(KB 프리뷰는 빠짐)
    assert [r["after_release"] for r in s["latest"]] == [True, True, False]
    assert names("deep") == ["키움증권"] and names("ircouncil") == ["한국IR협의회"] and names("industry") == ["DS투자증권"]
    assert [(r["date"], r["why"]) for r in s["helpers"]] == [("2026-10-10", "이전 리포트 — 첫 쪽만(논리의 흐름)")]   # 12개월 안 이전 리포트는 첫 쪽 훑기
    assert [(r["date"], r["why"]) for r in s["old"]] == [("2025-01-02", "기간 밖")]
    assert s["latest"][0]["id"].startswith("R") and s["deep"][0]["n_pages"] == 30


def add(root, rows, kind, d, br, title, n, pages=()):
    f = root / f"{d}_{br}_{len(rows)}.pdf"
    pdf(f, n)
    rows.append({"kind": kind, "broker": br, "date": d, "title": title, "hits": len(pages), "pages": list(pages), "file": str(f)})


def test_industry_pick_newest_real_industry_reports(tmp_path, monkeypatch):
    """산업 리포트는 산업 자체를 분석하려고 읽는다(사용자 2026-12-03): 정독 앞 2편은 6개월 안 20쪽 이상 중 최신·증권사 분산,
    3번째는 이 종목을 가장 깊이 다룬 편. 훑기는 업종 키워드 또는 2쪽 이상 언급, 정기물·다른 회사 리포트는 뺀다. 모자라면 기간을 넓힌다."""
    b, root, rows = setup(tmp_path, monkeypatch, [])
    add(root, rows, "industry", "2026-12-01", "iM증권", "로봇 Weekly", 30, [1, 2])
    add(root, rows, "industry", "2026-11-30", "하나증권", "2차전지 산업", 60, [5, 6])
    add(root, rows, "industry", "2026-11-20", "하나증권", "2차전지 전망", 40, range(1, 20))
    add(root, rows, "industry", "2026-11-25", "LS증권", "HD현대일렉트릭(267260) 실적", 22, range(1, 8))
    add(root, rows, "industry", "2026-11-10", "DS투자증권", "데이터 노트", 10, range(1, 8))
    add(root, rows, "industry", "2026-11-15", "유진투자증권", "ESS 산업", 8)
    add(root, rows, "industry", "2026-10-01", "KB증권", "업종 전망", 30, [2, 3])
    add(root, rows, "industry", "2026-03-01", "NH투자증권", "옛 심층", 80, [1, 2])
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    (root / "keywords.json").write_text(json.dumps({"kw": ["ESS"]}), encoding="utf-8")
    s = sources.reading_split("X", "2026-12-02", "2026-11-05")
    assert [(r["date"], r["broker"]) for r in s["industry"]] == [("2026-11-30", "하나증권"), ("2026-10-01", "KB증권"), ("2026-11-20", "하나증권")]
    assert [r["broker"] for r in s["helpers"]] == ["NH투자증권"]   # 15쪽 미만(유진 8·DS 10쪽)은 후보가 아니다 → 12개월로 넓혀 NH 80쪽
    assert any("산업 훑기" in n for n in s["notes"])
    why = {r["broker"]: r["why"] for r in s["old"]}
    assert why["LS증권"] == "다른 회사 리포트" and why["iM증권"] == "정기 통계·뉴스 묶음"


def test_company_main_event_and_older(tmp_path, monkeypatch):
    """증권사 대표 = 발표 뒤 4쪽 이상 중 가장 긴 것(짧은 코멘트가 실적 분석을 밀어내지 않게). 대표 뒤 코멘트·이벤트 리포트는 훑기,
    같은 증권사의 이전 리뷰는 목록만."""
    b, root, rows = setup(tmp_path, monkeypatch, [])
    add(root, rows, "company", "2026-11-20", "KB증권", "테스트 코멘트", 2, [1])
    add(root, rows, "company", "2026-11-06", "KB증권", "3Q Review", 8, [1, 2])
    add(root, rows, "company", "2026-09-10", "KB증권", "Investor Day 후기", 5, [1])
    add(root, rows, "company", "2026-08-01", "KB증권", "2Q Review", 6, [1])
    add(root, rows, "company", "2026-11-05", "NH투자증권", "실적 리뷰", 5, [1])
    add(root, rows, "company", "2026-11-05", "DS투자증권", "실적 리뷰", 6, [1])   # 같은 날이면 긴 쪽이 정독
    add(root, rows, "industry", "2026-11-01", "NH투자증권", "[로보틱스] THE HUMANOIDS", 176, [9, 10])   # '종목'으로 왔어도 산업
    rows[-1]["kind"] = "company"
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    s = sources.reading_split("X", "2026-12-02", "2026-11-05", latest_max=2)
    assert [(r["broker"], r["date"]) for r in s["latest"]] == [("KB증권", "2026-11-06"), ("DS투자증권", "2026-11-05")]
    assert [(r["broker"], r["date"], r.get("why"), r.get("over_cap")) for r in s["helpers"]] == [
        ("KB증권", "2026-11-20", "대표 뒤 최신 코멘트", None), ("NH투자증권", "2026-11-05", None, True), ("KB증권", "2026-09-10", "이벤트", None),
        ("KB증권", "2026-08-01", "이전 리포트 — 첫 쪽만(논리의 흐름)", None)]   # 이전 리뷰는 첫 쪽만 — 논리의 흐름 재료
    assert s["deep"] == [] and [r["title"] for r in s["industry"]] == ["[로보틱스] THE HUMANOIDS"]
    assert s["old"] == []


def test_series_without_weekly_in_title(tmp_path, monkeypatch):
    """하나증권 '반도체/소부장(Overweight): …'는 매주 나오는 시리즈 — 정독 후보에서 빼고 훑기엔 최신 1편만."""
    b, root, rows = setup(tmp_path, monkeypatch, [])
    monkeypatch.setattr(sources, "listed", lambda q: False)   # '반도체/소부장'은 상장사가 아님(실제로는 네이버 자동완성이 확인)
    for d in ("2026-11-29", "2026-11-22", "2026-11-15"):
        add(root, rows, "industry", d, "하나증권", f"반도체/소부장(Overweight): 주제 {d}", 30, [1, 2])
    add(root, rows, "industry", "2026-11-16", "유안타증권", "소부장, 캐파의 시간", 32, [1, 2])
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    s = sources.reading_split("X", "2026-12-02", "2026-11-05")
    assert [r["broker"] for r in s["industry"]] == ["유안타증권"]
    assert [r["date"] for r in s["helpers"]] == ["2026-11-29"]
    assert sum(r["why"] == "정기 통계·뉴스 묶음" for r in s["old"]) == 2


def test_foreign_ipo_etf_titles_are_other_company():
    for title in ("CATL(3750.HK): 3Q26 Re - ESS", "Fluence Energy(FLNC.US) : 분기 ESS 수주", "토요타(7203.JP): 실적 호조",
                  "[IPO/스몰캡]제이앤티지-ESS와 수소에너지", "[New K-ETF] 반도체 소부장 액티브"):
        assert sources.other_company({"title": title, "pages": [1, 2], "n_pages": 5}, "삼성SDI", "006400"), title
    assert not sources.other_company({"title": "2027년 배터리 연간전망: 가동률", "pages": [1], "n_pages": 16}, "삼성SDI", "006400")


def test_industry_skim_drops_short_comments_keeps_sector_reports(tmp_path, monkeypatch):
    """중소형주: 업종 리포트에 이름이 안 나와도 4쪽 이상 업종 리포트는 훑고, 1~3쪽 스팟 코멘트는 뺀다."""
    b, root, rows = setup(tmp_path, monkeypatch, [])
    (root / "keywords.json").write_text(json.dumps({"kw": ["소부장"], "auto": False}, ensure_ascii=False), encoding="utf-8")
    add(root, rows, "industry", "2026-11-23", "SK증권", "2027년 반도체 소부장 연간전망", 16, [])
    add(root, rows, "industry", "2026-11-25", "IBK투자증권", "Spot Comment : 소부장 변화의 서막", 2, [])
    add(root, rows, "industry", "2026-11-20", "교보증권", "소부장 짧은 메모", 3, [2, 3])   # 15쪽 미만은 언급이 있어도 뺀다(사용자 2026-12-03)
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    s = sources.reading_split("X", "2026-12-02", "2026-11-05")
    assert [r["broker"] for r in s["helpers"]] == ["SK증권"]
    assert {r["broker"]: r["why"] for r in s["old"]} == {"IBK투자증권": "15쪽 미만 산업 리포트", "교보증권": "15쪽 미만 산업 리포트"}


def test_industry_covered_first_sector_only_as_fallback(tmp_path, monkeypatch):
    """이 종목을 2쪽 이상 다룬 산업 리포트가 12개월에 2편 이상이면 그것만 — 언급 0쪽 업종 리포트(CJ ENM의 K-pop 전망)는 뺀다."""
    b, root, rows = setup(tmp_path, monkeypatch, [])
    (root / "keywords.json").write_text(json.dumps({"kw": ["엔터"], "auto": False}, ensure_ascii=False), encoding="utf-8")
    add(root, rows, "industry", "2026-11-16", "DS투자증권", "음식료·엔터·미디어 2027년 전망", 68, range(1, 11))
    add(root, rows, "industry", "2026-11-10", "하나증권", "엔터/미디어 약속의 홀수 해", 41, [3, 4, 5, 6])
    add(root, rows, "industry", "2026-11-17", "키움증권", "엔터/레저 27년 전망", 61, [])
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    s = sources.reading_split("X", "2026-12-02", "2026-11-05")
    assert [r["broker"] for r in s["industry"]] == ["DS투자증권", "하나증권"] and s["helpers"] == []
    assert {r["broker"]: r["why"] for r in s["old"]} == {"키움증권": "이 종목을 다루지 않음(1쪽 이하 언급)"}
    assert not any("대체" in n for n in s["notes"])


def test_company_window_widens_when_few_brokers(tmp_path, monkeypatch):
    b, root, rows = setup(tmp_path, monkeypatch, [])
    for d, br in [("2026-11-01", "KB증권"), ("2026-03-01", "NH투자증권"), ("2026-02-01", "DS투자증권")]:
        add(root, rows, "company", d, br, "리뷰", 5, [1])
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    s = sources.reading_split("X", "2026-12-02", "2026-11-05")
    assert {r["broker"] for r in s["latest"]} == {"KB증권", "NH투자증권", "DS투자증권"} and any("종목 리포트" in n for n in s["notes"])


def test_other_company_and_dup():
    oc = sources.other_company
    assert oc({"title": "[미디어] SBS: 27년 본격 턴어라운드 전망", "pages": [2, 4], "n_pages": 5}, "CJ ENM")
    assert not oc({"title": "CJ ENM(035760): 3Q 광고 반등", "pages": [1, 2], "n_pages": 7}, "CJ ENM")
    assert not oc({"title": "3Q26 Review: 매출말고 출하량", "pages": [1, 8], "n_pages": 8}, "산일전기")
    assert not oc({"title": "본업의 회복 시그널", "pages": [1], "n_pages": 8}, "CJ ENM")


def test_same_broker_older_reports_listed_only(tmp_path, monkeypatch):
    files = [(f"2026-11-{d:02d}_KB증권_r{d}.pdf", 5) for d in range(1, 26)] + [("2026-07-01_NH투자증권_old.pdf", 5)]
    b, root, rows = setup(tmp_path, monkeypatch, files)
    s = sources.reading_split("X", "2026-12-02", "2026-12-01")   # 발표 뒤 리포트 없음 → 증권사마다 최신 4쪽 이상 1편
    assert [r["broker"] for r in s["latest"]] == ["KB증권", "NH투자증권"]
    assert [r["date"] for r in s["helpers"]] == ["2026-11-24", "2026-11-23", "2026-11-22"]   # 증권사당 최근 3편만
    assert len(s["old"]) == 21


def test_recent_titles(tmp_path, monkeypatch):
    b, root, rows = setup(tmp_path, monkeypatch, [("2026-11-06_KB증권_새 리포트.pdf", 3), ("2026-01-02_NH투자증권_옛 리포트.pdf", 3)])
    (b / "news").mkdir()
    (b / "news" / "clusters.json").write_text(json.dumps([{"date": "2026-11-20 10:00", "title": "한중 FTA 기대"},
                                                          {"date": "2026-03-01 10:00", "title": "옛 뉴스"}], ensure_ascii=False), encoding="utf-8")
    t = sources.recent_titles("X", "2026-12-02")
    assert t[0] == "2026-11-20 [뉴스] 한중 FTA 기대" and any("KB증권" in x for x in t) and not any("옛" in x for x in t)


def test_figure_coverage(tmp_path, monkeypatch):
    import page_images as pi
    monkeypatch.setattr(pi, "DATA", tmp_path)
    (tmp_path / "X" / "pages").mkdir(parents=True)
    (tmp_path / "X" / "deep").mkdir()
    for n in ("R01-p1", "R01-p2", "I04-p10"):
        (tmp_path / "X" / "pages" / f"{n}.png").write_bytes(b"x")
    (tmp_path / "X" / "deep" / "figures_a.md").write_text("### [R01-p1] 표" + chr(10) + "### [I04-p10] 그림", encoding="utf-8")
    assert pi.coverage("X") == ["R01-p2"]
    (tmp_path / "X" / "deep" / "cards_b.md").write_text("- 사실 [R01-p2] / 버린 쪽: I04-p10", encoding="utf-8")
    assert pi.coverage("X") == []
    assert pi.pages_in("[R115-p1·p2] R124-p1-3 I01-p5~6, I01-p9") == {
        "R115-p1", "R115-p2", "R124-p1", "R124-p2", "R124-p3", "I01-p5", "I01-p6", "I01-p9"}
    # 금액·분기·날짜·줄바꿈 뒤 숫자를 쪽으로 오인하지 않는다, 앞 0은 무시
    assert pi.pages_in("R124-p17 -72억 / I04-p5, 3Q26 / S01-p1-20261203 / I01-p9\n- 12월 / [R01-p05]") == {
        "R124-p17", "I04-p5", "S01-p1", "I01-p9", "R01-p5"}


def test_review_fixes_own_ipo_peer_data_series(monkeypatch):
    """코드 리뷰(2026-12-03) 회귀: 자기 IPO·자기 코드·이 종목 위주 비교 리포트는 다른 회사가 아니고, 'Data Center'는 정기물이 아니다."""
    monkeypatch.setattr(sources, "listed", lambda w: True)
    oc = sources.other_company
    assert not oc({"title": "두산: 자회사 IPO 기대", "pages": [1], "n_pages": 5}, "두산")
    assert not oc({"title": "삼성SDI(006400): 3Q Review", "pages": [1, 2], "n_pages": 4}, "삼성SDI", "006400")
    assert not oc({"title": "[반도체] 삼성전자 vs SK하이닉스", "pages": list(range(1, 21)), "n_pages": 30}, "SK하이닉스")
    assert oc({"title": "[반도체] 삼성전자 실적", "pages": [3], "n_pages": 30}, "SK하이닉스")
    assert not sources.PERIODIC.search("[전력기기] AI Data Center 전력 수요") and sources.PERIODIC.search("[이차전지] 7월 EV 배터리 data")


def test_industry_pick_by_mentions_newest_per_broker(tmp_path, monkeypatch):
    """산일전기 2026-12-03: 최신순이면 언급 2쪽인 신한 745쪽이 뽑혔다 — 증권사별 최신 편끼리 언급 쪽이 많은 순."""
    b, root, rows = setup(tmp_path, monkeypatch, [])
    add(root, rows, "industry", "2026-11-02", "신한투자증권", "병목은 남고 가격은 리셋", 160, [3, 9])
    add(root, rows, "industry", "2026-10-07", "유안타증권", "다시 살 이유", 40, range(1, 31))
    add(root, rows, "industry", "2026-08-31", "KB증권", "AI 전력망", 30, range(1, 18))
    add(root, rows, "industry", "2026-06-11", "유안타증권", "하반기 전망", 50, range(1, 34))
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    s = sources.reading_split("X", "2026-12-02", "2026-11-05")
    assert [(r["broker"], r["date"]) for r in s["industry"]][:2] == [("유안타증권", "2026-10-07"), ("KB증권", "2026-08-31")]


def test_source_list_includes_w_research(tmp_path, monkeypatch):
    """1차 자료 조사 노트 [W01]도 출처 목록에 — source_ids에 없으니 research/W01*.md 첫 제목으로."""
    monkeypatch.setattr(citations, "DATA", tmp_path)
    monkeypatch.setattr(citations, "source_ids", lambda code: {"R03": {"label": "KB증권 2026-10-13 「a」"}})
    (tmp_path / "X" / "research").mkdir(parents=True)
    (tmp_path / "X" / "research" / "W01.md").write_text("# W01 Technoprobe IR (2026-05) — 시장 규모\n\n- x\n", encoding="utf-8")
    assert citations.source_list("X", "a [R03-p2]. b [W01]. c [W09].") == [
        "R03 KB증권 2026-10-13 「a」", "W01 Technoprobe IR (2026-05) — 시장 규모"]


def test_four_digit_source_ids():
    """자료가 1,000건을 넘으면 ID가 네 자리다 — 인용·쪽 검사·문서 꼬리표 제거가 세 자리로 잘라 읽지 않는다."""
    import build_docx
    import build_pdf
    import page_images
    from citations import CITE
    assert CITE.search("[R1004-p3]").groups()[:2] == ("R1004", "3")
    assert build_docx.TAGS.sub("", "매출 증가 [R1004-p3]") == build_pdf.TAGS.sub("", "매출 증가 [R1004-p3]") == "매출 증가"
    assert page_images.pages_in("[R1004-p3]") == {"R1004-p3"}

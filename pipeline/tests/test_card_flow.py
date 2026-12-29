import style_lint as sl
import thesis_check as tc


def test_core_notes_ignores_ids_quarters_dates(tmp_path):
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "issue_map.md").write_text(
        "- [핵심] 사실: 3Q26 티빙 영업손익 -72억원, 2Q26 +60억원 [R115-p2] 2026-11-05", encoding="utf-8")
    (tmp_path / "deep" / "cards_a.md").write_text("- [핵심] 사실: 999억원 [R01-p1]", encoding="utf-8")  # 카드는 보지 않는다
    assert sl.core_notes(tmp_path, "2026년 115 티빙 11월 5일")  # 분기·출처·날짜 숫자로는 통과하지 않는다
    assert sl.core_notes(tmp_path, "티빙은 72억원 적자") == []


def test_thesis_check_plan_skips_report(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    assert any("report.md" in p for p in tc.check("X"))
    assert not any("report.md" in p for p in tc.check("X", plan=True))


def test_dart_q_noncurrent_loans_as_long_term_debt():
    import dart_q
    rows = [{"sj_div": "BS", "account_id": "ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived", "account_nm": "비유동 차입금", "thstrm_amount": "103000000000"}]
    assert dart_q.pick(rows, "lt_debt")["thstrm_amount"] == "103000000000"  # 두산테스나: 빠지면 순차입금이 1,730억원 작게 나왔다


def test_readability_gate():
    good = "\n".join(["# 회사 : 제목", "", "## 수주잔고 : 올해 처음 줄었다", "",
                      "수주잔고가 올해 처음 줄었다. 3분기 말 잔고는 4,200억원으로 한 분기 전보다 8% 적다. 새 주문이 들어오는 속도가 출하보다 느려졌다는 뜻이다.", "", "# 부록"])
    assert sl.readability(good) == []
    bad = "\n".join(["# 회사 : 제목", "", "## 기업개요 : 매출 95%가 한 고객, 비용 절반이 감가상각", "",
                     "턴키 매출은 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11억원이고 장비 3,962억원과 가동률 85%를 가정했다. 이 문단은 숫자가 너무 많다.", "", "# 부록"])
    r = " ".join(sl.readability(bad))
    assert "숫자가 몰린" in r and "'턴키'" in " ".join(sl.glossary(bad))  # 용어 풀이는 경고(glossary, 2026-12-08). 소제목 콜론 뒤 검사는 2026-12-07 폐지


def _doc(head, *paras):
    return "\n\n".join(["# 회사 : 제목", head, *paras, "# 부록"])


def test_readability_no_false_positives():
    p = "수주잔고가 올해 처음 줄었다. 새 주문이 들어오는 속도가 출하보다 느려졌다는 뜻이고 공장은 아직 바쁘게 돈다."
    assert sl.readability(_doc("## 수주잔고 : 4,200억원 아래로 처음", p)) == []  # 천 단위 쉼표는 사실 둘이 아니다
    assert sl.readability(_doc("## 밸류에이션 : PER 19배면 41,700원", p)) == []  # 밸류에이션 절은 회계 말 허용
    glossed = _doc("## 패키지 : 턴키가 들어온다", "턴키(테스트와 포장을 한 번에 맡는 방식)로 바꿨다.",
                   "턴키 매출이 늘면 패키지 라인이 차고, 웨이퍼 테스트 뒤 공정까지 같은 고객에게서 받는다는 뜻이 된다.")
    assert sl.readability(glossed) == []  # 짧은 문단에서 먼저 풀었으면 통과
    assert sl.readability(_doc("## 증설 : 새 공장이 생긴다", "capacity를 늘리는 공사가 끝나면 생산량이 늘어난다. 이 공장은 내년 상반기에 완공된다고 회사가 밝혔다.")) == []
    assert sl.readability(_doc("## 슈퍼사이클 : SUPER 사이클 진입", p)) == []


def test_readability_catches_bold_led_and_ratio():
    dense = "**요약** 매출 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13억원이 이어졌고 이 문단은 숫자가 지나치게 많아서 읽기 어렵다."
    assert any("숫자가 몰린" in x for x in sl.readability(_doc("## 실적 : 처음 줄었다", dense)))
    seven = "매출 1, 2, 3, 4, 5, 6, 7억원으로 이어진 문단이다. 숫자가 일곱 개라 조금 많지만 아홉 개는 넘지 않는다."
    plain = "숫자가 거의 없는 설명 문단이다. 회사가 무엇을 누구에게 파는지를 말로 풀어 쓴다. 그래서 읽기 쉽다고 본다."
    assert any("30% 이하" in x for x in sl.readability(_doc("## 실적 : 처음 줄었다", seven, seven, plain, plain)))


def test_pictures_required(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(sl, "DATA", tmp_path)
    for f in ("negative_claims", "stale_estimates", "core_notes"):  # 다른 모듈의 데이터 폴더를 읽는 검사는 여기서 뺀다
        monkeypatch.setattr(sl, f, lambda *a, **k: [])
    d = tmp_path / "X"
    d.mkdir()
    (d / "source_ids.json").write_text(json.dumps({"R01": {}}), encoding="utf-8")
    body = "회사는 칩을 검사해 주고 시간당 요금을 받는다. 고객은 사실상 한 곳이고 장비가 돌아야 돈이 된다."
    (d / "report.md").write_text("\n\n".join(["# X : 제목", "## 기업개요 및 매출구조 : 고객은 한 곳", body, "# 부록"]), encoding="utf-8")
    r = " ".join(sl.lint("X"))
    assert "기업개요 절에 그림이 없다" in r and "원문 캡처가 0장" in r
    (d / "report.md").write_text("\n\n".join(["# X : 제목", "## 기업개요 및 매출구조 : 고객은 한 곳", "![공정](captures/flow.png)", body, "# 부록"]), encoding="utf-8")
    r = " ".join(sl.lint("X"))
    assert "기업개요 절에 그림이 없다" not in r and "원문 캡처가 0장" not in r


def test_audit2_regressions(tmp_path, monkeypatch):
    import json
    # 모범 예시 소제목은 대구 검사에 걸리지 않는다(수주잔고의 '고'), 진짜 대구는 걸린다
    monkeypatch.setattr(sl, "DATA", tmp_path)
    for f in ("negative_claims", "stale_estimates", "core_notes"):
        monkeypatch.setattr(sl, f, lambda *a, **k: [])
    d = tmp_path / "X"
    d.mkdir()
    body = "회사는 칩을 검사해 주고 시간당 요금을 받는다. 고객은 사실상 한 곳이고 장비가 돌아야 돈이 된다."
    def heads(h):
        (d / "report.md").write_text("\n\n".join(["# X : 제목", "## 사업 모델 : 고객은 한 곳", "![a](captures/a.png)", body, h, body, "# 부록"]), encoding="utf-8")
        return [x for x in sl.lint("X") if "대구" in x or "기업개요 절에 그림" in x]
    assert heads("## 수주잔고 : 올해 처음 줄었다") == []          # '사업 모델'도 기업개요로 알아보고 그림이 있으니 통과
    assert heads("## 실적 : 매출은 늘었고, 이익은 줄었다")       # 진짜 대구
    # 논지 단계(--plan)에는 challenge.md가 없어도 반박 항목으로 막지 않는다
    monkeypatch.setattr(tc, "DATA", tmp_path)
    assert not any("challenge" in p for p in tc.check("X", plan=True))
    # 글머리표 목록으로 숫자를 나열해도 센다
    lst = "- 매출 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13억원이 차례로 이어졌고 이 목록은 숫자가 지나치게 많아서 읽기 어렵다."
    assert any("숫자가 몰린" in x for x in sl.readability("\n\n".join(["# X : 제목", "## 실적 : 처음 줄었다", lst, "# 부록"])))


def test_release_date_skips_correction(tmp_path):
    import json
    (tmp_path / "facts.json").write_text(json.dumps({"filings": [
        {"date": "20261116", "title": "[기재정정]연결재무제표기준영업(잠정)실적(공정공시)"},
        {"date": "20261029", "title": "연결재무제표기준영업(잠정)실적(공정공시)"}]}, ensure_ascii=False), encoding="utf-8")
    assert sl.release_date(tmp_path, "20261116") == ("20261029", True)  # 정정 공시는 발표일이 아니다(삼성SDI)


def test_other_company_dash_title():
    import sources
    r = {"title": "[2차전지] 포스코퓨처엠 - LFP 전환 라인 투어: 만반의 준비", "pages": [2, 5], "n_pages": 12}
    assert sources.other_company(r, "삼성SDI")                       # 다른 회사 리포트에 삼성SDI가 스친 것
    own = {"title": "[2차전지] 삼성SDI - 본업 흑자를 확인할 3분기", "pages": [1, 2, 3, 4, 5], "n_pages": 6}
    assert not sources.other_company(own, "삼성SDI")


def test_same_story_groups_near_duplicate_news():
    import sources
    items = [{"date": "2026-12-03", "title": "삼성SDI, 美서 LFP ESS 첫 출하"},
             {"date": "2026-12-02", "title": "삼성SDI 美서 LFP ESS 첫 출하…북미 공략"},
             {"date": "2026-12-03", "title": "헝가리 환경 벌금 상향"}]
    reps = sources.same_story(items)
    assert sorted(r["n"] for r in reps) == [1, 2]


def test_join_body_and_unseen_citations(tmp_path, monkeypatch):
    import style_lint
    monkeypatch.setattr(style_lint, "DATA", tmp_path)
    (tmp_path / "Z" / "body").mkdir(parents=True)
    (tmp_path / "Z" / "body" / "02_b.md").write_text("## 둘 [R02-p3]", encoding="utf-8")
    (tmp_path / "Z" / "body" / "01_a.md").write_text("# 하나 [R01-p1]\n", encoding="utf-8")
    (tmp_path / "Z" / "pages").mkdir()
    (tmp_path / "Z" / "pages" / "R01-p1.png").write_bytes(b"")
    assert style_lint.join_body("Z") == 2
    md = (tmp_path / "Z" / "report.md").read_text(encoding="utf-8")
    assert md.index("하나") < md.index("둘")
    w = style_lint.unseen_citations(tmp_path / "Z", md)
    assert len(w) == 1 and "R02-p3" in w[0] and "R01-p1" not in w[0]


def test_review_fixes_20261203(tmp_path, monkeypatch):
    import fitz
    import pytest
    import research
    import sources
    import style_lint
    # 반대 사건은 묶지 않는다(회사 이름을 빼고 비교)
    opp = [{"date": "2026-12-03", "title": "삼성SDI, 헝가리 공장 가동 중단"},
           {"date": "2026-12-02", "title": "삼성SDI, 헝가리 공장 증설 발표"}]
    assert len(sources.same_story(opp, "삼성SDI")) == 2
    # 범위 인용 'R12-p1~3'은 쪽마다 본다
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "R12-p1.png").write_bytes(b"")
    w = style_lint.unseen_citations(tmp_path, "본문 [R12-p1~3]")
    assert "R12-p2" in w[0] and "R12-p3" in w[0]
    # body/ 번호 중복은 막는다
    monkeypatch.setattr(style_lint, "DATA", tmp_path)
    (tmp_path / "Z" / "body").mkdir(parents=True)
    for f in ("04_수주.md", "04_수주잔고.md"):
        (tmp_path / "Z" / "body" / f).write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        style_lint.join_body("Z")
    # 같은 날 전체 판이 있으면 요약본 경고 없음, 깨진 PDF는 멈추지 않음
    one, full, bad = tmp_path / "a.pdf", tmp_path / "b.pdf", tmp_path / "c.pdf"
    d = fitz.open(); d.new_page(); d.save(one)
    d = fitz.open(); [d.new_page() for _ in range(8)]; d.save(full)
    bad.write_bytes(full.read_bytes()[:60])  # 받다 만 PDF
    ir = [{"date": "2026-11-01", "title": "3Q", "file": str(one)}, {"date": "2026-11-01", "title": "3Q 전체", "file": str(full)},
          {"date": "2026-08-01", "title": "2Q", "file": str(bad)}]
    out = research.ir_gap(ir, "2026-12-03")
    assert not any("3Q" in o for o in out) and any("열리지 않음" in o for o in out)


def test_industry_pages_keeps_company_section_at_back(tmp_path):
    import fitz
    import sources
    d = fitz.open()
    texts = ["목차 LG에너지솔루션(373220) 삼성SDI(006400) 에코프로비엠(247540)"] + [f"산업 이야기 {i} 삼성SDI" for i in range(30)] \
        + ["삼성SDI(006400): 수주 확보 BUY", "실적 추정 표", "재무제표", "에코프로비엠(247540): 다음 종목 BUY"]
    for t in texts:
        d.new_page().insert_text((50, 50), t, fontname="korea")
    f = tmp_path / "ind.pdf"
    d.save(f)
    p = sources.industry_pages(f, "삼성SDI", "006400", cap=12)
    assert {32, 33, 34} <= set(p) and 35 not in p and len(p) <= 12   # 뒤쪽 종목 절 3쪽이 상한 안에 들어온다


def test_industry_pages_section_ends_at_other_code_formats(tmp_path):
    """우리 종목 절은 다른 종목 머리(코드 표기 [코드]·(코드) 날짜·(코드.KS))에서 끝난다 — 표기를 못 알아보면 남의 재무표까지 붙는다."""
    import fitz
    import sources
    texts = ["CJ ENM (035760.KQ) 목표주가", "재무상태표",
             "하이브 [352820] _ 매수 목표주가", "재무상태표",
             "에스피지 (058610) 2026.08.19 고객사", "재무상태표",
             "하이브(352820.KS) Buy", "재무상태표"]
    d = fitz.open()
    for t in texts:
        d.new_page().insert_text((50, 50), t, fontname="korea")
    f = tmp_path / "ind.pdf"
    d.save(f)
    assert sources.industry_pages(f, "CJ ENM", "035760") == [1, 2]


def test_industry_pages_mention_regex_skips_longer_names(tmp_path):
    import fitz
    import re
    import sources
    texts = ["삼현철강 삼현철강 삼현철강 삼현철강", "삼현 모터 삼현"]
    d = fitz.open()
    for t in texts:
        d.new_page().insert_text((50, 50), t, fontname="korea")
    f = tmp_path / "ind.pdf"
    d.save(f)
    assert sources.industry_pages(f, "삼현", "437730", pat=re.compile("삼현(?!철강)")) == [2]


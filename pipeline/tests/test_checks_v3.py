"""피엠티(147760) 시험 개선(2026-12-07): 숫자 충돌 수식어, 지난 날짜를 미래처럼, 필수 항목 4개, Word 꼬리표·표 폭·로고."""
import json

import build_docx as B
import coverage as C
from style_lint import number_conflicts, past_as_future


# 3. 숫자 충돌: 같은 문장 안 수식어로 다른 항목을 구분
def test_conflict_band_low_is_not_current():
    md = ("현재 PBR 1.05배로 밴드 중간이다.\n\n최근 61개월 PBR 밴드는 0.74배~8.52배다.\n\n"
          "피어(국내 상장사 세 곳)의 PBR 중위값은 3.39배다.")
    assert number_conflicts(md, ["PBR"]) == []


def test_conflict_net_debt_is_not_debt():
    md = "9월 말 차입금 378.5억원이 남았다.\n\n현금을 빼면 순차입금 29.0억원이다."
    assert number_conflicts(md, ["차입금", "순차입금"]) == []


def test_conflict_same_modifier_still_flags():
    md = "PBR 밴드 하단은 0.74배다.\n\n다른 곳에서는 PBR 밴드 하단을 0.81배로 썼다."
    assert len(number_conflicts(md, ["PBR"])) == 1


# 2②. 날짜만 있는 [핵심] 줄(회사 계획)도 본문 반영을 본다
def test_core_note_plan_date_only(tmp_path):
    from style_lint import core_notes
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "issue_map.md").write_text(
        "- [핵심] 사실(회사 발표): 2027년 2월 후공정 신공장 착공 [news 2026-11-30]\n", encoding="utf-8")
    assert core_notes(tmp_path, "완공 시점은 공시되지 않았다.")
    assert core_notes(tmp_path, "회사는 2027년 2월 신공장을 착공할 계획이다.") == []
    assert core_notes(tmp_path, "신공장은 2027.02 착공 예정이다.") == []


# 추가 3. 회사 발표가 있는 주제를 '공시되지 않았다'로 쓰거나, 회사 발표 일정·숫자를 본문에서 뺀 것
IMAP = ("#### [K8] 회사가 밝힌 계획 : 신공장\n"
        "- 사실(회사 발표, 한국경제 2026-11-30 보도): 2027년 2월 후공정 생산라인 확충 착공, 투자 370억원 [news 한국경제 2026-11-30]\n"
        "- 사실(회사 발표, 2026-11-30): 2027년 CIS·RF 프로브카드 개발 [제외: 매출 숫자 없음 — 부록 질문으로]\n")


def _cc(tmp_path, md):
    from style_lint import company_claims
    (tmp_path / "deep").mkdir(exist_ok=True)
    (tmp_path / "deep" / "issue_map.md").write_text(IMAP, encoding="utf-8")
    return company_claims(tmp_path, md)


def test_company_claim_denied_as_undisclosed(tmp_path):
    md = "회사는 2027년 2월 신공장 착공 계획을 밝혔다(대표 인터뷰, 한국경제 2026-11-30).\n\n완공 시점은 공시되지 않아 증설분 매출은 2028년부터 넣었다.\n"
    out = _cc(tmp_path, md)
    assert len(out) == 1 and "공시되지 않" in out[0]


def test_company_claim_example_follows_section(tmp_path):
    # 앞 4절은 꼬리표 없이 '회사는 ~라고 밝혔다', 실적 이하 절은 '(매체, 날짜)' — writing_rules 7절
    deny = "완공 시점은 공시되지 않아 증설분 매출은 2028년부터 넣었다.\n"
    denied = lambda md: [o for o in _cc(tmp_path, md) if "공시되지 않" in o]  # noqa: E731
    front = denied("## 기업개요\n\n" + deny + "\n## 실적 추이 및 전망\n\n2026년 매출은 늘었다.\n")
    assert len(front) == 1 and "밝혔다" in front[0] and "(매체, 날짜)" not in front[0]
    back = denied("## 기업개요\n\n동사는 부품을 만든다.\n\n## 리스크\n\n" + deny)
    assert len(back) == 1 and "(매체, 날짜)" in back[0]


def test_company_claim_missing_from_body(tmp_path):
    md = "## 리스크\n\n| 2027-02 ~ 2027-03 | 국민은행 시설자금 45억원 만기 | 연장 | 상환하면 증설 자금이 줄어 증설 일정 지연 |\n"
    out = _cc(tmp_path, md)  # 날짜는 나오지만 계획과 상관없는 줄이다
    assert len(out) == 1 and "회사 발표" in out[0]


def test_company_claim_written_ok(tmp_path):
    md = ("회사는 2027년 2월 후공정 라인을 착공할 계획이다(대표 인터뷰, 한국경제 2026-11-30). 회사 일정대로라면 9월 말 건축 집행 0%는 지연이 아니다.\n\n"
          "| 날짜 | 이벤트 | 확인할 것 | 기본 가정 | 다르게 나오면 |\n|---|---|---|---|---|\n| 2027-02 | 신공장 착공(회사 목표) | 착공 공시 | 착공 | 증설 지연 |\n"
          "\n회사가 밝힌 착공 계획과 달리 완공 시점은 공시되지 않았다.\n")
    assert _cc(tmp_path, md) == []


# 4. 기준일 이전 날짜를 미래 표현과 함께 쓴 본문 문장
def test_past_date_with_future_word_warns():
    md = "## 리스크\n\n국민은행 차입 45억원은 2026년 10월 12일 만기가 도래할 예정이다.\n"
    w = past_as_future(md, "2026-12-07")
    assert len(w) == 1 and "2026년 10월 12일" in w[0]


def test_past_range_in_past_tense_ok():
    md = "2026년 1월부터 9월까지 누적 매출은 477억원이었다.\n\n2026년 6월 29일 유상증자로 376억원을 조달했다."
    assert past_as_future(md, "2026-12-07") == []
    assert past_as_future("2025년 132,667백만원 매출이 예정된다.", "2026-12-07") == []  # 연도 뒤 금액은 날짜가 아니다


def test_range_reaching_future_ok_and_future_date_ok():
    md = ("프로텍 차입 180억원은 2026년 10월 12일부터 2027년 7월 23일까지 나눠 갚는다.\n\n"
          "2027년 2월 착공 예정이다.\n\n| 2026년 10월 만기 예정 | 표 |\n")
    assert past_as_future(md, "2026-12-07") == []


# 2. 필수 항목: 제품별 매출 금액·증감, 주주 구성, 연혁, 회사 계획
def _cov(tmp_path, monkeypatch, md):
    monkeypatch.setattr(C, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    (tmp_path / "X" / "report.md").write_text(md, encoding="utf-8")
    return dict(C.check("X"))


NEW = ["제품(부문)별 매출 금액·증감", "주주 구성", "연혁", "향후 계획(회사가 밝힌 증설·신사업 일정)"]


def test_new_items_missing(tmp_path, monkeypatch):
    r = _cov(tmp_path, monkeypatch, "## 기업개요\n\n낸드용이 매출의 85.1%다.\n")
    assert all(r[n] == "빠짐" for n in NEW)


def test_new_items_present(tmp_path, monkeypatch):
    md = ("2004년 5월 설립됐고 2016년 12월 코스닥에 상장했다.\n\n"
          "낸드용 매출은 2025년 118억원으로 56.4% 늘었고, DRAM용 매출은 125억원으로 19.9% 줄었다.\n\n"
          "주주 구성은 프로텍 49.00%, 우리사주 1.20%, 소액주주 35.44%다.\n\n"
          "회사는 신공장을 2027년 2월 착공할 계획이다.\n")
    r = _cov(tmp_path, monkeypatch, md)
    assert all(r[n] == "있음" for n in NEW), r


# 5. Word: 본문 출처 꼬리표 숨김, 자료 줄 유지, 긴 글 열 폭, 깨진 로고 생략
def _build(tmp_path, monkeypatch, md, logo=None):
    monkeypatch.setattr(B, "DATA", tmp_path)
    monkeypatch.setattr(B, "OUT", tmp_path / "out")
    d = tmp_path / "X"
    d.mkdir()
    (d / "meta.json").write_text(json.dumps({"name": "가나", "code": "000001"}), encoding="utf-8")
    (d / "report.md").write_text(md, encoding="utf-8")
    if logo is not None:
        (d / "logo.png").write_bytes(logo)
    from docx import Document
    return Document(B.build("X"))


def test_word_hides_citation_tags(tmp_path, monkeypatch):
    md = ("# 가나 : 제목\n\n## 기업개요\n\n매출은 100억원이다 [R911-p3]. 고객은 삼성이다 [D20][W01-p14].\n\n"
          "- 목록도 숨긴다 [S02]\n\n| 항목 | 값 |\n|---|---|\n| 매출 [D20] | 100 |\n\n자료: DART [D20]\n")
    doc = _build(tmp_path, monkeypatch, md)
    body = "\n".join(p.text for p in doc.paragraphs if not p.text.startswith(("자료", "출처", "- ")))
    cells = " ".join(c.text for t in doc.tables for r in t.rows for c in r.cells)
    for tag in ("R911", "D20", "W01", "S02"):
        assert tag not in body.split("출처 목록")[0] and tag not in cells
    assert "매출은 100억원이다." in body
    assert any(p.text.startswith("자료: DART") for p in doc.paragraphs)


def test_word_long_text_column_wider(tmp_path, monkeypatch):
    long = "9세대 V-낸드 퀄 이후 믹스·ASP 상승, 4Q26 판가 인상, 원재료 공급처 다변화로 2026년 매출 회복"
    md = ("# 가나 : 제목\n\n## 부록\n\n| 증권사 | 날짜 | 목표가 | 2026E 매출 | 2027E 매출 | 어조 | 핵심 논리 |\n"
          "|---|---|---|---|---|---|---|\n"
          f"| 메리츠증권 | 2026-09-23 | 없음 | 625 | 885 | 신규 | {long} |\n")
    doc = _build(tmp_path, monkeypatch, md)
    t = doc.tables[-1]
    w = [t.rows[1].cells[j].width for j in range(7)]
    assert w[6] > 2 * w[3] and w[3] > 0


def test_word_broken_logo_skipped(tmp_path, monkeypatch):
    doc = _build(tmp_path, monkeypatch, "# 가나 : 제목\n\n## 기업개요\n\n본문.\n", logo=b"not an image")
    assert any(p.text == "기업개요" for p in doc.paragraphs)

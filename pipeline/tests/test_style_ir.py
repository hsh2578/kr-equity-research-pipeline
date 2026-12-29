"""IR협의회 문체 검사(2026-12-07 피엠티 블라인드 비교): 결론형 명사구 소제목·측주·문장당 숫자·'우리는' 상한."""
import style_lint as sl

P = "동사는 낸드용 카드를 삼성전자에 납품한다. 공급이 재개되면서 매출이 회복되는 흐름이다."


def _md(*parts):
    return "\n\n".join(["# 회사 : 제목", *parts, "# 부록"])


def test_sidenote_required_per_subsection():
    md = _md("## 투자포인트",
             "### 점유율 회복이 이끄는 매출 성장", "> 측주: 낸드 점유율 회복", "> 측주: 2027년 물량 증가 전망", P,
             "### 수율 개선이 결정할 수익성 회복", P)
    r = sl.sidenotes(md)
    assert len(r) == 1 and "수율 개선이 결정할" in r[0]


def test_sidenote_section_without_subsections():
    assert any("실적 추이" in x for x in sl.sidenotes(_md("## 실적 추이 및 전망", P)))
    assert any("Valuation" in x for x in sl.sidenotes(_md("## Valuation", P)))
    ok = _md("## 실적 추이 및 전망", "> 측주: 2027F 매출액 +47% 전망", P,
             "## Valuation", "", "> 측주: PBR 밴드 하단에 위치", P)  # 소제목과 측주 사이 빈 줄은 괜찮다
    assert sl.sidenotes(ok) == []


def test_sidenote_not_required_elsewhere():
    assert sl.sidenotes(_md("## 기업개요", P, "## 산업현황", P, "## 리스크", P)) == []


def test_sidenote_line_count():
    five = ["> 측주: 항목 하나"] * 5
    assert any("4줄" in x for x in sl.sidenotes(_md("## 투자포인트", "### 수주 확대", *five, P)))
    four = ["> 측주: 항목 하나"] * 4
    assert sl.sidenotes(_md("## 투자포인트", "### 수주 확대", *four, P)) == []
    assert any("빈 측주" in x for x in sl.sidenotes(_md("## 투자포인트", "### 수주 확대", "> 측주:", P)))


def test_heading_is_noun_phrase():
    r = sl.headings(_md("## 투자포인트", "### 수율이 올라갔다", P, "### 수율 개선이 결정할 수익성 회복", P,
                        "## 향후 확인 사항", P))
    assert len(r) == 1 and "수율이 올라갔다" in r[0]
    assert sl.headings(_md("## 실적 : 2027F 매출액 901억원(+47.4%)", P)) == []  # 숫자 넣은 명사구는 된다


def test_colon_heading_rules_removed():
    long_head = "## 기업개요 : 매출 95%가 한 고객이고 비용 절반이 감가상각, 이익률은 낮은 상태"
    r = " ".join(sl.readability(_md(long_head, P)))
    assert "콜론 뒤" not in r and "사실 둘" not in r and "회계 말" not in r and "소제목 숫자" not in r


def test_dense_sentences_warning():
    dense = "매출 1,234억원, 영업이익 123억원, 순이익 99억원, EPS 1,500원을 기록했다."
    assert sl.dense_sentences(_md("## 실적 추이 및 전망", "\n".join([dense] * 2), P)) == []  # 실적 절은 금액(+YoY) 병기가 정상
    md = _md("## 투자포인트", "\n".join([dense] * 2), P)
    assert any("숫자 4개 이상" in x for x in sl.dense_sentences(md))
    assert sl.dense_sentences(_md("## 실적 추이 및 전망", P, P, P)) == []


def test_we_sentences_warning():
    we = "우리는 수율 개선이 이익률을 끌어올릴 것으로 판단한다."
    assert any("'우리는'" in x for x in sl.we_sentences(_md("## Valuation", " ".join([we] * 4))))
    assert sl.we_sentences(_md("## Valuation", " ".join([we] * 3))) == []


def test_lint_runs_ir_checks(tmp_path, monkeypatch):
    monkeypatch.setattr(sl, "DATA", tmp_path)
    for f in ("negative_claims", "stale_estimates", "core_notes"):
        monkeypatch.setattr(sl, f, lambda *a, **k: [])
    d = tmp_path / "X"
    d.mkdir()
    (d / "report.md").write_text(_md("## 투자포인트", "### 수율이 올라갔다", P), encoding="utf-8")
    r = " ".join(sl.lint("X"))
    assert "측주" in r and "명사구" in r


def test_docx_sidenote_not_merged(tmp_path, monkeypatch):
    import json
    import build_docx
    import citations
    from docx import Document
    monkeypatch.setattr(build_docx, "DATA", tmp_path)
    monkeypatch.setattr(build_docx, "OUT", tmp_path / "out")
    monkeypatch.setattr(citations, "source_list", lambda code, md: [])
    d = tmp_path / "X"
    d.mkdir()
    (d / "meta.json").write_text(json.dumps({"name": "회사", "code": "X"}), encoding="utf-8")
    (d / "report.md").write_text(_md("## 투자포인트", "### 수주 확대", "> 측주: 삼성 낸드 비중 85%", P), encoding="utf-8")
    texts = [p.text for p in Document(str(build_docx.build("X"))).paragraphs]
    assert not any("측주:" in t or t.startswith(">") for t in texts)
    assert "삼성 낸드 비중 85%" in texts and P in texts  # 측주는 본문 문단과 따로 선다


def test_voice_fails_on_first_person_mix():
    we = "우리 추정 영업이익은 32억원으로 증권사보다 낮은 수준이라고 판단한다."
    assert sl.voice(_md("## 실적", " ".join([we] * 4)))
    assert sl.voice(_md("## 실적", "당사는 이렇게 본다고 길게 설명하는 문장이다. " + we))
    assert sl.voice(_md("## 실적", "자체 추정 영업이익은 32억원으로 증권사보다 낮은 수준으로 판단된다.")) == []


def test_multiple_forms_mixed_rounding():
    N = {'pbr@2026-12-07': {'v': 1.05}}
    assert sl.multiple_forms('현재 PBR 1.05배다. 동사 PBR은 1.1배로 낮다.', N)
    assert sl.multiple_forms('현재 PBR 1.05배다. 동사 PBR 1.05배.', N) == []


def test_review_fixes_20261207():
    from research import image_specs
    t = '### A.' + chr(10) + '- [R12] 하나 · 읽을 쪽 R12:3-7,9' + chr(10) + '### B'
    assert image_specs(t) == ['R12:3-7,9']
    assert not sl.DATE.search('2026년 4분기 가동 예정이다')
    body = '자체 추정 영업이익은 32억원으로 증권사보다 낮은 수준으로 판단된다. 계약 당사자는 삼성전자 한 곳뿐인 구조로 확인된다. 우리 추정은 보수적인 수준으로 판단된다.'
    assert not any('섞어' in x for x in sl.voice(_md('## 실적', body)))

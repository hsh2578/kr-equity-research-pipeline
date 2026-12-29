"""2026-12-09 두산테스나 최종 심사(review_final_chief.md) 레이아웃·숫자 지적."""
import facts_calc


def _N(**kv):
    return {k: {"v": v, "unit": "억원", "src": "x"} for k, v in kv.items()}


def test_forecast_opm_from_op_rev_not_double_rounded():
    """M5: opm.2023A가 17.95(둘째 자리 저장)로 들어가 표에서 18.0, 부록은 17.9였다 — 영업이익 ÷ 매출로 한 번만 반올림."""
    N = _N(**{"rev.2023A": 3386.52, "op.2023A": 607.79, "rev.2024A": 3731.18, "op.2024A": 379.23, "rev.2025A": 3038.74, "op.2025A": -9.41,
              "rev.2026F": 3200.0, "op.2026F": 270.0, "ni.2023A": 490.77, "ni.2024A": 367.81, "ni_ctrl.2024A": 367.81, "ni.2025A": 15.1,
              "ni_ctrl.2026F": 446.0})
    N["opm.2023A"] = {"v": 17.95, "unit": "%", "src": "x"}
    t = facts_calc.forecast_table(N)
    opm = next(r for r in t.splitlines() if r.startswith("| 영업이익률"))
    assert "| 17.9 |" in opm
    ni_g = [r for r in t.splitlines() if r.startswith("| 증감률")][2]   # 지배순이익 증감률: ni_ctrl이 빈 해는 ni로(값 행과 같은 규칙)
    c = [x.strip() for x in ni_g.split("|")]
    assert c[3] == "-25.1" and c[5] == "+2,853.6"   # 천 단위 쉼표(2026-12-09 재심사)


def test_zero_has_no_sign():
    """브리지 표 '-0'·민감도 '+0'(최종 심사 14·24쪽)."""
    assert facts_calc._num(-0.3, fmt="{:+,.0f}") == "0"
    assert facts_calc._num(0.2, fmt="{:+,.0f}") == "0"
    assert facts_calc._num(-0.04, 1) == "0.0"
    assert facts_calc._num(-3.6, fmt="{:+,.0f}") == "-4"


def test_reader_source_list_hides_ids_and_keeps_full_title(tmp_path, monkeypatch):
    """출처 목록에 내부 ID(D05, R103)가 보이고 제목이 40자에서 잘렸다(최종 심사 28쪽) — 독자용 목록은 ID 없이 전체 제목."""
    import json
    import citations
    monkeypatch.setattr(citations, "DATA", tmp_path)
    rep = tmp_path / "reports" / "가나"
    rep.mkdir(parents=True)
    f1 = rep / "a.pdf"
    f1.write_bytes(b"")
    long_t = "[가나/매수] 최악은 지나 4Q26부터 실적 호전, LPU와 ADAS 견인"
    (rep / "index.json").write_text(json.dumps([{"file": str(f1), "broker": "BNK투자증권", "date": "2026-11-16", "title": long_t},
                                                {"file": str(rep / "b.pdf"), "broker": "메리츠증권", "date": "2026-10-12",
                                                 "title": "가나(131970) 제품 확장 초입 가나(131970) 제품 확장 초입 제품 확장 초입"}], ensure_ascii=False), encoding="utf-8")
    d = tmp_path / "X"
    d.mkdir()
    ids = {"R21": {"file": str(f1), "label": "BNK투자증권 2026-11-16 「" + long_t[:40] + "」"},
           "R20": {"file": str(rep / "b.pdf"), "label": "메리츠증권 2026-10-12 「가나」"},
           "D05": {"file": str(d / "doc_cache" / "20230321001018.html"), "label": "DART 정기보고서 20230321"},
           "D20": {"file": str(d / "doc_cache" / "20261113001307.html"), "label": "DART 정기보고서 20261113"}}
    monkeypatch.setattr(citations, "source_ids", lambda code: ids)
    out = citations.reader_list("X", "가 [R21-p1] 나 [R20-p3] 다 [D05] 라 [D20]", "가나")
    txt = "\n".join(out)
    assert not any(k in txt for k in ("R21", "R20", "D05", "D20"))
    assert f"BNK투자증권, 2026-11-16, 「{long_t}」" in out
    assert "메리츠증권, 2026-10-12, 「가나(131970) 제품 확장 초입」" in out
    assert "가나, 2022년 사업보고서(2023-03-21 공시), DART" in out and "가나, 2026년 3분기보고서(2026-11-13 공시), DART" in out


def test_reader_list_drops_own_calculation_notes(tmp_path, monkeypatch):
    """주 애널리스트 계산 메모(W92)는 출처 목록에서 빼고, 조사 노트는 발행처를 앞에 붙인다."""
    import citations
    monkeypatch.setattr(citations, "DATA", tmp_path)
    monkeypatch.setattr(citations, "source_ids", lambda code: {})
    r = tmp_path / "X" / "research"
    r.mkdir(parents=True)
    (r / "W09.md").write_text("# W09 한국카본 수주잔고\n- 발행처: 한국카본(DART) · 날짜: 2026-11-13 · URL: https://a\n", encoding="utf-8")
    (r / "W92.md").write_text("# W92 추정의 계산 근거 (주 애널리스트, 2026-12-19)\n- 출처: x\n", encoding="utf-8")
    assert citations.reader_list("X", "a [W09] b [W92]", "가나") == ["한국카본(DART), 한국카본 수주잔고"]


def _pdf_body(lines, tmp_path, monkeypatch):
    import build_pdf as P
    monkeypatch.setattr(P, "DATA", tmp_path)
    (tmp_path / "X").mkdir(exist_ok=True)
    return P.body_html(lines, P.Ctx("X", {"name": "가나"}))


def test_capture_figures_are_numbered_with_own_charts(tmp_path, monkeypatch):
    """캡처 그림 5개에 '도표 N' 번호가 없어 직접 그린 도표와 번호 체계가 갈렸다(최종 심사 3·6·8·9·15쪽)."""
    h = _pdf_body(["![가 도표](charts/a.png)", "자료: 자체", "", "![나 캡처](captures/b.png)", "자료: 한화"], tmp_path, monkeypatch)
    assert "도표 1. 가 도표" in h and "도표 2. 나 캡처" in h


def test_figure_source_line_stays_with_figure(tmp_path, monkeypatch):
    """도표 2의 '자료:' 줄이 다음 쪽 맨 위로 홀로 넘어갔다(최종 심사 4→5쪽) — 그림과 자료 줄을 한 덩어리(.fig, break-inside: avoid)로."""
    h = _pdf_body(["![가](charts/a.png)", "", "자료: 자체 추정"], tmp_path, monkeypatch)
    assert "자료: 자체 추정" in h and '</div><p class="src">자료' not in h


def test_numbered_lines_become_list(tmp_path, monkeypatch):
    """'확인이 필요한 질문' 7개가 한 문단에 '1. … 2. …'로 붙었다(최종 심사 27~28쪽)."""
    h = _pdf_body(["1. 첫 질문인가?", "2. 둘째 질문인가?"], tmp_path, monkeypatch)
    assert "<ol>" in h and h.count("<li>") == 2


def test_notice_and_appendix_layout():
    """고지 세 줄이 혼자 한 쪽(최종 심사 29쪽), 부록 머리가 본문 절 띠와 다른 검은 알약(20쪽)."""
    import build_pdf as P
    css = P.css()
    notice = css.split(".notice {")[1].split("}")[0]
    assert "break-before: page" not in notice and "padding-top: 140mm" not in notice
    assert "#222" not in css.split(".appx .atitle {")[1].split("}")[0]


def test_cover_has_forecast_panel(tmp_path, monkeypatch):
    """표지 아래 약 35%가 비었다 — IR협의회처럼 요약 재무·밸류 표를 넣는다(numbers.json 값)."""
    import json
    import build_pdf as P
    monkeypatch.setattr(P, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    N = {}
    for y, a in (("2024", "A"), ("2025", "A"), ("2026", "F"), ("2027", "F")):
        N[f"rev.{y}{a}"] = {"v": 1000.0, "unit": "억원", "src": "x"}
        N[f"op.{y}{a}"] = {"v": 100.0, "unit": "억원", "src": "x"}
    (d / "numbers.json").write_text(json.dumps(N), encoding="utf-8")
    h = P.cover_html("X", {"name": "가나", "code": "000001"}, "가나 : 제목", ["하나"], "2026-12-08")
    assert "Forecast" in h and "2027F" in h and "매출액(억원)" in h


def test_broker_logic_table_drops_tone_and_memo(tmp_path, monkeypatch):
    """부록 증권사 표: '어조' 열이 4~5줄로 접혔고, 통계 줄·쟁점 격자 메모가 본문 표와 겹쳤다(최종 심사 25쪽) — 표 하나만."""
    import pandas as pd
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    pd.DataFrame({"src": ["x"], "rev": [1.0], "op": [1.0], "opm": [100.0]}, index=pd.Index(["2026Q3"], name="q")).to_csv(d / "quarterly.csv")
    (d / "broker_views.md").write_text("| 증권사 | 날짜 | 의견 | 목표가(원) | 2027E 영업이익 | 어조 | 핵심 논리 |\n|---|---|---|---|---|---|---|\n"
                                       "| 가증권 | 2026-11-30 | Buy | 100,000 | 1,077 | 하향: 길다 | LPU 턴키 |\n\n목표가 5곳: 최저 · 중간값\n\n쟁점 격자\n| a | b |\n|---|---|\n| 1 | 2 |",
                                       encoding="utf-8")
    t = facts_calc.tables("X")["brokers_logic"]
    assert "어조" not in t and "핵심 논리" in t and "LPU 턴키" in t and "쟁점" not in t and "목표가 5곳" not in t and "1,077" not in t


def test_bold_line_before_table_becomes_numbered_title():
    """2026-12-09 재심사: 제목 없이 시작하던 표(브리지·증권사 추정) — 표 바로 위 굵은 줄은 그림과 같은 번호 체계의 표 제목."""
    import build_pdf as P
    c = P.Ctx("X", {"name": "가나"})
    h = P.body_html(["## 실적", "", "**영업이익 브리지**", "| a | b |", "|---|---|", "| 1 | 2 |", "", "자료: 자체 추정", "",
                     "**굵은 단락 머리**", "글."], c)
    assert '<div class="tb"><div class="ftitle">도표 1. 영업이익 브리지</div><table' in h and c.fig == 1
    assert '<p class="bh">굵은 단락 머리</p>' in h and '<p class="bh">영업이익 브리지' not in h


def test_model_tables_split(tmp_path, monkeypatch):
    """분기 손익(model_pl)은 실적 절, 현금 경로(model_cash)는 부록 — 머리는 본문 표기(4Q26F)."""
    import json
    import facts_calc
    import pandas as pd
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    b = tmp_path / "X"
    b.mkdir()
    pd.DataFrame({"rev": [1.0], "op": [0.1], "opm": [10.0], "src": ["DART"]}, index=["2026Q3"]).to_csv(b / "quarterly.csv")
    (b / "model_plan.json").write_text("{}", encoding="utf-8")
    q = [{"q": "2026Q4", "rev": 10, "op": 2, "opm": 20, "ni_ctrl": 1.5, "da": 4, "cash": 5, "borrow": 0, "cash_pre": 5},
         {"q": "2027Q1", "rev": 11, "op": 2, "opm": 18, "ni_ctrl": 1.5, "da": 4, "cash": 3, "borrow": 2, "cash_pre": 1}]
    (b / "model.json").write_text(json.dumps({"quarters": q, "cost": {}}), encoding="utf-8")
    T = facts_calc.tables("X")
    assert T["model_pl"].splitlines()[0] == "| (억원) | 4Q26F | 1Q27F |"
    assert "| 감가상각 | 4 | 4 |" in T["model_pl"] and "현금" not in T["model_pl"]
    assert "| 추가 차입 잔액 | 0 | 2 |" in T["model_cash"] and "영업이익" not in T["model_cash"]


def test_titled_table_is_not_a_prose_paragraph():
    import style_lint
    tbl = "**증권사별 추정**\n| a | b |\n|---|---|\n" + "\n".join(f"| {i},000억원 | {i}0% |" for i in range(1, 9))
    md = "# 제목\n\n" + tbl + "\n\n" + "\n\n".join("가동률이 오르면 이익이 남는 구조라는 점을 풀어 쓴 서술 문단이다. " * 3 for _ in range(5))
    assert not [m for m in style_lint.readability(md) if "숫자가 몰린 문단" in m]

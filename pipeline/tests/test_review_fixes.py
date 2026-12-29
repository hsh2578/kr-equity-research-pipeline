"""2026-12-03 시니어 리뷰 반영: 구성 관문(요약 판정·증권사 시각 길이·문단 길이·부록 크기)."""
import style_lint as sl

GOOD = """# 회사 : 수주는 최대
회사는 변압기를 판다. 현재가는 2027년 이익 1,000억원을 반영하고 우리 기본보다 높다. 2월 4분기 실적에서 선적이 확인되면 판단이 바뀐다.

## 증권사 시각 : 목표가는 내렸다

| 증권사 | 목표가 |
|---|---|
| A | 1 |

목표가 범위는 좁다.

# 부록

| 표 | 값 |
|---|---|
| a | 1 |

설명 한 줄.
"""


def test_layout_passes_good():
    assert sl.layout(GOOD) == []


def test_layout_blocks_each_problem():
    bad = GOOD.replace("현재가는 2027년 이익 1,000억원을 반영하고 우리 기본보다 높다. 2월 4분기 실적에서 선적이 확인되면 판단이 바뀐다.", "좋은 회사다.")
    bad = bad.replace("목표가 범위는 좁다.", "가" * 460 + "\n\n" + "나" * 200)
    bad = bad.replace("설명 한 줄.", "다" * 2000)
    assert not any("긴 문단" in x for x in sl.layout(bad))   # 길이는 막지 않고 경고만(2026-12-19)
    r = " ".join(sl.layout(bad) + sl.length(bad) + sl.summary_verdict(bad))   # 요약 판정·확인 시점은 경고(summary_verdict, 2026-12-08)
    for w in ("판정 문장", "확인 시점", "증권사 시각 절", "긴 문단", "부록 서술"):
        assert w in r, w


def test_layout_ignores_citation_tags_in_length():
    p = "가" * 440 + "[R03-p12][R04-p1-3]"
    assert not any("긴 문단" in x for x in sl.length(GOOD.replace("목표가 범위는 좁다.", p)))


def test_lost_logic_needs_one_line_each(tmp_path, monkeypatch):
    import thesis_check as tc
    monkeypatch.setattr(tc, "DATA", tmp_path)
    (tmp_path / "X" / "deep").mkdir(parents=True)
    (tmp_path / "X" / "deep" / "skim_1.md").write_text("## 4. 사라진 논리\n\n- 2분기 흑자: 관세 환급\n- 배수 36배\n\n## 5. 다음\n- x\n", encoding="utf-8")
    (tmp_path / "X" / "thesis.md").write_text("## 사라진 논리\n- 2분기 흑자: 깨짐 — 일회성\n", encoding="utf-8")
    assert "2개 중 1개" in tc._lost(tmp_path / "X")[0]
    (tmp_path / "X" / "thesis.md").write_text("## 사라진 논리\n- a: 깨짐\n- b: 유효\n", encoding="utf-8")
    assert tc._lost(tmp_path / "X") == []


def test_page_mismatch_lists_numbers_missing_on_cited_page(tmp_path, monkeypatch):
    import citations as c
    monkeypatch.setattr(c, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    pdf = tmp_path / "r.pdf"
    pdf.with_suffix(".txt").write_text("1쪽 매출 1,225억원\f2쪽 영업이익 300억원", encoding="utf-8")
    ids = {"R01": {"file": str(pdf), "label": "KB", "pages": 2}}
    (tmp_path / "X" / "report.md").write_text("공제는 1,225억원이다[R01-p1]. 이익은 999억원이다[R01-p2]. 2026년 3분기다[R01-p2].\n", encoding="utf-8")
    out = c.page_mismatch("X", ids)
    assert len(out) == 1 and "999" in out[0]


def test_layout_review_regressions():
    """코드 리뷰(2026-12-03): 소수점 판정 문장, 실적 절 제목의 '컨센서스', 번호 목록을 잘못 막았다."""
    md = GOOD.replace("현재가는 2027년 이익 1,000억원을 반영하고 우리 기본보다 높다.", "현재가 47만원은 2027년 PER 25.3배로 우리 기본보다 높다.")
    md = md.replace("## 증권사 시각", "## 3분기 실적 : 컨센서스를 밑돌았다\n\n" + "가" * 400 + "\n\n## 증권사 시각")
    md = md.replace("설명 한 줄.", "\n".join(f"{i}. " + "질문" * 60 for i in range(1, 9)))
    assert sl.layout(md) == [] and sl.summary_verdict(md) == []
    assert any("판정 문장" in x for x in sl.summary_verdict(GOOD.replace("우리 기본보다", "시장 기대보다")))   # '우리' 판단이 없으면 판정이 아니다


def test_final_twice_keeps_title(tmp_path, monkeypatch):
    import issue_cards as ic
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {"R01": {"label": "KB 2026-11-01"}})
    (tmp_path / "X" / "deep").mkdir(parents=True)
    f = tmp_path / "X" / "deep" / "issue_map.md"
    f.write_text("# 제목\n\n공통 주의: AMPC 재분류\n\n## K0 a\n- 사실 [R01-p1]\n", encoding="utf-8")
    ic.final("X")
    t = ic.final("X").read_text(encoding="utf-8")
    assert t.startswith("# 제목") and "공통 주의" in t and t.count("## 출처별 발간일") == 1 and t.index("발간일") < t.index("## K0")


def test_lost_logic_dedup_across_skimmers(tmp_path, monkeypatch):
    import thesis_check as tc
    monkeypatch.setattr(tc, "DATA", tmp_path)
    (tmp_path / "X" / "deep").mkdir(parents=True)
    for n in (1, 2):
        (tmp_path / "X" / "deep" / f"skim_{n}.md").write_text("### 사라진 논리\n- 2분기 흑자는 관세 환급\n  - 근거 줄\n", encoding="utf-8")
    (tmp_path / "X" / "thesis.md").write_text("## 사라진 논리\n- 2분기 흑자: 깨짐\n", encoding="utf-8")
    assert tc._lost(tmp_path / "X") == []

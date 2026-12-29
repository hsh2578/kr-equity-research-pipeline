from style_lint import irc_style

OK = """## 기업개요

동사는 소재 기업이다.

| 부문 | 매출 | 비중 |
|---|---:|---:|
| 소재 | 100 | 60% |

자료: DART, 자체 추정(F)

## 산업현황

수요가 늘었다는 근거다.
"""


def test_clean_report_passes():
    assert irc_style(OK) == []


def test_internal_tool_names_in_source_line():
    w = irc_style(OK + "\n자료: pykrx, DART\n\n자료: 우리 추정(F)\n")
    assert len([x for x in w if "자료 줄" in x]) == 2


def test_meta_neun_tteusida_but_not_double_counting_raneun():
    w = irc_style(OK + "\n매출이 늘었다는 뜻이다.\n")
    assert len([x for x in w if "뜻이다" in x]) == 1
    assert [x for x in irc_style(OK + "\n이익이 늘어난다라는 뜻이다.\n") if "뜻이다" in x] == []  # '라는 뜻이다'는 lint(실패)가 본다


def test_company_overview_without_revenue_mix():
    md = "## 기업개요\n\n동사는 소재 기업이다. 분기 순손실이 났다.\n\n## 산업현황\n\n시장은 크다.\n"
    assert any("매출 구성" in x for x in irc_style(md))


def test_writing_memo_phrases():
    """작성 과정을 독자에게 말하는 문장(2026-12-08 덕산 report.md) — '확인되지 않았다'는 negative_claims가 본다."""
    md = OK + ("\n점유율은 40%로 본다(작성자 판단). 마진은 12%다(작성자 계산).\n"
               "회사 IR은 증거로만 쓴다. 2027년 수주는 추정하지 않았다. 고객사는 확인되지 않았다.\n")
    w = [x for x in irc_style(md) if "작성 메모" in x]
    assert len(w) == 4 and all("자체 추정" in x or "지운다" in x for x in w)

"""2026-12-21 SNT모티브(064960) 점검: 앞 4절(요약·기업개요·산업현황·투자포인트)은 IR협의회처럼 말투로 확실성을 드러낸다.
괄호 꼬리표 '(자체 판단)'·'(계산)'은 작성 메모로 경고하고, '~에 따르면'·'○○증권은 ~로 본다'·'회사는 ~라고 밝혔다'·'~로 판단된다'면
출처가 있는 것으로 본다. 실적 이하 절은 그대로. 직접 정독 txt 편의 인용은 쪽 이미지가 없는 것이 정상이다."""
import style_lint as sl

FRONT = """# 가 : 나

동사는 부품 기업이다.

## 기업개요

{front}

## 실적 추이 및 전망

{back}
"""


def _memo(md):
    return [x for x in sl.irc_style(md) if "작성 메모" in x]


def test_tag_memo_in_front4_only():
    md = FRONT.format(front="부담을 공급사에 넘길 수 있다(자체 판단). 단가는 23배다(계산).",
                      back="영업이익은 54억원이다(자체 추정). 마진은 12%다(계산).")
    w = _memo(md)
    assert len(w) == 2 and all("넘길 수 있다" in x or "23배" in x for x in w)
    assert all("'(자체 추정)'이나" not in x and "판단된다" in x for x in w)


def test_tag_memo_in_summary():
    md = FRONT.format(front="동사는 부품을 판다.", back="글.").replace("동사는 부품 기업이다.", "이익이 늘 전망이다(자체 추정).")
    assert len(_memo(md)) == 1


def test_superlative_attribution_front4():
    md = FRONT.format(front="하나증권에 따르면 동사는 국내 최대 시트 업체다. 동사는 업계 최초로 양산한 것으로 판단된다.",
                      back="하나증권에 따르면 동사는 국내 최대 시트 업체다.")
    w = sl.unsourced_superlatives(md)
    assert len(w) == 1   # 실적 절 문장만(동작 그대로)


def test_superlative_without_attribution_front4_still_warns():
    md = FRONT.format(front="동사는 국내 최대 시트 업체다.", back="글.")
    assert len(sl.unsourced_superlatives(md)) == 1


RT = """### A. 핵심 자료
- [R132] 2026-02-04 대신증권 신사업 (5쪽) — a.pdf · [주제] · [txt 전 쪽 → 이미지는 고른 쪽] txt a.txt (5쪽) · [애널리스트 직접 정독]
- [R10] 2026-03-01 회사 IR (20쪽) — b.pdf · [txt 없음 — 쪽 이미지 전 쪽] · [애널리스트 직접 정독]
### B. 훑기
"""


def test_unseen_citations_skip_direct_txt(tmp_path):
    (tmp_path / "pages").mkdir()
    (tmp_path / "reading_tasks.md").write_text(RT, encoding="utf-8")
    w = sl.unseen_citations(tmp_path, "본문 [R132-p2]. 회사 [R10-p3]. 훑기 [R50-p1].")
    assert len(w) == 1 and "R132" not in w[0] and "R10-p3" in w[0] and "R50-p1" in w[0]

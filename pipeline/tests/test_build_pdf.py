"""PDF 출력기(build_pdf.py)의 마크다운 → HTML 순수 함수: 꼬리표 제거·표 열 폭·측주·앞부분 나누기."""
import re

import build_pdf as P


class _Ctx:
    code, meta, fig = "X", {"name": "가나"}, 0


def test_strip_tags():
    s = "매출이 늘었다 [D20]. 점유율 [R911-p1·p2, 3Q26 발표 전] 상승 (R911 p.3) [S02 사업위험 아][D18][W01-p14]"
    out = P.strip_tags(s)
    assert not re.search(r"[\[(][RISDWI]\d{2,3}", out)
    assert out.startswith("매출이 늘었다.")
    assert P.strip_tags("자료: 메리츠증권 표 2 [R911-p3]") == "자료: 메리츠증권 표 2"
    assert P.strip_tags("[발표 전 — 3Q26E] 그대로") == "[발표 전 — 3Q26E] 그대로"  # 꼬리표가 아닌 대괄호는 둔다


def test_split_heading():
    assert P.split_heading("기업개요 : 메모리 카드를 판다") == ("기업개요", "메모리 카드를 판다")
    assert P.split_heading("향후 이벤트·체크포인트") == ("", "향후 이벤트·체크포인트")


def test_col_widths_short_cols_not_crushed():
    long = "가" * 120
    cells = [["증권사", "날짜", "핵심 논리"], ["메리츠증권", "2026-09-23", long]]
    w = P.col_widths(cells)
    assert abs(sum(w) - 100) < 1
    assert w[0] >= 100 * 6 / 70 * 0.9  # '메리츠증권'(5자)+여백은 지킨다
    assert w[2] > w[0] and w[2] > w[1]  # 긴 글 열이 가장 넓다
    # 합이 한 줄 안이면 글자 폭 비례
    w2 = P.col_widths([["항목", "값"], ["시가총액", "484"]])
    assert w2[0] > w2[1]


def test_numeric_cols_right_align():
    cells = P.cells_of(["| 항목 | 2025A | 비고 |", "|---|---:|---|", "| 매출 | 1,234 | 확정 |", "| 증감률 | 적지 | 추정 |"])
    assert P.numeric_cols(cells) == [False, True, False]
    assert 'class="n' in P.table_html(["| 항목 | 2025A |", "|---|---:|", "| 매출 | -13.6 |"])
    assert P.numeric_cols([["항목", "2026F"], ["PER(배)", "적자"], ["매출", "872"]]) == [False, True]   # 적자 칸이 있어도 숫자 열
    assert P.numeric_cols([["구분", "증감"], ["방산", "-310"], ["3차", "약 +2,500"], ["금액", "4.50조원"]]) == [False, True]
    assert P.numeric_cols([["이익", "기본"], ["-10%", "644,100"], ["기본", "**709,500**"]]) == [False, True]   # 굵은 숫자(민감도 표 가운데 칸)도 숫자


def test_sidenote_explicit_and_auto():
    md = ["## 기업개요 : 카드 한 가지를 판다", "",
          "> 측주: 삼성 낸드 비중 85%", "> 측주: 2D 전환 진행", "",
          "본문 첫 문단.", "",
          "### 점유율 : 1분기에 회복", "", "둘째 문단.", "",
          "> 측주: 중간 측주", "셋째 문단."]
    h = P.body_html(md, _Ctx())
    sides = re.findall(r'<aside class="side">(.*?)</aside>', h)
    assert sides[0] == "<p>삼성 낸드 비중 85%</p><p>2D 전환 진행</p>"  # 명시 측주가 자동 측주를 대신한다
    assert sides[1] == "<p>1분기에 회복</p>"  # 측주 없는 소절 → 소제목(콜론 뒤)
    assert sides[2] == "<p>중간 측주</p>"  # 절 중간 측주 → 새 칸
    assert "측주:" not in h  # 측주 줄은 본문 흐름에서 빠진다
    assert '<span class=kick>기업개요</span><span class="bt">카드 한 가지를 판다</span>' in h
    assert '<span class=kick>점유율</span>1분기에 회복' in h


def test_empty_chapter_has_no_lonely_sidenote():
    h = P.body_html(["## 투자포인트", "", "### A : B", "", "글."], _Ctx())
    assert re.findall(r'<aside class="side">(.*?)</aside>', h) == ["<p>B</p>"]


def test_appendix_without_sidenotes():
    h = P.body_html(["## 피어 표", "", "| a | b |", "|---|---|", "| 1 | 2 |"], _Ctx(), sidenotes=False)
    assert "<aside" not in h and '<h2 class="ah">피어 표</h2>' in h


def test_split_front():
    lines = ["# 가나 : 제목", "", "■ 하나", "■ 둘", "", "**요약 제목**", "요약 글", "",
             "| a | b |", "|---|---|", "| 1 | 2 |", "자료: DART", "", "주: 설명", "", "## 기업개요", "본문"]
    title, checks, tables, summary, rest = P.split_front(lines)
    assert title == "가나 : 제목" and checks == ["하나", "둘"]
    assert tables[-2:] == ["자료: DART", "주: 설명"] and len(tables) == 5
    assert "**요약 제목**" in summary and rest[0] == "## 기업개요"


def test_notice_compact_enough_to_share_last_page():
    """고지가 출처 목록 밑에 붙도록 바깥 여백을 줄인다(두산테스나 29쪽: 약 6pt가 모자라 고지만 다음 쪽으로 넘어가 한 쪽의 88%가 비었다)."""
    c = P.css()
    assert re.search(r"\.notice \{[^}]*break-inside: avoid", c)                 # 고지 자체는 쪼개지지 않는다
    assert int(re.search(r"\.notice \{[^}]*margin-top: (\d+)pt", c).group(1)) <= 10
    assert re.search(r"\.notice p:last-child \{[^}]*margin-bottom: 0", c)       # 마지막 문단 아래 7pt는 빈 줄일 뿐
    assert "font-size: 8.5pt" in re.search(r"\.notice \.nb \{[^}]*\}", c).group(0)  # 글자 크기는 줄이지 않는다

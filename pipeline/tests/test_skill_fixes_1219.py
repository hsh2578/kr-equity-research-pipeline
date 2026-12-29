"""2026-12-19 실행(동성화인텍·한국카본)에서 확인된 도표·PDF·검사 문제."""
import json

import fitz
import matplotlib.pyplot as plt
import pandas as pd

import audits
import build_pdf
import charts
import style_lint


def test_bar_label_wider_than_bar_is_readable(tmp_path, monkeypatch):
    """막대 안으로 들어간 라벨이 막대보다 넓으면 흰 글자로 두지 않는다(한국카본 도표 27 — '1,628'이 ',62'로 보였다)."""
    seen = []
    real = charts._declutter
    monkeypatch.setattr(charts, "_declutter", lambda fig: (real(fig), seen.extend(
        (t.get_text(), t.get_color(), t.get_bbox_patch() is not None and t.get_bbox_patch().get_facecolor()[:3] == (1, 1, 1), t.get_window_extent().width,
         min(p.get_window_extent().width for a in fig.axes for p in a.patches)) for a in fig.axes for t in a.texts
        if t.get_gid() == "lab_bar" and t.get_visible())))
    n = 19
    x = [f"{q}Q{y}" for y in range(22, 27) for q in range(1, 5)][:n]
    op = pd.Series([280.0 + i * 75 for i in range(n)])
    charts.chart(x, bars=[("영업이익", op)], lines=[("이익률", op / 8600 * 100)], title="(억원)", path=tmp_path / "a.png")
    assert seen
    assert all(box or color != "white" or tw <= bw for _, color, box, tw, bw in seen)
    assert json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))["end"] == "3Q26"
    plt.close("all")


def test_chart_end_warns_when_title_is_later(tmp_path):
    (tmp_path / "charts").mkdir()
    (tmp_path / "charts" / "16_sga.json").write_text(json.dumps({"end": "2Q26"}), encoding="utf-8")
    assert style_lint.chart_end(tmp_path, "![2026년 3분기 판관비 124억원](charts/16_sga.png)")
    assert not style_lint.chart_end(tmp_path, "![2026년 2분기 판관비 120억원](charts/16_sga.png)")


def test_wide_table_quarter_header_is_short():
    q = [f"2026Q{i}" for i in range(1, 4)] + ["2026Q4F"] + [f"2027Q{i}F" for i in range(1, 5)]
    h = build_pdf.table_html(["| 항목 | " + " | ".join(q) + " |", "|" + "---|" * 9, "| 매출 | " + " | ".join(["1,000"] * 8) + " |"])
    assert "4Q26F" in h and "2026Q4F" not in h


def test_thin_page_found():
    d = fitz.open()
    for s in ("cover", "source line only", "word " * 200):
        d.new_page().insert_textbox(fitz.Rect(20, 20, 500, 800), s)
    assert build_pdf.thin_pages(d) == [2]


def test_conditional_sentence_is_not_actual():
    q = pd.DataFrame({"q": ["2025Q4"], "rev": [1000.0], "op": [100.0], "ni": [80.0]})
    a = pd.DataFrame({"year": [2025], "rev": [4000.0], "op": [400.0], "ni": [300.0]})
    assert not audits.period_audit("환율이 1,300원으로 내리면 2025년 영업이익은 300억원이 된다.", q, a)
    assert audits.period_audit("2025년 영업이익은 300억원이다.", q, a)


def test_business_section_skips_quoted_reference():
    from dart_doc import business_section
    h = "II. 사업의 내용</T>개요 본 공시서류 내 'III. 재무에 관한 사항' 중 주석 참고 4. 매출 표<T>III. 재무에 관한 사항</T>"
    assert business_section(h).endswith("4. 매출 표<T>")

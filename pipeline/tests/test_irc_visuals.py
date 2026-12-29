"""IR협의회 비교(docs/compare_213420_irc.md) 시각자료 보강: 연간 도표 F 연도·EPS/ROE 도표, 표지 상대수익률 선,
부록 재무 4표(포괄손익·재무상태·현금흐름·주요투자지표), PDF 표 쪽 넘김 방지."""
import json
from pathlib import Path

import pandas as pd

import build_pdf as P
import charts
import facts_calc
import style_lint

QS = [f"{y}Q{k}" for y in (2022, 2023, 2024, 2025) for k in (1, 2, 3, 4)] + ["2026Q1", "2026Q2", "2026Q3"]


def _base(tmp_path):
    d = tmp_path / "X"
    d.mkdir()
    (d / "meta.json").write_text(json.dumps({"name": "가나", "code": "000001"}), encoding="utf-8")
    n = len(QS)
    q = pd.DataFrame({"src": ["x CFS"] * n, "rev": [100.0] * n, "cogs": [60.0] * n, "gp": [40.0] * n, "sga": [30.0] * n,
                      "op": [10.0] * n, "ni": [8.0] * n, "ni_ctrl": [7.0] * n, "cfo": [12.0] * n, "cfi": [-5.0] * n,
                      "cff": [-1.0] * n, "capex": [3.0] * n, "cash": [50.0] * n, "ar": [20.0] * n, "inv": [15.0] * n,
                      "ap": [9.0] * n, "ppe": [70.0] * n, "debt": [20.0] * n, "net_debt": [-30.0] * n, "equity": [500.0] * n,
                      "nci": [5.0] * n, "equity_ctrl": [495.0] * n, "opm": [10.0] * n},
                     index=pd.Index(QS, name="q"))
    q.to_csv(d / "quarterly.csv")
    a = {"rev": 500.0, "op": 60.0, "opm": 12.0, "ni_ctrl": 45.0, "eps": 4500.0, "equity_end": 540.0, "cash_end": 60.0,
         "bps_end": 54000.0, "da": 20.0, "ebitda": 80.0, "net_debt_end": -40.0, "roic": 11.0}
    (d / "model.json").write_text(json.dumps({"annual": {"2026": a, "2027": {**a, "rev": 600.0}, "2028": {**a, "rev": 700.0}}}),
                                  encoding="utf-8")
    (d / "model_plan.json").write_text("{}", encoding="utf-8")
    N = {}
    for y in (2023, 2024, 2025):
        N |= {f"eps.{y}A": {"v": 2800.0, "unit": "원"}, f"roe.{y}A": {"v": 5.6, "unit": "%"}, f"bps.{y}A": {"v": 49500.0, "unit": "원"},
              f"per.{y}A": {"v": 10.0, "unit": "배"}, f"pbr.{y}A": {"v": 0.6, "unit": "배"}, f"rev.{y}A": {"v": 400.0, "unit": "억원"}}
    for y in (2026, 2027, 2028):
        N |= {f"eps.{y}F": {"v": 4500.0, "unit": "원"}, f"roe.{y}F": {"v": 8.6, "unit": "%"}, f"bps.{y}F": {"v": 54000.0, "unit": "원"},
              f"per.{y}F@2026-12-07": {"v": 7.0, "unit": "배"}, f"ev_ebitda.{y}F@2026-12-07": {"v": 4.0, "unit": "배"},
              f"rev.{y}F": {"v": 500.0, "unit": "억원"}}
    (d / "numbers.json").write_text(json.dumps(N), encoding="utf-8")
    return d


def _figs(monkeypatch):
    got = []
    monkeypatch.setattr(charts.plt, "close", lambda fig: got.append(fig))
    return got


# 1. 연간 도표에 F 연도, EPS·ROE 도표
def test_annual_chart_continues_into_forecast(tmp_path, monkeypatch):
    d = _base(tmp_path)
    monkeypatch.setattr(charts, "DATA", tmp_path)
    figs = _figs(monkeypatch)
    made = dict((p.name, cap) for p, cap in charts.annual_set("X"))
    assert "02_annual.png" in made and "18_eps_roe.png" in made
    ax = figs[0].axes[0]
    xt = [t.get_text() for t in ax.get_xticklabels()]
    assert xt[-3:] == ["2026F", "2027F", "2028F"] and "2025" in xt   # 확정 + F 3개 연도(요약 Forecast 표와 같게, 2026-12-09 재심사)
    hatched = [p for p in ax.patches if p.get_hatch()]
    assert len(hatched) == 3                                                     # F 막대만 빗금
    assert "자체 추정" in json.loads((d / "charts" / "02_annual.json").read_text(encoding="utf-8"))["src"]
    eps_ax = figs[1].axes[0]
    assert [t.get_text() for t in eps_ax.get_xticklabels()][-2:] == ["2026F", "2027F"]
    assert any("ROE" in t.get_text() for lg in figs[1].legends for t in lg.get_texts())


def test_annual_chart_without_model_is_actual_only(tmp_path, monkeypatch):
    d = _base(tmp_path)
    (d / "model_plan.json").unlink()                                             # 계획을 지운 옛 model.json은 쓰지 않는다
    (d / "numbers.json").unlink()
    monkeypatch.setattr(charts, "DATA", tmp_path)
    figs = _figs(monkeypatch)
    made = [p.name for p, _ in charts.annual_set("X")]
    assert made == ["02_annual.png"]
    assert not any(t.get_text().endswith("F") for t in figs[0].axes[0].get_xticklabels())
    assert not any(p.get_hatch() for p in figs[0].axes[0].patches)


# 2. 표지 주가 + 시장 대비 상대지수
def test_price_relative_chart(tmp_path, monkeypatch):
    d = _base(tmp_path)
    days = pd.bdate_range("2025-12-01", periods=60)
    pd.DataFrame({"종가": [1000.0 + i * 10 for i in range(60)]}, index=pd.Index(days, name="날짜")).to_csv(d / "prices.csv")
    monkeypatch.setattr(charts, "DATA", tmp_path)
    figs = _figs(monkeypatch)
    fake = lambda code, s, e: pd.DataFrame({"지수": "KOSDAQ", "종가": [700.0] * 60}, index=days)  # noqa: E731
    p = charts.price_relative("X", fetch=fake)
    assert p.name == "10_price_rel.png" and p.exists()
    labels = [t.get_text() for lg in figs[0].legends for t in lg.get_texts()]
    assert any("KOSDAQ" in x for x in labels)
    rel = [ln for a in figs[0].axes for ln in a.get_lines() if "KOSDAQ" in ln.get_label()][0]
    assert abs(rel.get_ydata()[-1] - (1590 / 1000) * 100) < 0.01                 # 지수 평평 → 상대지수 = 주가 상승률
    src = json.loads(p.with_suffix(".json").read_text(encoding="utf-8"))["src"]
    assert "KRX" in src and ".json" not in src


def test_cover_prefers_relative_chart_and_plain_source(tmp_path, monkeypatch):
    d = _base(tmp_path)
    (d / "charts").mkdir()
    for n in ("10_price.png", "10_price_rel.png"):
        charts.plt.imsave(d / "charts" / n, [[[0.0, 0.0, 0.0]]] if n == "10_price.png" else [[[1.0, 1.0, 1.0]]])
    (d / "charts" / "10_price_rel.json").write_text(json.dumps({"src": "자료: KRX, 자체 계산"}), encoding="utf-8")
    monkeypatch.setattr(P, "DATA", tmp_path)
    h = P.cover_html("X", {"name": "가나", "code": "000001"}, "가나 : 제목", ["하나"], "2026-12-07")
    assert P.img_uri(d / "charts" / "10_price_rel.png") in h and P.img_uri(d / "charts" / "10_price.png") not in h
    assert "numbers.json" not in h and "자료: DART, KRX, 자체 계산" in h
    assert h.count("자료: KRX, 자체 계산") == 1                                  # 주가 도표 출처 줄


# 3. 부록 재무 4표
def _cells(t, lab):
    row = next(ln for ln in t.splitlines() if ln.startswith(f"| {lab} |"))
    return [c.strip() for c in row.strip().strip("|").split("|")][1:]


def test_irc_four_tables(tmp_path):
    d = _base(tmp_path)
    N = json.loads((d / "numbers.json").read_text(encoding="utf-8"))
    T = facts_calc.irc_tables(d, N)
    assert set(T) == {"is", "bs", "cf", "ratios"}
    for t in T.values():
        head = t.splitlines()[0]
        assert [c.strip() for c in head.strip("|").split("|")][1:] == ["2023", "2024", "2025", "2026F", "2027F", "2028F"]  # 최종 심사 2026-12-09: 요약 표처럼 2028F까지
        assert t.splitlines()[-1].startswith("자료:")
    assert _cells(T["is"], "매출액") == ["400", "400", "400", "500", "600", "700"]
    assert _cells(T["is"], "매출원가") == ["240", "240", "240", "-", "-", "-"]      # 모델에 없는 칸은 '-'
    assert _cells(T["is"], "매출액 증가율(%)")[-2] == "20.0"
    assert "주:" in T["is"] and "매출원가" in T["is"].split("주:")[1]           # '-' 이유 주석
    assert _cells(T["bs"], "지배주주지분") == ["495", "495", "495", "540", "540", "540"]
    assert _cells(T["cf"], "영업활동현금흐름")[:3] == ["48", "48", "48"]
    assert _cells(T["cf"], "잉여현금흐름(FCF)")[:3] == ["36", "36", "36"]
    assert _cells(T["ratios"], "EPS(원)") == ["2,800", "2,800", "2,800", "4,500", "4,500", "4,500"]
    assert _cells(T["ratios"], "PER(배)")[-1] == "7.0"
    assert "model.json" not in "".join(T.values())                              # 독자 문장에 내부 파일명 없음


def test_tables_exposes_irc_tables_and_keeps_financials(tmp_path, monkeypatch):
    _base(tmp_path)
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    T = facts_calc.tables("X")
    assert {"financials", "is", "bs", "cf", "ratios"} <= set(T)


def test_style_lint_knows_irc_tables():
    assert {"is", "bs", "cf", "ratios"} <= style_lint.TABLE_SRC


# 4. PDF: 표와 그 아래 '자료:' 줄을 한 덩어리로(쪽 넘김 방지)
def test_table_kept_with_source_line():
    class C:
        code, meta, fig = "X", {"name": "가나"}, 0
    h = P.body_html(["## 부록", "", "| a | b |", "|---|---|", "| x | 1 |", "", "자료: DART", "", "다음 문단."], C(), sidenotes=False)
    blk = h[h.index('<div class="tb">'):]
    assert blk.index("</table>") < blk.index("자료: DART") < blk.index("</div>") < blk.index("다음 문단")
    assert "break-inside: avoid" in P.css().split(".tb")[1].split("}")[0]

"""덕산네오룩스(213420) 실행 메모: 부록 재무표 빈칸·도표 0 라벨·표지 Key Data 말·biz_series 열 지정·heredoc 훅 오탐."""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

import biz_series
import charts
import facts_calc
import model

HOOK = Path(__file__).resolve().parents[2] / "skill" / "hooks" / "block_body_heredoc.py"


# 1. 부록 재무 5개년 표
def _fin_base(tmp_path, annual_model):
    d = tmp_path / "X"
    d.mkdir()
    q = pd.DataFrame({"src": ["x CFS"] * 4, "rev": [100.0] * 4, "op": [10.0] * 4, "ni": [8.0] * 4,
                      "ni_ctrl": [8.0, 8.0, 8.0, None], "cfo": [12.0] * 4, "capex": [3.0] * 4,
                      "equity": [500.0] * 4, "equity_ctrl": [500.0] * 4, "cash": [50.0] * 4, "debt": [20.0] * 4,
                      "net_debt": [-30.0] * 4}, index=pd.Index(["2025Q1", "2025Q2", "2025Q3", "2025Q4"], name="q"))
    q.to_csv(d / "quarterly.csv")
    pd.DataFrame({"rev": [400.0], "op": [40.0], "ni": [32.0], "ni_ctrl": [31.0]},
                 index=pd.Index(["2025"], name="year")).to_csv(d / "annual.csv")
    (d / "model.json").write_text(json.dumps({"annual": annual_model}), encoding="utf-8")
    (d / "model_plan.json").write_text("{}", encoding="utf-8")  # 계획이 있어야 model.json을 쓴다(H3)
    return d


def _row(t, lab):
    return next(ln for ln in t.splitlines() if ln.startswith(f"| {lab} |")).strip("|").split("|")


def test_financials_fills_from_annual_and_model(tmp_path):
    a = {"rev": 500, "op": 50, "ni_ctrl": 40, "equity_end": 540, "cash_end": 60, "net_debt_end": -40}
    d = _fin_base(tmp_path, {"2026": {**a, "cfo": 70, "capex": 15, "debt_end": 20}, "2027": {**a, "cfo": 80}})
    t = facts_calc.financials_table(d)
    assert _row(t, "지배순이익")[1].strip() == "31"                # 분기 하나가 비면 사업보고서 연간값
    assert [c.strip() for c in _row(t, "영업활동현금흐름")[1:]] == ["48", "70", "80"]
    assert [c.strip() for c in _row(t, "설비투자")[1:]] == ["12", "15", "-"]
    assert [c.strip() for c in _row(t, "총차입금")[1:]] == ["20", "20", "-"]
    assert "주: F열" in t and "모델 범위 밖" in t                    # 모델에 없는 F칸은 주석으로 이유


def test_financials_warns_when_mostly_blank(tmp_path, capsys):
    d = _fin_base(tmp_path, {"2026": {"rev": 1}, "2027": {"rev": 1}})
    facts_calc.financials_table(d)
    assert "빈칸" in capsys.readouterr().out


def test_model_annual_has_cfo_capex_debt(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    (tmp_path / "X").mkdir()
    last = pd.Series({"equity": 1000.0, "cash": 200.0, "nwc": 100.0, "debt": 77.0, "net_debt": -123.0})
    plan = {"base_q": "2026Q4", "quarters": ["2027Q1", "2027Q2", "2027Q3", "2027Q4"],
            "segments": {"A": {"rev": [100] * 4, "opm": [10] * 4, "why": "x"}}, "tax_rate": 0.2, "shares": 10_000_000,
            "bs": {"da_q": 5, "capex_q": [7] * 4}}
    o = model.run("X", plan, last)
    a = o["annual"]["2027"]
    assert a["capex"] == 28 and a["debt_end"] == 77
    assert a["cfo"] == pytest.approx(sum(r["ni"] + r["da"] for r in o["quarters"]))   # 운전자본 가정 없음
    assert a["cfo"] - a["capex"] == pytest.approx(a["cash_end"] - 200)               # 배당 없음 → 현금 증감 = CFO − CAPEX


# 2. 도표: 결측은 끊고, 0 막대에 '0' 라벨을 달지 않는다
def _draw(tmp_path, monkeypatch, **kw):
    got = {}
    monkeypatch.setattr(charts.plt, "close", lambda fig: got.setdefault("fig", fig))
    charts.chart(path=tmp_path / "c.png", **kw)
    return got["fig"]


def test_line_missing_is_gap_not_zero(tmp_path, monkeypatch):
    fig = _draw(tmp_path, monkeypatch, x=["1Q23", "2Q23", "3Q23"], unit="(%)",
                lines=[("매출총이익률(GPM)", pd.Series([37.0, None, 38.0])), ("판관비율", pd.Series([16.0, None, 12.0]))])
    for ln in fig.axes[0].get_lines():
        y = list(ln.get_ydata())
        assert y[1] != y[1] and 0 not in y                          # NaN(선이 끊김), 0으로 그리지 않음


def test_zero_bar_has_no_label(tmp_path, monkeypatch):
    fig = _draw(tmp_path, monkeypatch, x=["1Q22", "2Q22", "3Q22"], title="(억원)",
                bars=[("화학소재", pd.Series([300.0, 270.0, 438.0])), ("터보기계", pd.Series([0.0, 0.0, 229.0]))])
    assert "0" not in [t.get_text() for a in fig.axes for t in a.texts if t.get_visible()]


# 3. 표지 Key Data
def test_cover_key_data_words(tmp_path, monkeypatch):
    import build_pdf
    monkeypatch.setattr(build_pdf, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    N = {"pbr.band_pct@2026-12-07": {"v": 0.0, "unit": "%"}, "pbr.band_months@2026-12-07": {"v": 61, "unit": "개월"},
         "peer.discount_pbr@2026-12-07": {"v": -42.1, "unit": "%"}}
    (d / "numbers.json").write_text(json.dumps(N), encoding="utf-8")
    rows = dict(build_pdf.key_data("X")[1])
    assert "할증 42.1%" in rows.values() and "하단(0%)" in rows.values()
    N["peer.discount_pbr@2026-12-07"]["v"], N["pbr.band_pct@2026-12-07"]["v"] = 12.3, 80.0
    (d / "numbers.json").write_text(json.dumps(N), encoding="utf-8")
    rows = dict(build_pdf.key_data("X")[1])
    assert "할인 12.3%" in rows.values() and "상단(80%)" in rows.values()


# 4. biz_series: n번째 숫자·행 전체 일치
def _ps(rows):
    return [("매출실적", None), (None, pd.DataFrame(rows).astype(str))]


def test_biz_find_col_and_exact():
    ps = _ps([["합계", "합계", "합계", "수출", "100"], ["합계", "합계", "합계", "500"],
              ["터보기계", "8,760", "6,500"]])
    assert biz_series.find(ps, "매출실적", ["합계", "합계", "합계"]) == 100          # 기존 동작(앞 칸 일치) 그대로
    assert biz_series.find(ps, "매출실적", ["합계", "합계", "합계"], exact=True) == 500
    assert biz_series.find(ps, "매출실적", ["터보기계"]) == 8760
    assert biz_series.find(ps, "매출실적", ["터보기계"], col=2) == 6500              # 두 번째 숫자(실제가동시간)


# 5. heredoc 훅: 쓰기 대상이 body/일 때만
def _hook(cmd):
    r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}),
                       capture_output=True, text=True, encoding="utf-8")
    return "deny" in r.stdout


@pytest.mark.skipif(not HOOK.exists(), reason="훅 파일 없음")
@pytest.mark.parametrize("cmd,deny", [
    ("grep -n X data/213420/body/03.md; python - <<'EOF'\nopen('docs/run_notes.md','a').write('x')\nEOF", False),
    ("cat > docs/note.md <<'EOF'\nbody/ 를 읽었다 data/213420/body\nEOF", False),
    ("cat > data/213420/body/03_실적.md <<'EOF'\n본문\nEOF", True),
    ("python - <<'EOF'\nfrom pathlib import Path\np = Path('data/213420/body/03.md')\np.write_text(p.read_text().replace('a','b'))\nEOF", True),
    ("python - <<'EOF'\nopen(r'data\\213420\\body\\03.md','w').write('x')\nEOF", True),
    ("tee data/213420/body/01.md <<'EOF'\nx\nEOF", True),
    # 2026-12-17 현대로템 실행 B: body로 cd한 뒤 상대 경로로 쓰기 — 막혀야 한다
    ("cd \"C:/x/pipeline/data/064350/body\" && python - <<'EOF'\np='02.md'\nopen(p,'w',encoding='utf-8').write('x')\nEOF", True),
    ("cd \"C:/x/pipeline/data/064350\" && python - <<'EOF'\njson.dump(P,open('chart_plan.json','w'))\nEOF", False),
    ("cd data/064350 && cd body && python - <<'EOF'\nopen('02.md','w').write(s)\nEOF", True),
    ("cd \"C:/x/data/064350/body\"; grep -n x 02.md; cd ..; python - <<'EOF'\nopen('docs/x.md','w').write(s)\nEOF", False),
    ("cd \"C:/x/data/064350/body\" && python - <<'EOF'\nopen(str(p),'w').write(s)\nEOF", True),
])
def test_body_heredoc_hook(cmd, deny):
    assert _hook(cmd) is deny

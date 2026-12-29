"""2026-12-07 피엠티 시험 뒤 고침: 주당가치 대신 현재가 역산, 현금 단일 원천, 스트레스 이름, 일회성 제외 키, 유상증자 EPS 소급, EBITDA·EV·ROIC."""
import json

import pandas as pd
import pytest

import estimate
import facts_calc
import model


def _plan(**kw):
    p = {"years": ["2027", "2028"], "value_year": "2028", "discount": 0.1, "tax": 0.2, "shares_diluted": 1_000_000, "net_cash": 50,
         "segments": {"A": {"rev": {"약세": [100, 100], "기본": [150, 200], "강세": [200, 400]},
                            "opm": {"약세": [0, 0], "기본": [10, 10], "강세": [20, 20]}, "value": "per"}},
         "multiples": {"per": {"약세": 10, "기본": 12, "강세": 15}}}
    p.update(kw)
    return p


def _dir(tmp_path, monkeypatch, plan):
    monkeypatch.setattr(estimate, "DATA", tmp_path)
    monkeypatch.setattr(model, "DATA", tmp_path)
    monkeypatch.setattr(estimate, "plot", lambda *a: None)
    d = tmp_path / "X"
    d.mkdir()
    (d / "estimate_plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    (d / "tech.json").write_text(json.dumps({"기준일": "2026-12-07", "종가": 10000, "상장주식수": 1_000_000}), encoding="utf-8")
    return d


def test_fair_value_range(tmp_path, monkeypatch):
    d = _dir(tmp_path, monkeypatch, _plan())
    out = estimate.run("X")
    f = out["적정가치_범위"]
    # 기본 2028 영업이익 20 × 0.8 × 12배 + 순현금 50 = 242억 → ÷1.1² = 200억 → 시총 100억·종가 10,000원이면 20,000원
    assert f["기본"]["기본"] == pytest.approx(20000)
    assert f["기본"]["약세"] == pytest.approx(17400) and f["기본"]["강세"] == pytest.approx(24000)
    assert f["강세"]["강세"] > f["기본"]["기본"]
    assert f["약세"] == {"약세": None, "기본": None, "강세": None}            # 영업이익 0 → 이익 배수로는 값이 없다
    md = (d / "estimate_tables.md").read_text(encoding="utf-8")
    assert "적정가치 범위" in md and "산정 불가" in md and "목표주가가 아니다" in md


def test_fair_value_inverts_reverse(tmp_path, monkeypatch):
    """필요 영업이익만큼 벌면 같은 배수에서 적정가치 = 현재가(역산의 반대 방향)."""
    p = _plan()
    p["segments"]["A"]["rev"]["기본"], p["segments"]["A"]["opm"]["기본"] = [100000, 100000], [10, 10]
    p["net_cash"] = 0
    d = _dir(tmp_path, monkeypatch, p)
    t = json.loads((d / "tech.json").read_text(encoding="utf-8"))
    t["종가"] = round(10000 * 0.8 * 12 / 1.21 * 1e8 / 1_000_000)
    (d / "tech.json").write_text(json.dumps(t), encoding="utf-8")
    out = estimate.run("X")
    row = next(x for x in out["현재가_역산"]["격자"]["per"]["행"] if x["배수"] == 12)
    assert row["필요 영업이익_억"] == pytest.approx(10000, abs=0.5)
    assert out["적정가치_범위"]["기본"]["기본"] == pytest.approx(t["종가"], abs=100)


def test_reverse_grid(tmp_path, monkeypatch):
    d = _dir(tmp_path, monkeypatch, _plan())
    out = estimate.run("X")
    r = out["현재가_역산"]
    # 시총 100억 × 1.1² − 2028말 순현금 50 = 필요 EV 71억
    assert r["시총_억"] == 100 and r["필요 EV_억"] == pytest.approx(71.0)
    g = r["격자"]["per"]
    assert g["배수 이름"] == "EV/세후영업이익(EV/NOPAT)"
    row = next(x for x in g["행"] if x["배수"] == 10)
    assert row["필요 세후영업이익_억"] == pytest.approx(7.1) and row["필요 영업이익_억"] == pytest.approx(8.9, abs=0.01)
    assert row["필요 영업이익률_%"]["기본"] == pytest.approx(4.4, abs=0.05)       # 8.875 / 기본 2028 매출 200
    md = (d / "estimate_tables.md").read_text(encoding="utf-8")
    assert "현재가 역산" in md and "EV/NOPAT" in md and "PER" not in md


def _model_files(d, cash=300.0, net_debt=30.0):
    q = pd.DataFrame({"src": ["x CFS"], "rev": [100.0], "op": [5.0], "ni": [4.0], "ni_ctrl": [4.0], "equity": [500.0],
                      "equity_ctrl": [500.0], "cash": [cash], "net_debt": [net_debt]}, index=["2026Q4"])
    q.index.name = "q"
    q.to_csv(d / "quarterly.csv")
    mp = {"base_q": "2026Q4", "quarters": [f"{y}Q{i}" for y in (2027, 2028) for i in (1, 2, 3, 4)],
          "segments": {"A": {"rev": [37.5] * 4 + [50] * 4, "opm": [10] * 8, "why": "x"}},
          "tax_rate": 0.2, "shares": 1_000_000, "bs": {"da_q": 5, "capex_q": [20] * 8}}
    (d / "model_plan.json").write_text(json.dumps(mp), encoding="utf-8")
    return mp


def test_cash_and_net_cash_from_model(tmp_path, monkeypatch):
    p = _plan(net_cash=-30, cash={"start": 999, "capex": {"기본": [0, 0], "약세": [0, 0], "강세": [50, 50]}, "da": [0, 0], "dividend": [0, 0], "interest": [0, 0], "wc_pct_rev": 0.1})
    d = _dir(tmp_path, monkeypatch, p)
    mp = _model_files(d)
    m = model.run("X", mp)
    out = estimate.run("X")
    base = [m["annual"][y]["cash_end"] for y in ("2027", "2028")]
    assert out["시나리오"]["기본"]["연말현금_억"] == pytest.approx(base, abs=0.1)     # 두 벌이 아니라 모델 한 벌
    own = estimate.cash_path(p, "강세", gap=True)
    own_base = estimate.cash_path(p, "기본", gap=True)
    assert out["시나리오"]["강세"]["연말현금_억"][1] == pytest.approx(base[1] + own[1] - own_base[1], abs=0.1)
    nc = -30 + (base[1] - 300)                                                      # 지금 순현금 + 모델 현금 변화(차입 그대로)
    assert out["현재가_역산"]["가치연도말 순현금_억"] == pytest.approx(nc, abs=0.1)


def test_model_stop_reason_is_not_hidden(tmp_path, monkeypatch):
    d = _dir(tmp_path, monkeypatch, _plan(net_cash=-30, cash={"capex": {sc: [0, 0] for sc in estimate.SC}, "wc_pct_rev": 0.1}))
    _model_files(d)
    monkeypatch.setattr(model, "run", lambda *a: (_ for _ in ()).throw(SystemExit("[중단] bs.nwc0")))
    with pytest.raises(SystemExit, match="nwc0"):
        estimate.run("X")


def test_manual_year_end_conversion_not_double_counted(tmp_path, monkeypatch):
    d = _dir(tmp_path, monkeypatch, _plan())
    mp = _model_files(d)
    delta = model.run("X", mp)["annual"]["2028"]["cash_end"] - 300
    p = _plan(net_cash=round(-30 + delta, 2), net_cash_adj={"2028년 말 전환(모델 현금)": round(delta, 2)})
    (d / "estimate_plan.json").write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    out = estimate.run("X")
    assert out["현재가_역산"]["가치연도말 순현금_억"] == pytest.approx(-30 + delta, abs=0.1)


@pytest.mark.parametrize("cb, label", [(False, "차입금 전액 상환 시"), (True, "풋 전액 청구 시")])
def test_stress_label_follows_cb(tmp_path, monkeypatch, cb, label):
    p = _plan(cash={"start": 100, "capex": {sc: [0, 0] for sc in estimate.SC}, "da": [0, 0], "dividend": [0, 0], "interest": [0, 0], "wc_pct_rev": 0.1, "stress_repay": {"2027": 80}})
    d = _dir(tmp_path, monkeypatch, p)
    rows = [{"kind": "CB", "title": "CB 발행결정"}] if cb else [{"kind": "공급계약", "title": "단일판매"}]
    (d / "filings_detail.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    out = estimate.run("X")
    assert out["스트레스_기본"]["이름"].startswith(label)
    md = (d / "estimate_tables.md").read_text(encoding="utf-8")
    assert label in md and (cb or "풋" not in md)


def test_one_off_excluded_key(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    q = pd.DataFrame({"src": ["x CFS"] * 3, "rev": [100.0] * 3, "op": [30.0, 0.0, 0.0], "ni": [1.0] * 3, "ni_ctrl": [1.0] * 3,
                      "equity": [500.0] * 3, "equity_ctrl": [500.0] * 3, "cash": [50.0] * 3}, index=["2026Q1", "2026Q2", "2026Q3"])
    q.to_csv(d / "quarterly.csv")
    plan = {"base_q": "2026Q3", "quarters": ["2026Q4"], "segments": {"A": {"rev": [100], "opm": [0], "why": "x"}},
            "tax_rate": 0.2, "shares": 1_000_000, "bs": {"da_q": 0, "capex_q": [0]}, "one_offs": [{"q": "2026Q1", "op": 26.1, "what": "재고평가 환입", "src": "[D18]"}]}
    (d / "model_plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    a = model.run("X")["annual"]["2026"]
    assert a["op"] == 30 and a["op_ex1"] == pytest.approx(3.9) and a["opm_ex1"] == pytest.approx(0.975, abs=0.01)
    N = facts_calc.build("X")
    assert N["op.2026F"]["v"] == 30 and N["op_ex1.2026F"]["v"] == pytest.approx(3.9)   # 기존 키는 그대로
    assert "재고평가 환입" in N["op_ex1.2026F"]["src"]
    bad = {**plan, "one_offs": [{"q": "2024Q1", "op": 1, "what": "x"}]}
    with pytest.raises(SystemExit):
        model.run("X", bad)


def test_ebitda_ev_roic(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "DATA", tmp_path)
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    mp = _model_files(d)
    (d / "tech.json").write_text(json.dumps({"기준일": "2026-12-07", "종가": 10000, "상장주식수": 1_000_000}), encoding="utf-8")
    m = model.run("X")
    a = m["annual"]["2027"]
    assert a["ebitda"] == pytest.approx(15 + 20)                                     # 영업이익 15 + 감가상각 5×4
    assert a["net_debt_end"] == pytest.approx(30 - (a["cash_end"] - 300), abs=0.01)
    ic0, ic1 = 500 + 30, a["equity_end"] + a["net_debt_end"]
    assert a["roic"] == pytest.approx(15 * 0.8 / ((ic0 + ic1) / 2) * 100, abs=0.01)
    N = facts_calc.build("X")
    ev = 100 + a["net_debt_end"]
    assert N["ebitda.2027F"]["v"] == pytest.approx(35) and N["roic.2027F"]["v"] == pytest.approx(a["roic"], abs=0.01)
    assert N["ev.2027F@2026-12-07"]["v"] == pytest.approx(ev, abs=0.01)
    assert N["ev_ebitda.2027F@2026-12-07"]["v"] == pytest.approx(ev / 35, abs=0.01)
    t = facts_calc.forecast_table(N)
    assert "EV/EBITDA(배)" in t and "ROIC(%)" in t


def test_rights_issue_eps_adjust(tmp_path, monkeypatch):
    """피엠티: 권리락 2026-05-13, 전날 종가 6,800원, 구주 10,819,866주, 신주 9,180,134주 4,095원 → 계수 1.2234, 2025 EPS -2,077 → -1,698(IR협의회)."""
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    q = pd.DataFrame({"src": ["x OFS"] * 2, "rev": [250.0, 250.0], "op": [-1.0, -1.0], "ni": [-1.0, -1.0], "ni_ctrl": [-1.0, -1.0],
                      "equity": [300.0, 600.0], "equity_ctrl": [300.0, 600.0]}, index=["2025Q4", "2026Q4"])
    q.to_csv(d / "quarterly.csv")
    pd.DataFrame({"rev": [252.88], "op": [-203.96], "ni": [-224.77], "ni_ctrl": [-224.77]}, index=pd.Index(["2025"], name="year")).to_csv(d / "annual.csv")
    pd.DataFrame({"날짜": ["2026-05-11", "2026-05-12", "2026-05-13"], "종가": [6990, 6800, 7220],
                  "상장주식수": [10_819_866] * 3}).to_csv(d / "prices.csv", index=False, encoding="utf-8-sig")
    (d / "rights_issues.json").write_text(json.dumps([{"권리락일": "2026-05-13", "발행가": 4095, "신주수": 9_180_134}]), encoding="utf-8")
    (d / "tech.json").write_text(json.dumps({"기준일": "2026-12-07", "종가": 2420, "상장주식수": 20_000_000}), encoding="utf-8")
    (d / "valuation.json").write_text(json.dumps({"asof": "2026-12-07", "year_end": {
        "2025": {"date": "2025-12-30", "mcap": 302.96, "shares": 10_819_866}}}), encoding="utf-8")
    N = facts_calc.build("X")
    assert round(N["eps.2025A"]["v"]) == -2077                                     # 기존 키는 그대로
    assert round(N["eps_adj.2025A"]["v"]) == -1698
    assert N["bps_adj.2025A"]["v"] == pytest.approx(N["bps.2025A"]["v"] / 1.2234, rel=1e-3)
    assert "1033" in N["eps_adj.2025A"]["src"]
    N["rev.2026F"] = {"v": 600}
    assert "| EPS(원) | -1,698 |" in facts_calc.forecast_table(N)


def test_rights_factor_older_than_prices_uses_stockkit(tmp_path, monkeypatch):
    """prices.csv(380일)보다 오래된 권리락은 stockkit 일별 시총(원주가·주식수)으로 전 종가를 찾는다."""
    import valuation
    d = tmp_path / "X"
    d.mkdir()
    pd.DataFrame({"날짜": ["2026-01-02"], "종가": [9000], "상장주식수": [20_000_000]}).to_csv(d / "prices.csv", index=False, encoding="utf-8-sig")
    (d / "rights_issues.json").write_text(json.dumps([{"권리락일": "2024-05-13", "발행가": 4095, "신주수": 9_180_134}]), encoding="utf-8")
    seen = []
    monkeypatch.setattr(valuation, "mcap_on", lambda code, day, back=6: seen.append((code, str(day)[:10])) or
                        {"date": "2024-05-10", "mcap": 6800 * 10_819_866 / 1e8, "shares": 10_819_866})
    f = facts_calc.rights_factors(d)
    assert seen[0] == ("X", "2024-05-12") and f[0][1] == pytest.approx(1.2234, abs=1e-4)   # 권리락 전날부터 거슬러 찾는다


def test_parse_rights_texts():
    import dart_q
    t1 = "권리락 1. 회사명 2. 주권종류 3. 단축코드 4. 기준가(원) 5. 권리락 실시일 6. 사유 피엠티 보통주식 A147760 5,560 2026-05-13 유상증자"
    t2 = "1. 발행예정내역 가. 주식의 종류 기명식 보통주 나. 주식수(주) 9,180,134 2. 확정발행가액(1주당) 가. 확정가액(원) 4,095 나. 1차발행가(원) 4,095"
    assert dart_q.parse_exright(t1) == "2026-05-13"
    assert dart_q.parse_final_price(t2) == (4095, 9_180_134)


def test_ev_includes_net_cash_adj(tmp_path, monkeypatch):
    """덕산네오룩스: 표의 EV가 사채·RCPS·비지배(net_cash_adj)를 빼고 계산돼 본문 EV와 기준이 달랐다."""
    monkeypatch.setattr(model, "DATA", tmp_path)
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    _model_files(d)
    (d / "tech.json").write_text(json.dumps({"기준일": "2026-12-07", "종가": 10000, "상장주식수": 1_000_000}), encoding="utf-8")
    (d / "estimate_plan.json").write_text(json.dumps({"net_cash_adj": {"사채": -40, "비지배(EV에 더함)": -10}}, ensure_ascii=False), encoding="utf-8")
    a = model.run("X")["annual"]["2027"]
    N = facts_calc.build("X")
    assert N["ev.2027F@2026-12-07"]["v"] == pytest.approx(100 + a["net_debt_end"] + 50, abs=0.01)
    assert "net_cash_adj" in N["ev.2027F@2026-12-07"]["src"]

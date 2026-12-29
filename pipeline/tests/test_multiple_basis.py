"""배수를 잰 기준과 곱하는 값의 일치(SNT모티브 2026-12-21: E01·E02·E09·검수 101).
과거 연말 배수는 유통주식(상장 − 자기주식) 시총으로, 목표주가 방법의 배수는 자체 이력 밴드·선행/후행 기준과 맞는지 경고한다."""
import json

import pytest

import facts_calc
import valuation

ASOF = "2026-12-18"


@pytest.fixture
def base(tmp_path, monkeypatch):
    b = tmp_path / "999999"
    b.mkdir()
    qs = [f"2025Q{i}" for i in (1, 2, 3, 4)] + ["2026Q1", "2026Q2", "2026Q3"]
    (b / "quarterly.csv").write_text("q,src,rev,op,opm,ni,ni_ctrl,equity,equity_ctrl,net_debt\n"
                                     + "\n".join(f"{q},dartlab CFS,250,25,10,20,20,500,500,-200" for q in qs), encoding="utf-8")
    (b / "annual.csv").write_text("year,rev,op,ni,ni_ctrl\n2024,1000,100,80,80\n2025,1000,100,80,80\n", encoding="utf-8")
    (b / "tech.json").write_text(json.dumps({"기준일": ASOF, "종가": 10000, "상장주식수": 10_000_000}), encoding="utf-8")
    monkeypatch.setattr(facts_calc, "DATA", tmp_path)
    return b


def _val(b, treasury=None):
    e = {"date": "2025-12-30", "mcap": 1000, "shares": 1_000_000}
    if treasury is not None:
        e["treasury"] = treasury
    (b / "valuation.json").write_text(json.dumps({"asof": ASOF, "year_end": {"2025": e}}), encoding="utf-8")


def test_year_end_multiples_use_float_shares(base):
    """자기주식 20만 주(20%)면 연말 시총 1,000억 → 유통 800억. PER·PBR·EPS·BPS 모두 유통주식으로, EV는 순현금을 뺀다."""
    _val(base, treasury=200_000)
    N = facts_calc.build("999999")
    assert N["per.2025A"]["v"] == 10.0 and N["pbr.2025A"]["v"] == 1.6       # 800 ÷ 80, 800 ÷ 500
    assert N["eps.2025A"]["v"] == 10000 and N["bps.2025A"]["v"] == 62500     # 80억 ÷ 80만 주
    assert N["ev.2025A"]["v"] == 600 and N["ev_ebit.2025A"]["v"] == 6.0       # 800 + (−200), ÷ 영업이익 100
    assert "유통주식" in N["per.2025A"]["src"] and "자기주식 200,000주" in N["per.2025A"]["src"]


def test_ev_nopat_history_needs_tax_rate(base):
    _val(base, treasury=200_000)
    assert "ev_nopat.2025A" not in facts_calc.build("999999")
    (base / "model_plan.json").write_text(json.dumps({"tax_rate": 0.2}), encoding="utf-8")
    (base / "model.json").write_text(json.dumps({"annual": {}}), encoding="utf-8")
    assert facts_calc.build("999999")["ev_nopat.2025A"]["v"] == 7.5            # 600 ÷ (100 × 0.8)


def test_year_end_without_treasury_warns(base, capsys):
    """자기주식 수를 못 받은 valuation.json(옛 파일)은 상장주식 기준 그대로 + 경고."""
    _val(base)
    N = facts_calc.build("999999")
    assert N["per.2025A"]["v"] == 12.5
    assert "[경고]" in capsys.readouterr().out


def test_treasury_shares_from_opendart(monkeypatch):
    """사업보고서 '주식의 총수 현황'(stockTotqySttus) 보통주 자기주식 수. '-'는 0, 못 받은 해는 빠진다."""
    rows = {"2024": [{"se": "보통주", "tesstk_co": "2,706,000"}, {"se": "합계", "tesstk_co": "2,706,000"}],
            "2025": [{"se": "보통주", "tesstk_co": "-"}]}

    class R:
        def __init__(self, y):
            self.y = y

        def json(self):
            return {"status": "000", "list": rows[self.y]} if self.y in rows else {"status": "013", "message": "조회된 데이타가 없습니다."}
    monkeypatch.setenv("DART_API_KEY", "x")
    monkeypatch.setattr(valuation.requests, "get", lambda url, params, timeout: R(params["bsns_year"]))
    assert valuation.treasury_shares("00398792", ["2023", "2024", "2025"]) == {"2024": 2706000, "2025": 0}


def _target(b, methods, calc=None):
    (b / "model_plan.json").write_text("{}", encoding="utf-8")
    (b / "model.json").write_text(json.dumps({"annual": {y: {"rev": 1500, "op": 200, "opm": 13.3, "ni_ctrl": 150, "eps": 1500, "bps_end": 6500, "확정분기": 0}
                                                         for y in ("2026", "2027")}}), encoding="utf-8")
    (b / "kpi_plan.json").write_text(json.dumps({"target": {"year": 2027, "why": "이유", "methods": methods}}), encoding="utf-8")
    if calc:
        (b / "calc_plan.json").write_text(json.dumps(calc), encoding="utf-8")


def _per(mults, **kw):
    return {"method": "PER", "weight": 1, "metric": "eps", **kw,
            "cases": {c: {"multiple": m} for c, m in zip(facts_calc.CASES, mults)}}


def test_multiple_outside_own_history_warns(base, capsys):
    """'history': 'per' — 자체 연말 PER 이력(10배 하나 → 밴드 10~10)을 벗어난 배수는 경고. 목표주가는 그대로 낸다."""
    _val(base, treasury=200_000)
    _target(base, [_per((10, 10, 12), history="per")])
    N = facts_calc.build("999999")
    out = capsys.readouterr().out
    assert N["target.강세@2026-12-18"]["v"] == 18000
    assert "강세" in out and "12배" in out and "per" in out and "기본" not in out


def test_trailing_multiple_on_forecast_year_warns(base, capsys):
    """'basis': '후행'(TTM·그해 실적으로 잰 배수)을 기준일 다음 해(2027년) 예상 EPS에 곱하면 경고, 기준일 해(2026년)면 조용."""
    _val(base, treasury=200_000)
    _target(base, [_per((9, 10, 11), basis="후행")])
    facts_calc.build("999999")
    assert "후행" in capsys.readouterr().out
    _target(base, [_per((9, 10, 11), basis="후행", year=2026)])
    facts_calc.build("999999")
    _target(base, [_per((9, 10, 11), basis="선행")])
    facts_calc.build("999999")
    _target(base, [_per((9, 10, 11))])   # 키가 없으면 지금과 같다(경고 없음)
    facts_calc.build("999999")
    assert "후행" not in capsys.readouterr().out


def test_value_method_reads_multiple_from_calc_plan_term(base, capsys):
    """총액형(사업별 합산)은 'term'으로 calc_plan 항 이름을 주면 그 배수를 자체 EV/EBIT 이력(6배)과 견준다."""
    _val(base, treasury=200_000)
    calc = {f"sotp.{c}": {"식": "op * m", "단위": "억원", "항": {"op": "op.2026F", "m": {"v": m, "src": "[D01]"}}}
            for c, m in zip(facts_calc.CASES, (6, 6, 9))}
    sotp = {"method": "사업별 합산", "weight": 1, "year": 2026, "history": "ev_ebit", "term": "m",
            "cases": {c: {"value_key": f"calc.sotp.{c}"} for c in facts_calc.CASES}}
    _target(base, [sotp], calc)
    facts_calc.build("999999")
    out = capsys.readouterr().out
    assert "강세" in out and "9배" in out and "ev_ebit" in out


def _sotp(b, 식, 항, **kw):
    _val(b, treasury=200_000)
    calc = {f"x.{c}": {"식": 식, "단위": "억원", "항": 항} for c in facts_calc.CASES}
    _target(b, [{"method": "사업별 합산", "weight": 1, "year": 2027, "term": "m", **kw,
                 "cases": {c: {"value_key": f"calc.x.{c}"} for c in facts_calc.CASES}}], calc)
    facts_calc.build("999999")


@pytest.mark.parametrize("cash", ["net_debt.2026F", {"v": 1333, "src": "W02 별도 현금및현금성자산"}])
def test_cash_added_on_market_cap_multiple_warns(base, capsys, cash, monkeypatch):
    """시가총액으로 잰 배수(PER)에 현금을 따로 더하면 두 번 센다(하이브 E03·에스엠 E03 2026-12-28)."""
    real = facts_calc.calc_plan
    monkeypatch.setattr(facts_calc, "calc_plan", lambda b, N, put: (N.setdefault("net_debt.2026F", {"v": -200, "unit": "억원", "src": "t"}), real(b, N, put))[1])
    terms = {"n": "ni_ctrl.2027F", "m": {"v": 21, "src": "[R721-p10] 4사 PER"}, "c": cash}
    _sotp(base, "n * m + c", terms, multiple_of="시가총액")
    assert "두 번" in capsys.readouterr().out
    _sotp(base, "n * m + c", terms)                      # 무엇으로 쟀는지 안 적으면 적으라고 한다
    assert "multiple_of" in capsys.readouterr().out
    _sotp(base, "n * m + c", terms, multiple_of="EV")    # EV로 잰 배수면 현금을 더하는 것이 맞다
    _sotp(base, "n * m", {k: terms[k] for k in "nm"})    # 현금 항이 없으면 묻지 않는다
    out = capsys.readouterr().out
    assert "두 번" not in out and "multiple_of" not in out


def test_multiple_equal_to_current_warns(base, capsys):
    """기본 배수가 지금 주가의 배수(종가 10,000 ÷ 2027년 EPS 1,500 = 6.67배)와 3% 안이면 경고(에스엠 E01·하이브 E02)."""
    _val(base, treasury=200_000)
    _target(base, [_per((5, 6.6, 8))])
    facts_calc.build("999999")
    assert "현재가로 되돌아" in capsys.readouterr().out
    _target(base, [_per((6.6, 9, 12))])   # 기본만 본다
    facts_calc.build("999999")
    assert "현재가로 되돌아" not in capsys.readouterr().out

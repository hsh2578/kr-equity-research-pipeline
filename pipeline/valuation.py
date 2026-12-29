"""Valuation 계산(IR협의회 순서: 현재 배수 → 밴드 위치 → 피어 대비 할인/할증). 판단 문장은 작성자가, 숫자는 여기서.

    python valuation.py 062040   → data/{코드}/valuation.json, charts/30_pbr_band.png

밴드: 최근 5년 월말 실제 시가총액(stockkit mcap_daily) ÷ (최근 4분기 지배순이익 | 지배주주지분). 분기 값은 분기말 45일(4분기 90일) 뒤부터 쓴다(공시 시차).
  4분기 합은 같은 재무제표 기준·연속 분기만(dart_q 규칙). 밴드 위치 = 지금 배수가 5년 월말 값 중 몇 %보다 높은가.
피어: kpi_plan.json peers의 최근 4분기 PER·PBR 중위값. 할인율 = 1 − 자사/피어 중위(+면 할인, −면 할증).
kpi_plan.json valuation.method(없으면 band): runway(적자 바이오 — 현금 소진 분기·PSR·피어 시총) · nav(지주 — 지분율은 애널리스트가 공시에서). 밴드·피어 위에 덧붙인다.
"""
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests

DATA = Path(__file__).resolve().parent / "data"


def _qend(q):
    y, n = int(q[:4]), int(q[-1])
    return pd.Timestamp(y, 3 * n, 1) + pd.offsets.MonthEnd(0)


def band_series(q, mc):
    """월말 PER(TTM)·PBR 시계열. q = quarterly.csv, mc = 월말 시가총액(억원, 그 시점 실제 주식수).
    분모는 지배 기준(ni_ctrl·equity_ctrl, 없으면 총계 — peers.py와 같은 기준). 분기 값은 분기말 45일(4분기는 사업보고서 90일) 뒤부터."""
    q = q.copy()
    ni_c = "ni_ctrl" if "ni_ctrl" in q and q.ni_ctrl.notna().any() else "ni"
    eq_c = "equity_ctrl" if "equity_ctrl" in q and q.equity_ctrl.notna().any() else "equity"
    basis = q.src.astype(str).str.split().str[-1]
    seq = pd.Series([int(i[:4]) * 4 + int(i[-1]) for i in q.index], index=q.index)
    ok = basis.eq(basis.shift(3)) & basis.eq(basis.shift(2)) & basis.eq(basis.shift(1)) & (seq - seq.shift(3)).eq(3)
    q["ni_ttm"] = q[ni_c].rolling(4, min_periods=4).sum().where(ok)
    q["avail"] = [_qend(i) + timedelta(days=90 if i.endswith("Q4") else 45) for i in q.index]
    rows = []
    for d, m in mc.items():
        known = q[q.avail <= d]
        if not len(known):
            continue
        ni, eq = known.ni_ttm.dropna(), known[eq_c].dropna()
        rows.append({"date": d, "per": m / ni.iloc[-1] if len(ni) and ni.iloc[-1] > 0 else np.nan,
                     "pbr": m / eq.iloc[-1] if len(eq) and eq.iloc[-1] > 0 else np.nan,
                     "thin": bool(len(eq)) and eq.iloc[-1] < THIN * eq.iloc[-20:].max()})
    return pd.DataFrame(rows, columns=["date", "per", "pbr", "thin"]).set_index("date").astype({"thin": bool})


# 자본 급감 구간: 그 달에 쓰는 지배주주지분이 그때까지 공시된 최근 5년(20분기) 최대의 25% 미만이면 PBR 밴드 통계에서 뺀다.
# 근거: 자본이 쪼그라든 달의 PBR은 주가가 아니라 분모 때문에 뛴다 — 피엠티 2026-03~07월 자본 88.7~101억(5년 최대 557억의 16~18%)
#   → PBR 3.9~8.5배, 그 앞뒤는 0.7~1.7배라 최고값 8.5배가 밴드를 왜곡했다. 상장 규정의 자본잠식률 50%(관리종목)는 자본금이
#   필요한데 quarterly.csv에 없어 '5년 최대 대비'로 대신한다. 25%: 줄었지만 PBR이 정상 범위인 분기(피엠티 2025Q3 193억 = 35%,
#   PBR 1.4배)는 남기고 잠식 직전 분기만 뺀다. 이상치(중위의 n배) 규칙은 진짜 재평가 구간까지 지워 쓰지 않는다.
THIN = 0.25
THIN_RULE = "지배주주지분이 그 시점 최근 5년(20분기) 최대의 25% 미만인 달은 PBR 밴드 통계에서 제외(자본 급감으로 배수 왜곡)"


def pbr_stats(bs):
    """PBR 밴드 통계 — 자본 급감 달(thin)을 뺀다. 지금 값(now)은 그대로 두고, 지금 달이 그 구간이면 now_thin."""
    st = stats(bs.pbr.where(~bs.thin), bs.pbr.iloc[-1] if len(bs) else np.nan)
    if st:
        st.update({"excluded_months": int((bs.thin & bs.pbr.notna()).sum()), "rule": THIN_RULE,
                   "excluded": [d.strftime("%Y-%m") for d in bs.index[bs.thin & bs.pbr.notna()]]})
        if bool(bs.thin.iloc[-1]):
            st["now_thin"] = True
    return st


def stats(s, now):
    s = s.dropna()
    if len(s) < 24 or pd.isna(now):  # 2년 미만이면 밴드를 내지 않는다(상장 초기)
        return None
    past = s.iloc[:-1]  # 백분위는 지금 달을 뺀 과거와 비교
    return {"now": round(float(now), 2), "min": round(float(s.min()), 2), "median": round(float(s.median()), 2),
            "max": round(float(s.max()), 2), "pct": round(float((past < now).mean() * 100), 1), "months": int(len(s)),
            "short": len(s) < 36}  # 36개월 미만은 '참고'(상장 초기 구간이 기준이 된다)


def _ttm_rev(q):
    """최근 연속 4분기 매출 합(같은 재무제표 기준). 아니면 None — facts_calc psr.TTM과 같은 규칙."""
    rv = q.dropna(subset=["rev"]).tail(4) if "rev" in q else q.iloc[:0]
    sq = [int(x[:4]) * 4 + int(x[-1]) for x in rv.index]
    return float(rv.rev.sum()) if len(rv) == 4 and sq[-1] - sq[0] == 3 and rv.src.astype(str).str.split().str[-1].nunique() == 1 else None


def runway(q, mcap):
    """적자 바이오·초기 기업: 버틸 분기 수 = (현금 + 단기금융상품 + 유동 FVPL — dart_q liquid와 같은 묶음, 있는 열만) ÷ 최근 4분기 평균 소진액.
    소진액 = −(영업활동현금흐름 − 설비투자). 평균이 소진이 아니면(≤0) 분기 수는 None. PSR = 시총 ÷ TTM 매출(0·미확정이면 None)."""
    cols = [c for c in ("cash", "st_dep", "st_fvpl") if c in q]
    last = q.iloc[-1] if "cash" in q and len(q) and pd.notna(q.cash.iloc[-1]) else None   # 비면 옛 분기 현금으로 대신하지 않는다
    cash = float(last[cols].fillna(0).sum()) if last is not None else None
    f = q.dropna(subset=["cfo"]).tail(4) if "cfo" in q else q.iloc[:0]
    capex = f.capex if "capex" in f else pd.Series(float("nan"), index=f.index)
    known = len(f) == 4 and capex.notna().all()   # 설비투자가 빈 분기를 0으로 보면 버틸 기간이 부풀려진다
    burn = float((capex - f.cfo).mean()) if known else None
    rev = _ttm_rev(q)
    out = {"cash": cash, "cash_cols": cols, "cash_q": last.name if last is not None else None,
           "burn_q": round(burn, 2) if burn is not None else None, "burn_quarters": list(f.index),
           "quarters": round(cash / burn, 2) if cash is not None and burn and burn > 0 else None,
           "psr": round(mcap / rev, 2) if rev and rev > 0 else None, "rev_ttm": rev}
    # 기술이전 선급금 같은 일회성 유입 분기(영업현금흐름 − 설비투자 > 0)를 뺀 소진도 따로 — 평균이 유입에 묻혀 버틸 기간이 부풀지 않게
    b = capex - f.cfo if known else pd.Series(dtype=float)
    inflow, rest = list(b[b < 0].index), b[b >= 0]
    ex = float(rest.mean()) if inflow and len(rest) and rest.mean() > 0 else None
    out.update(inflow_quarters=inflow, burn_q_ex=round(ex, 2) if ex else None,
               quarters_ex=round(cash / ex, 2) if ex and cash is not None else None)
    out["note"] = ("최근 4분기 소진이 아님(영업현금흐름 − 설비투자 ≥ 0) — 버틸 분기 수 해당 없음" if burn is not None and burn <= 0
                   else "현금흐름·설비투자 4분기가 다 있지 않음 — 계산 안 함" if burn is None else "소진액 = −(영업활동현금흐름 − 설비투자), 최근 4분기 평균")
    return out


def nav(vp, q, hold_mc, sub_mc):
    """지주 NAV = Σ 상장 자회사 시총 × 지분율 + Σ 비상장(애널리스트 값) + 순현금. 할인율 = 1 − 지주 시총/NAV.
    순현금: kpi_plan valuation.net_cash(별도 기준, 애널리스트가 공시에서) → 없으면 quarterly.csv 마지막 −net_debt(OFS면 별도, 아니면 연결).
    과거 할인율: 지금 지분율·비상장 값·순현금이 그대로였다고 가정하고 최근 3년 월말 시총으로."""
    lst = [{**x, "mcap": round(float(sub_mc[x["code"]].iloc[-1]), 2),
            "value": round(float(sub_mc[x["code"]].iloc[-1]) * x["stake"] / 100, 2)} for x in vp.get("listed", [])]
    unl = sum(float(x["value"]) for x in vp.get("unlisted", []))
    if vp.get("net_cash"):
        nc, basis = float(vp["net_cash"]["value"]), f"별도 순현금(kpi_plan, {vp['net_cash'].get('src', '')})"
    else:
        r = q.iloc[-1]
        if pd.isna(r.net_debt):   # 옛 분기 순현금을 조용히 쓰지 않는다
            raise SystemExit(f"[중단] {r.name} 순차입금이 빈칸 — 주석 '차입금'에서 확인해 kpi_plan valuation.net_cash에 적는다")
        sep = str(r.get("src", "")).split()[-1:] == ["OFS"]
        nc, basis = -float(r.net_debt), f"{'별도 순현금' if sep else '연결 순차입금 차감(별도 값 없음)'} {r.name}({r.get('src', '')})"
    total = sum(x["value"] for x in lst) + unl + nc
    now = float(hold_mc.iloc[-1])
    out = {"listed": lst, "listed_total": round(sum(x["value"] for x in lst), 2), "unlisted": vp.get("unlisted", []),
           "unlisted_total": round(unl, 2), "net_cash": round(nc, 2), "net_cash_basis": basis, "hold_mcap": round(now, 2),
           "total": round(total, 2), "discount_%": round((1 - now / total) * 100, 2) if total > 0 else None,
           "note": "과거 할인율은 지금과 같은 지분율·비상장 가치·순현금을 가정하고 상장 자회사·지주 월말 시총만 바꿔 계산(최근 3년)"}
    df = pd.concat({"hold": hold_mc, **{x["code"]: sub_mc[x["code"]] for x in lst}}, axis=1).dropna()
    df = df[df.index >= df.index[-1] - pd.DateOffset(years=3)] if len(df) else df
    if len(df) and total > 0:
        navs = sum(df[x["code"]] * x["stake"] / 100 for x in lst) + unl + nc
        disc = (1 - df.hold / navs) * 100
        st = stats(disc, disc.iloc[-1])
        out["history"] = {**st, "avg": round(float(disc.mean()), 2)} if st else None
    return out


def fill_unlisted(mc, sh):
    """무상증자·액면분할의 권리락은 지났는데 새 주식이 아직 상장되지 않은 달 — 주가만 1/k로 떨어져 시총이 k분의 1로 잡힌다.
    다음 달 주식수가 k배(1.5배 이상)이고 이달 주가가 이미 전달의 약 1/k이면 시총에 k를 곱한다(유상증자는 주가가 그만큼 떨어지지 않아 걸리지 않는다)."""
    px = mc / sh
    for a, b, c in zip(mc.index, mc.index[1:], mc.index[2:]):
        k = sh[c] / sh[b]
        if k >= 1.5 and px[b] / px[a] < 1.15 / k:
            mc[b] *= k
    return mc


def month_mcap(code, asof, years=5):
    """월말 실제 시가총액(억원). stockkit market.mcap_daily(그날 주식수 × 원주가) — 수정주가 × 현재 주식수는 증자·CB 전환 종목에서 과거 시총을 부풀린다."""
    import stockkit as sk
    a = pd.Timestamp(asof)
    out, sh = {}, {}
    for me in pd.date_range(a - pd.DateOffset(years=years), a, freq="BME").append(pd.DatetimeIndex([a])):
        r = mcap_on(code, me)
        if r:
            out[me], sh[me] = r["mcap"], r["shares"]
    return fill_unlisted(pd.Series(out, dtype=float).sort_index(), pd.Series(sh, dtype=float).sort_index())


def mcap_on(code, day, back=6):
    """그날(휴장이면 앞 영업일) KRX 시가총액(억원)·상장주식수. 없으면 None."""
    import stockkit as sk
    for b in range(back):
        d = (pd.Timestamp(day) - pd.Timedelta(days=b)).date().isoformat()
        m = sk.market.mcap_daily(d)
        r = m[m.code == code] if len(m) else m
        if len(r):
            return {"date": d, "mcap": float(r.mcap.iloc[0]) / 1e8, "shares": float(r.shares.iloc[0])}
    return None


def split_factors(code, year_end):
    """연말마다 'adj' = 그날 원주가(시총 ÷ 주식수) ÷ 지금 기준 수정주가 — 그 뒤 무상증자·액면분할이 있었으면 1보다 크다. 못 받으면 붙이지 않는다."""
    import stockkit as sk
    days = [r["date"] for r in year_end.values()]
    if not days:
        return
    try:
        p = sk.prices.daily(code, min(days), max(days))
    except Exception as e:
        print(f"[경고] 수정주가를 못 받아 과거 EPS·BPS의 무상증자·액면분할 조정을 못 했다({type(e).__name__})")
        return
    px = dict(zip(pd.to_datetime(p["date"]).dt.strftime("%Y-%m-%d"), p["close"]))
    for r in year_end.values():
        if px.get(r["date"]):
            r["adj"] = round(r["mcap"] * 1e8 / r["shares"] / float(px[r["date"]]), 4)


def treasury_shares(corp, years):
    """연말 자기주식 수 {연도: 주} — OpenDART 사업보고서 '주식의 총수 현황'(stockTotqySttus) 보통주 행(없으면 합계)의 tesstk_co. '-'는 0, 못 받은 해는 빠진다.
    facts_calc.yearly가 연말 시총·EPS·BPS를 유통주식(상장 − 자기주식)으로 잰다(SNT모티브 2026-12-21 검수 101: 자기주식 18.5% 포함 시총으로 EV/NOPAT 이력을 쟀다)."""
    out = {}
    for y in years:
        try:
            r = requests.get("https://opendart.fss.or.kr/api/stockTotqySttus.json", timeout=30, params={
                "crtfc_key": os.environ["DART_API_KEY"], "corp_code": corp, "bsns_year": str(y), "reprt_code": "11011"}).json()
        except Exception as e:  # 네트워크 실패는 그해만 빼고 facts_calc가 경고한다
            print(f"[경고] {y}년 자기주식 수를 못 받았다({type(e).__name__})")
            continue
        rows = {x.get("se"): x for x in r.get("list", [])}
        x = rows.get("보통주") or rows.get("합계")
        if r.get("status") == "000" and x:
            t = str(x.get("tesstk_co", "")).replace(",", "").strip()
            out[str(y)] = int(t) if t.isdigit() else 0
    return out


def own_consensus(code, asof):
    """대상 종목의 네이버 컨센서스 {fwd_per, fwd_year} — 피어와 같이 기준일로 고정한다(peers._domestic와 같은 저장소).
    처음 받은 값을 data/_peer_snapshot/consensus_{코드}_{기준일}.json에 두고 같은 기준일 재실행은 그 값을 쓴다.
    컨센 스냅샷은 조회일 값이라 기준일에서 3일 넘게 지난 첫 조회는 받지 않는다(재현 불가)."""
    import peers as P
    key = f"consensus_{code}"
    snap = P._load_snapshot(key, asof)
    if snap is not None:
        return snap or None
    s = {}
    if date.fromisoformat(asof) >= date.today() - timedelta(days=3):
        try:
            import stockkit as sk
            r = sk.consensus.snapshot(code).iloc[0]
            s = {"fwd_per": None if pd.isna(r["fwd_per"]) else float(r["fwd_per"]), "fwd_year": str(r.get("fwd_year") or "")[:4] or None}
        except Exception as e:  # 컨센 없음은 정상 — 빈 값도 저장해 재실행이 같은 답을 내게 한다
            print(f"[예상 PER] 자사 컨센서스 없음: {type(e).__name__}")
    P._save_snapshot(key, asof, s)
    return s or None


def forward(base, code, peers, mcap, asof=None):
    """예상 PER 비교: 피어 PER(E) 중 가장 많은 추정 연도 하나만 쓴다(연도가 다르면 섞지 않는다).
    자사 예상 PER = 지금 시총 ÷ 그 연도 지배순이익 — 우리 모델(model.json) 먼저, 없으면 자사 컨센서스(같은 연도일 때만). 둘 다 없으면 비교하지 않는다."""
    if "PER(E)" not in peers:
        return {}
    f = peers.dropna(subset=["PER(E)"])
    f = f[f["E연도"].notna()]
    if not len(f):
        return {}
    y = f["E연도"].value_counts().index[0]
    f = f[f["E연도"] == y]
    own, src = None, None
    m = base / "model.json"
    if m.exists() and (base / "model_plan.json").exists():
        a = json.loads(m.read_text(encoding="utf-8"))["annual"].get(str(y))
        if a and a.get("ni_ctrl", 0) > 0:
            own, src = mcap / a["ni_ctrl"], "우리 추정(model.py)"
    if own is None:
        s = own_consensus(code, asof) if asof else None
        if s and str(s.get("fwd_year") or "")[:4] == str(y) and s.get("fwd_per") is not None:
            own, src = float(s["fwd_per"]), "컨센서스(네이버)"
    med = float(f["PER(E)"].median())
    return {"per_fwd_year": str(y), "per_fwd_n": int(len(f)), "per_fwd_names": list(f["종목명"]),
            "per_fwd_range": [round(float(f["PER(E)"].min()), 2), round(float(f["PER(E)"].max()), 2)], "per_fwd_median": round(med, 2),
            "own_per_fwd": round(own, 2) if own else None, "own_per_fwd_src": src,
            "discount_per_fwd_%": round((1 - own / med) * 100, 1) if own else None}


def run(code, mc=None, peers=None):
    base = DATA / code
    t = json.loads((base / "tech.json").read_text(encoding="utf-8"))
    asof = t["기준일"]
    q = pd.read_csv(base / "quarterly.csv", index_col=0)
    mc = month_mcap(code, asof) if mc is None else mc
    if not len(mc):
        raise SystemExit("[중단] 월말 시가총액을 못 받았다(stockkit market.mcap_daily)")
    from facts_calc import mcap as mcap_now
    if t.get("종가") and mcap_now(t):
        # 지금(기준일) 시총은 numbers.json pbr@·mcap@(facts_calc)과 같은 식: tech.json 종가 × 상장주식수.
        # KRX mcap_daily는 기준일 자료가 아직 없으면 앞 영업일 값을 줘서(피엠티 12-04 490억 vs 12-07 484억) PBR 1.06 vs 1.05로 갈렸다.
        # 밴드 위치·피어 할인·예상 PER 모두 이 값으로 계산된다
        mc = mc.copy()
        mc[pd.Timestamp(asof)] = mcap_now(t)
        mc = mc.sort_index()
    bs = band_series(q, mc)
    out = {"asof": asof, "mcap_basis": "월말 실제 시가총액(그 시점 상장주식수, 자사주 포함). 기준일은 tech.json 종가×상장주식수(numbers.json과 같은 값)",
           "denominator": "지배순이익 4분기·지배주주지분(없으면 총계)",
           "per_ttm": stats(bs.per, bs.per.iloc[-1] if len(bs) else np.nan),
           "pbr": pbr_stats(bs)}
    kp = base / "kpi_plan.json"
    plan = json.loads(kp.read_text(encoding="utf-8")) if kp.exists() else {}
    vp = plan.get("valuation") or {}
    method = vp.get("method", "band")  # band = 밴드·피어만(기존 그대로). runway·nav는 그 위에 덧붙인다
    if method not in ("band", "runway", "nav"):
        raise SystemExit(f"[중단] kpi_plan.json valuation.method '{method}' — band·runway·nav 중 하나만 쓴다(형식은 kpi_check.py 상단)")
    if method != "band":
        out["method"] = method
    if method == "runway":
        out["runway"] = runway(q, float(mc.iloc[-1]))
    elif method == "nav":
        out["nav"] = nav(vp, q, mc, {x["code"]: month_mcap(x["code"], asof, years=3) for x in vp.get("listed", [])})
    full = None
    if peers is None:
        codes = plan.get("peers", [])  # 국내 코드 + 수동 행(해외, 증권사 표 인용)
        if codes:
            try:
                import peers as P
                full = P.peer_table(codes, asof)
                (base / "peers.md").write_text(P.to_md(full), encoding="utf-8")  # {{table:peers}} 원천(도표 계획과 무관하게)
                peers = full[["종목명", "PER", "PER(E)", "E연도", "PBR"]]
            except Exception as e:  # 피어 조회 실패는 기록하고 비교만 뺀다(판정어 검사는 numbers.json에 피어 키가 없으면 건너뛴다)
                out["peer_error"] = f"{type(e).__name__}: {e}"
                print(f"[피어 실패] {out['peer_error']}")
    if peers is not None and len(peers):
        pm = {k: float(peers[k].dropna().median()) if peers[k].notna().any() else None for k in ("PER", "PBR")}
        last = bs.iloc[-1] if len(bs) else pd.Series(dtype=float)  # 지금 배수는 밴드 길이(24개월)와 무관, 피어와 같은 지배 기준
        own = {k: float(last[k.lower()]) if k.lower() in last and pd.notna(last[k.lower()]) else None for k in ("PER", "PBR")}
        out["peer"] = {"n": int(len(peers)), "names": list(peers["종목명"]), "basis": "최근 4분기, 지배순이익·지배주주지분",
                       **{f"{k.lower()}_range": [round(float(peers[k].min()), 2), round(float(peers[k].max()), 2)] if pm[k] else None for k in pm},
                       **{f"{k.lower()}_median": round(v, 2) if v else None for k, v in pm.items()},
                       **{f"discount_{k.lower()}_%": round((1 - own[k] / pm[k]) * 100, 1) if own[k] and pm[k] else None for k in pm}}
        out["peer"].update(forward(base, code, peers, float(mc.iloc[-1]), asof))
    if "runway" in out and full is not None and len(full):  # 적자 기업은 배수 대신 피어 시총·PSR과 견준다
        ps = full["PSR"].dropna()
        out["runway"]["peer_mcap"] = [{"name": n, "mcap": round(float(m), 0)} for n, m in zip(full["종목명"], full["시총_억"]) if pd.notna(m)]
        out["runway"]["peer_psr_median"] = round(float(ps.median()), 2) if len(ps) else None
    if (base / "annual.csv").exists():  # 연말 시총·주식수 — 확정 연도 EPS·BPS·PER·PBR(Forecast 표)
        out["year_end"] = {str(y): r for y in pd.read_csv(base / "annual.csv", index_col=0).index
                           if str(y) < asof[:4] and (r := mcap_on(code, f"{y}-12-31", back=10))}
        split_factors(code, out["year_end"])
        mf = base / "meta.json"
        corp = json.loads(mf.read_text(encoding="utf-8")).get("corp_code") if mf.exists() else None
        if corp:
            from env_loader import load_env
            load_env()
            for y, n in treasury_shares(corp, list(out["year_end"])).items():
                out["year_end"][y]["treasury"] = n
    (base / "valuation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if out["pbr"]:
        plot(base, bs, out["pbr"], asof)
    return out


def plot(base, bs, st, asof):
    import charts  # 리포트 도표 서식(글꼴·색·크기)을 그대로 쓴다
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(charts.SIZE["body"][0] * charts.CM, charts.SIZE["body"][1] * charts.CM))
    ax.plot(bs.index, bs.pbr.where(~bs.thin), color=charts.NAVY, lw=1.6)  # 자본 급감 달은 선을 끊는다(통계에서도 뺐다)
    for k, lab, va in (("max", "최고", "center"), ("median", "중위", "bottom"), ("min", "최저", "top")):  # 축 오른쪽 밖 — 안에 두면 선과 겹친다
        ax.axhline(st[k], color="#BFBFBF", lw=0.8, ls="--")
        ax.text(1.005, st[k], f"{lab} {st[k]:.1f}배", transform=ax.get_yaxis_transform(), va=va, fontsize=6.5, color=charts.TXT)
    ax.set_title("PBR 밴드(배, 월말)", loc="left", fontsize=8)
    if st.get("excluded_months"):
        ex = st["excluded"]
        ax.text(1, 1.01, f"자본 급감 {ex[0]}~{ex[-1]} {st['excluded_months']}개월 제외", transform=ax.transAxes,
                ha="right", va="bottom", fontsize=6, color=charts.TXT)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    (base / "charts").mkdir(exist_ok=True)
    fig.tight_layout()
    fig.savefig(base / "charts" / "30_pbr_band.png", facecolor="white")
    (base / "charts" / "30_pbr_band.json").write_text(json.dumps({"src": f"자료: DART, KRX(수정주가), {asof} 기준 계산", "size": list(charts.SIZE["body"])}, ensure_ascii=False), encoding="utf-8")
    plt.close(fig)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(run(sys.argv[1]), ensure_ascii=False, indent=1))

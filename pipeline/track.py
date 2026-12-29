"""추정 적중 추적(종목 공통): 리포트를 낼 때 우리 기본 추정과 컨센서스를 output/track.csv에 적어 두고,
실적이 공시돼 annual.csv에 그 해가 생기면 실제 값과 SMAPE(대칭 오차율)를 채운다.

    python track.py            → 실제를 채우고 표 출력
    python track.py 062040     → 그 종목의 지금 추정을 기록한 뒤 표 출력

snapshot(code): estimates.json 시나리오.기본의 매출·영업이익(연도는 estimate_plan.json years)을 행으로 쓴다.
    컨센서스는 consensus_est.json(연도별)에서, 없으면 consensus.json의 올해(fiscal_year) now 값. 없는 해는 빈칸.
    같은 (코드, 기준일, 연도, 지표)는 덮어쓴다.
update(): annual.csv에 실제가 있는 행을 채워 저장하고, 우리·컨센서스 SMAPE 열을 붙인 표를 돌려준다.
    SMAPE = |추정-실제| / ((|추정|+|실제|)/2) × 100
"""
import json
import sys
from pathlib import Path

import pandas as pd

H = Path(__file__).resolve().parent
DATA = H / "data"
TRACK = H / "output" / "track.csv"
KEY = ["코드", "기준일", "연도", "지표"]
COLS = ["코드", "종목", "기준일", "연도", "지표", "우리 기본", "컨센서스", "실제"]
METRICS = {"매출": ("rev", "revenue", "매출액"), "영업이익": ("op", "operating_income", "영업이익")}  # annual 열, consensus_est 키, consensus 행


def _j(p, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _load():
    if not TRACK.exists():
        return pd.DataFrame(columns=COLS)
    return pd.read_csv(TRACK, dtype={"코드": str, "기준일": str}, encoding="utf-8-sig")


def _save(t):
    TRACK.parent.mkdir(parents=True, exist_ok=True)
    t[COLS].to_csv(TRACK, index=False, encoding="utf-8-sig")


def _consensus(base, year, metric):
    _, est_key, row = METRICS[metric]
    v = (_j(base / "consensus_est.json", {}).get(est_key) or {}).get(f"{year}/12(E)")
    if v is None:
        c = _j(base / "consensus.json", {})
        if str(c.get("fiscal_year", ""))[:4] == str(year):
            v = (c.get("rows", {}).get(row) or {}).get("now")
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def snapshot(code):
    base = DATA / code
    est = _j(base / "estimates.json")
    if not est:
        return
    sc, asof = est["시나리오"]["기본"], est["기준일"]
    years = _j(base / "estimate_plan.json", {}).get("years") or [int(asof[:4]) + 1 + i for i in range(len(sc["매출"]))]
    name = _j(base / "meta.json", {}).get("name", "")
    rows = [{"코드": code, "종목": name, "기준일": asof, "연도": int(y), "지표": m, "우리 기본": sc[m][i],
             "컨센서스": _consensus(base, y, m), "실제": None}
            for i, y in enumerate(years) for m in METRICS if m in sc]
    t = pd.concat([_load(), pd.DataFrame(rows, columns=COLS)], ignore_index=True)
    _save(t.drop_duplicates(KEY, keep="last"))


def _smape(est, real):
    return (est - real).abs() / ((est.abs() + real.abs()) / 2) * 100


def update():
    t = _load()
    if t.empty:
        return t
    for code, g in t.groupby("코드"):
        f = DATA / code / "annual.csv"
        if not f.exists():
            continue
        a = pd.read_csv(f, encoding="utf-8-sig").set_index("year")
        for i, r in g.iterrows():
            col = METRICS[r["지표"]][0]
            if r["연도"] in a.index and col in a and pd.notna(a.loc[r["연도"], col]):
                t.loc[i, "실제"] = a.loc[r["연도"], col]
    num = t[["우리 기본", "컨센서스", "실제"]].apply(pd.to_numeric, errors="coerce")
    t[["우리 기본", "컨센서스", "실제"]] = num
    _save(t)
    t["우리 SMAPE"] = _smape(num["우리 기본"], num["실제"]).round(1)
    t["컨센서스 SMAPE"] = _smape(num["컨센서스"], num["실제"]).round(1)
    return t


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for c in sys.argv[1:]:
        snapshot(c)
    t = update()
    print("기록 없음 — python track.py {코드}" if t.empty else t.to_string(index=False, na_rep=""))

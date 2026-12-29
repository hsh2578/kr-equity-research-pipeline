"""추정 입력 파일 초안: 이미 수집된 값(과거 실적·주식수·순현금·증권사 추정·독립 변수 목록)을 채워 작성자가 가정만 쓰게 한다.

    python plan_draft.py 033500   → data/{코드}/kpi_plan.json·model_plan.json·estimate_plan.json (이미 있는 파일은 건드리지 않는다)

판단이 필요한 칸은 "채우기"로 둔다(추정값을 대신 넣지 않는다 — 과거 평균을 넣어 두면 근거 없이 그대로 굳는다).
"_참고"는 가정을 정할 때 볼 과거 값이고 계산에는 쓰이지 않는다. "채우기"가 남아 있으면 --numbers와 kpi_check --plan이 멈춘다.
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data"
TODO = "채우기"
FILES = ("kpi_plan.json", "model_plan.json", "estimate_plan.json")


def blanks(base, files=FILES):
    """아직 안 채운 칸의 위치 목록 — ['model_plan.json: segments.보냉재.rev', …]"""
    out = []

    def walk(x, path, f):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, path + [str(k)], f)
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, path + [str(i)], f)
        elif isinstance(x, str) and x.startswith(TODO):
            out.append(f"{f}: {'.'.join(path)}")

    for f in files:
        if (base / f).exists():
            walk(json.loads((base / f).read_text(encoding="utf-8")), [], f)
    return out


def _j(p):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _recent(df, cols, n=8):
    """최근 n개 분기 값 {열: {분기: 값}} — 빈 칸은 뺀다."""
    d = df.tail(n)
    out = {c: {str(q): round(float(v), 2) for q, v in pd.to_numeric(d[c], errors="coerce").dropna().items()} for c in cols if c in d}
    return {c: v for c, v in out.items() if v}


def segments(base):
    """analyst_primary.md '## 사업 구성'의 부문 이름. 없으면 빈 목록."""
    f = base / "deep" / "analyst_primary.md"
    return re.findall(r"^- 부문:\s*(.+?)\s*\|", f.read_text(encoding="utf-8"), re.M) if f.exists() else []


def candidates(base):
    """skim_1.md '## 핵심 변수 후보'의 이름(번호·이유 뺀 첫 칸)."""
    f = base / "deep" / "skim_1.md"
    m = re.search(r"^## 핵심 변수 후보(.*?)(?=^## |\Z)", f.read_text(encoding="utf-8"), re.M | re.S) if f.exists() else None
    return re.findall(r"^(?:\d+\.|-)\s*(.+?)\s*\|", m.group(1), re.M) if m else []


def build(base):
    q = pd.read_csv(base / "quarterly.csv", index_col=0)
    last, base_q = q.iloc[-1], str(q.index[-1])
    y, n = int(base_q[:4]), int(base_q[-1])
    end = y + 2  # 올해 남은 분기 + 다음 2개 연도(추정 연도 = 가치 연도까지)
    quarters = [f"{a}Q{b}" for a in range(y, end + 1) for b in range(1, 5) if (a, b) > (y, n)]
    years = [str(y + 1), str(y + 2)]
    names = segments(base) or [TODO]
    shares = _j(base / "tech.json").get("상장주식수") or TODO
    biz = pd.read_csv(base / "biz_quarterly.csv", index_col=0) if (base / "biz_quarterly.csv").exists() else pd.DataFrame()
    nwc, rev_q = last.get("nwc"), last.get("rev")
    da = {k: v for k, v in _j(base / "fnguide.json").get("감가상각", {}).items() if k <= base_q}   # FnGuide 분기 EBITDA − 영업이익
    hist = [da.get(f"{y}Q{i}") for i in range(1, n + 1)]
    annual = pd.read_csv(base / "annual.csv", index_col=0).tail(5) if (base / "annual.csv").exists() else pd.DataFrame()
    cons = {k: v for k, v in _j(base / "consensus_est.json").items() if k != "error"}

    def rev_prev(name):
        v = pd.to_numeric(biz[name], errors="coerce").get(base_q) if name in biz else None
        return {"rev_prev": round(float(v), 2)} if pd.notna(v) else {}

    model = {
        "_참고": {
            "분기 실적(억원, %)": _recent(q, ["rev", "op", "opm", "cogs_r", "sga", "ni_ctrl", "capex", "cfo"]),
            "부문·사업 시계열": _recent(biz, [c for c in biz.columns if c != "기준변경"]),
            **({"매출 기준 변경(3분기 누적 − 1~3분기 합, 억원) — 1·2분기는 옛 기준. 올해 연간 매출은 이만큼 작게 나오니 시장 예상과 견줄 때 밝힌다": b}
               if (b := _j(base / "crosscheck.json").get("기준 변경")) else {}),
            "연간 실적(억원)": json.loads(annual.to_json(orient="index")) if len(annual) else {},
            "순운전자본 일수(최근 분기, 순운전자본 ÷ (분기 매출 × 4) × 365 — model.py와 같은 식)": round(nwc / (rev_q * 4) * 365) if pd.notna(nwc) and pd.notna(rev_q) and rev_q else "없음",
            "분기 감가상각(억원, FnGuide) — da_q도 이 기준으로 잇는다": da or "없음",
            "총차입금·현금(억원)": [round(float(last[k]), 1) if pd.notna(last.get(k)) else None for k in ("debt", "liquid")],
            "컨센서스": cons,
        },
        "base_q": base_q, "quarters": quarters,
        "segments": {s: {"rev": TODO, "opm": TODO, **rev_prev(s), "driver": TODO, "why": TODO} for s in names},
        "nonop": TODO, "tax_rate": TODO, "minority_share": TODO, "shares": shares, "dividend": TODO,
        "bs": {"da_q": TODO, "capex_q": TODO, "nwc_days": TODO, **({} if pd.notna(nwc) else {"nwc0": TODO}),
               **({"da_hist": {str(y): round(sum(hist), 1)}} if None not in hist and n < 4 else {})},
    }
    brokers = [{"증권사": f"{b['증권사']}({b['날짜']})", "항목": f"{yr[:4]} 매출·영업이익",
                "값": f"{v['매출']:,}억·{v['영업이익']:,}억원", "가정": TODO}
               for b in _j(base / "broker_views.json").get("brokers", []) for yr, v in b.get("추정", {}).items()
               if yr[:4] in years and all(isinstance(v.get(k), (int, float)) for k in ("매출", "영업이익"))]
    sc = {"약세": TODO, "기본": TODO, "강세": TODO}
    cash = round(-float(last["net_debt"]), 1) if pd.notna(last.get("net_debt")) else TODO
    if cash != TODO and (gap := _j(base / "crosscheck.json").get("빠진 빚")):  # 그대로 두면 주당 가치가 그만큼 부풀려진다
        cash = (f"{TODO} — 차입금만 빼면 {cash:,}억원, 빚으로 분류된 상환전환우선주·전환사채 {gap:,}억원까지 빼면 {cash - gap:,.1f}억원. "
                "빚으로 빼거나 주식 수에 전환 주식을 더하거나 둘 중 하나만 하고 note에 이유. 빚으로 빼면 net_cash_adj에도 같은 금액을 음수로")
    est = {
        "years": years, "value_year": years[-1], "discount": 0.1, "tax": TODO, "shares_diluted": shares,
        "net_cash": cash,
        "segments": {s: {"rev": dict(sc), "opm": dict(sc), "value": "per", "kpi": TODO} for s in names},
        "cash": {"capex": dict(sc), "wc_pct_rev": f"{TODO} — 매출이 1 늘 때 묶이는 운전자본"
                 + (f"(최근 분기 순운전자본 ÷ 연환산 매출 = {nwc / (rev_q * 4):.2f})" if pd.notna(nwc) and pd.notna(rev_q) and rev_q else "")},
        "multiples": {"per": dict(sc)}, "brokers": brokers, "note": {**{s: TODO for s in names}, "배수": f"{TODO} — 최근 4분기 실적 기준 EV/NOPAT(예상 PER 아님)"},
    }
    cand = candidates(base)
    kpi = {
        "model": TODO,
        "kpis": [{"id": f"k{i}", "name": c, "aliases": TODO, "profit_sens": TODO, "value_sens": TODO, "debate": TODO, "recent_change": TODO,
                  "sources": TODO, "leading": TODO, "selected": TODO, "why_not": ""} for i, c in enumerate(cand or [TODO], 1)],
        "valuation": {"method": f"{TODO} — band(대부분)|runway(적자 바이오)|nav(지주)"},
        "target": TODO,   # 형식은 facts_calc.target_price
        "peers": TODO, "cross_check": {"agent_list": cand or TODO, "resolved": TODO},
        "questions": [{"q": TODO, "kpis": TODO, "why": TODO} for _ in range(2)],
    }
    return dict(zip(FILES, (kpi, model, est)))


def main(code):
    base = DATA / code
    for f, d in build(base).items():
        if (base / f).exists():
            print(f"{f}: 이미 있어 그대로 둠")
            continue
        (base / f).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{f}: 초안 — 채울 칸 {len(blanks(base, (f,)))}개")


if __name__ == "__main__":
    main(sys.argv[1])

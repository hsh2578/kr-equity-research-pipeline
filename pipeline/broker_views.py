"""증권사 통합(종목 공통): 증권사별 최신 의견·목표가·추정·핵심 논리·직전 대비 어조 변화를 한 표로 묶고,
시장이 공통으로 보는 것과 갈리는 지점을 정리한다. 주 애널리스트가 issue_map.md K6 카드·훑기 노트(deep/skim_*.md)로 data/{코드}/broker_views.json을 채운다.

    python broker_views.py 035760   → broker_views.md(표), 문제가 있으면 종료코드 1

broker_views.json
{"brokers": [{"증권사": "KB증권", "날짜": "2026-10-13", "의견": "매수", "목표가": 75000,
              "직전목표가": 80000, "직전날짜": "2026-08-08",
              "추정": {"2026E": {"매출": 51200, "영업이익": 980}, "2027E": {"매출": 53000, "영업이익": 1650}},   # 억원
              "핵심논리": "한 줄", "어조": "상향|유지|하향|신규", "어조이유": "직전 대비 무엇이 바뀌었나", "근거": "pdf p.1-3"}],
 "공통": ["시장이 공통으로 보는 것", ...],                       # 2개 이상
 "갈림": [{"쟁점": "티빙 흑자 전환 시점", "입장": {"KB증권": "2027년", "NH투자증권": "2028년 이후"}}]}   # 1개 이상, 입장 2곳 이상
검사: 최근 6개월(기준일 = tech.json) 안에 종목 리포트를 낸 증권사는 모두 brokers에 있고 날짜가 그 증권사 최신 리포트와 같다.
      칸이 비면 안 된다(의견·목표가는 리포트에 없으면 "없음"). 어조 '신규'가 아니면 직전목표가·어조이유가 있다.
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import median

DATA = Path(__file__).resolve().parent / "data"
NEED = ["증권사", "날짜", "의견", "목표가", "추정", "핵심논리", "어조", "근거"]
MONTHS = 6


def _j(p, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _short(b):
    return b.replace("투자증권", "").replace("증권", "").strip()


def recent_brokers(code):
    """최근 MONTHS개월 안에 종목 리포트를 낸 증권사 → 그 증권사의 최신 리포트 날짜."""
    base = DATA / code
    name = _j(base / "meta.json", {}).get("name", "")
    asof = _j(base / "tech.json", {}).get("기준일") or str(date.today())
    since = str(date.fromisoformat(asof) - timedelta(days=183))  # sources.reading_split의 6개월과 같게
    out = {}
    from sources import REPORT_NOISE, other_company  # reading_split과 같은 기준: IR협의회·다른 회사 리포트는 증권사 통합 대상이 아니다
    for r in (dict(x) for x in _j(DATA / "reports" / name / "index.json", [])):
        if (r.get("kind") == "company" and since <= r.get("date", "") <= asof
                and "IR협의회" not in r.get("broker", "") and not other_company(r, name, code)
                and Path(r.get("file", "")).exists() and not REPORT_NOISE.search(Path(r.get("file", "")).name)):
            b = _short(r.get("broker", ""))
            out[b] = max(out.get(b, ""), r["date"])
    return out


def check(code):
    v = _j(DATA / code / "broker_views.json")
    if not v and not recent_brokers(code):
        return []  # 최근 6개월 증권사 리포트가 없는 종목은 통합 표가 필요 없다
    if not v:
        return ["broker_views.json 없음 — issue_map.md K6 카드·훑기 노트(skim_*.md)에서 증권사별 최신 의견을 고정 양식으로 채운다"]
    probs, rows = [], v.get("brokers", [])
    have = {_short(r.get("증권사", "")): r for r in rows}
    for b, d in recent_brokers(code).items():
        if b not in have:
            probs.append(f"최근 {MONTHS}개월 리포트를 낸 {b}({d})가 빠졌다")
        elif (have[b].get("날짜") or "") < d:  # 산업 리포트에 실린 더 새로운 의견은 허용한다
            probs.append(f"{b}: 날짜 {have[b].get('날짜')} ≠ 최신 리포트 {d} — 같은 증권사는 최신 리포트 기준")
    for r in rows:
        miss = [k for k in NEED if r.get(k) in (None, "", {}, [])]
        if r.get("어조") != "신규":
            miss += [k for k in ("직전목표가", "어조이유") if r.get(k) in (None, "")]
        if miss:
            probs.append(f"{r.get('증권사', '?')}: 빈 칸 {', '.join(miss)}")
    if len(have) >= 2 and len(v.get("공통", [])) < 2:
        probs.append("공통: 시장이 공통으로 보는 것 2개 이상")
    g = v.get("갈림", [])
    if len(have) >= 2 and (not g or any(len(x.get("입장", {})) < 2 for x in g)):  # 증권사가 1곳뿐이면 갈림을 요구하지 않는다
        probs.append("갈림: 쟁점 1개 이상, 쟁점마다 증권사 입장 2곳 이상")
    return probs


def _num(x):
    return x if isinstance(x, (int, float)) else None


def revisions(v, asof, days=90):
    """최근 days일 안에 낸 최신 리포트의 목표가를 직전 목표가와 견줘 센다 → {"상향","하향","유지","신규"}.
    목표가가 숫자가 아닌 곳("없음")은 세지 않는다. 직전 목표가가 없으면 신규."""
    since = str(date.fromisoformat(asof) - timedelta(days=days))
    out = {"상향": 0, "하향": 0, "유지": 0, "신규": 0}
    for r in v.get("brokers", []):
        tp, pv = _num(r.get("목표가")), _num(r.get("직전목표가"))
        if tp is None or not since <= r.get("날짜", "") <= asof:
            continue
        out["신규" if pv is None else "상향" if tp > pv else "하향" if tp < pv else "유지"] += 1
    return out


def issue_grid(v):
    """갈리는 쟁점을 열로, 증권사를 행으로(문서=행·질문=열 격자). 입장이 없는 칸은 '언급 없음'."""
    issues = v.get("갈림", [])
    names = list(dict.fromkeys(b for x in issues for b in x.get("입장", {})))
    if not issues or not names:
        return []
    L = ["| 증권사 | " + " | ".join(x["쟁점"] for x in issues) + " |", "|" + "---|" * (len(issues) + 1)]
    return L + ["| " + " | ".join([b] + [str(x.get("입장", {}).get(b, "언급 없음")) for x in issues]) + " |" for b in names]


def table(code):
    v = _j(DATA / code / "broker_views.json", {})
    if not v.get("brokers"):
        return "최근 6개월 증권사 리포트 없음 — 증권사 시각 절은 IR·공시 기준으로 쓴다"
    rows = sorted(v.get("brokers", []), key=lambda r: r.get("날짜", ""), reverse=True)
    years = sorted({y for r in rows for y in r.get("추정", {})})[:2]
    head = ["증권사", "날짜", "의견", "목표가(원)", "직전 대비"] + [f"{y} {k}" for y in years for k in ("매출", "영업이익")] + ["어조", "핵심 논리"]
    L = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        tp, pv = _num(r.get("목표가")), _num(r.get("직전목표가"))
        chg = f"{(tp / pv - 1) * 100:+.1f}%" if tp and pv else "-"
        est = [r.get("추정", {}).get(y, {}).get(k) for y in years for k in ("매출", "영업이익")]
        L.append("| " + " | ".join([r.get("증권사", ""), r.get("날짜", ""), str(r.get("의견", "")),
                                     f"{tp:,.0f}" if tp else str(r.get("목표가", "")), chg]
                                    + [f"{e:,.0f}" if _num(e) is not None else "-" for e in est]
                                    + [f"{r.get('어조', '')}: {r.get('어조이유', '')}".rstrip(": "), r.get("핵심논리", "")]) + " |")
    tps = [t for t in (_num(r.get("목표가")) for r in rows) if t]
    if tps:
        L.append(f"\n목표가 {len(tps)}곳: 최저 {min(tps):,.0f}원 · 중간값 {median(tps):,.0f}원 · 최고 {max(tps):,.0f}원")
    for y in years:
        ops = [e for e in (_num(r.get("추정", {}).get(y, {}).get("영업이익")) for r in rows) if e is not None]
        if ops:
            L.append(f"{y} 영업이익 {len(ops)}곳: {min(ops):,.0f}~{max(ops):,.0f}억원(중간값 {median(ops):,.0f})")
    asof = _j(DATA / code / "tech.json", {}).get("기준일") or str(date.today())
    rv = revisions(v, asof)
    L.append(f"최근 3개월 목표가: 상향 {rv['상향']}곳 · 하향 {rv['하향']}곳 · 유지 {rv['유지']}곳 · 신규 {rv['신규']}곳" if sum(rv.values())
             else f"최근 3개월 자료함에 증권사 리포트 없음(가장 최근 {rows[0].get('날짜', '')})")   # 0곳 줄은 목표가가 안 바뀐 것처럼 읽힌다(덕산: 수집 누락)
    L += ["\n공통으로 보는 것"] + [f"- {x}" for x in v.get("공통", [])]
    L += ["\n갈리는 지점"] + [f"- {x['쟁점']}: " + " / ".join(f"{b} {s}" for b, s in x.get("입장", {}).items()) for x in v.get("갈림", [])]
    grid = issue_grid(v)
    if grid:
        L += ["\n쟁점 격자"] + grid
    return "\n".join(L)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    code = sys.argv[1]
    probs = check(code)
    if (DATA / code / "broker_views.json").exists():
        (DATA / code / "broker_views.md").write_text(table(code), encoding="utf-8")
        print(f"→ data/{code}/broker_views.md")
    for p in probs:
        print("✗", p)
    print(f"문제 {len(probs)}개" + ("" if probs else " — 통과"))
    sys.exit(1 if probs else 0)

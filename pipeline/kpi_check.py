"""변수 선정표 검사(종목 공통): 투자 논리 → 이익 동인 → 데이터. data/{코드}/kpi_plan.json을 본문·도표 계획과 대조한다.

    python kpi_check.py 437730   → 문제가 있으면 종료코드 1

kpi_plan.json (정독 뒤 Claude가 쓴다. 틀은 biz_models.md)
{"model": ["물량×단가형", ...],
 "kpis": [{"id": "robot_qp", "name": "로봇 수량×단가", "aliases": ["로봇 매출", "ASP"],
           "profit_sens": "2028 영업이익 ±x억 / 단가 10%", "value_sens": "...", "debate": "증권사 간 쟁점",
           "recent_change": "최근 분기 변화", "sources": ["DART II-3", "주요 고객 · A사外"], "leading": ["선행 데이터"],
           "selected": true, "why_not": ""}],
 "cross_check": {"agent_list": ["독립 에이전트가 뽑은 변수", ...], "resolved": "차이마다 어떻게 정리했나"},
 "questions": [{"q": "시장이 이 종목에서 묻는 질문(본문 어느 절에서 답하나 — 투자포인트 수·이름은 thesis.md가 정한다)", "kpis": ["robot_qp"], "why": "리포트·뉴스 제목 반복 근거"}]}

선택 키 "peers": 동종업체 목록 — 종목코드 또는 수동 행 {"name","PER","PSR","EV/EBITDA","매출증가율","영업이익률","basis","src"}(해외, 출처·날짜 필수 — 증가율·이익률은 %, 자료에 있을 때만). peers.py가 읽는다.
선택 키 "valuation": 가치평가 경로 — valuation.py가 읽는다(없으면 band). method가 셋 밖이면 valuation.py가 멈춘다.
    {"method": "band"}     밴드·피어만
    {"method": "runway"}   적자 바이오·초기 기업: 현금 ÷ 최근 4분기 평균 소진, PSR(TTM)
    {"method": "nav", "listed": [{"code": "000000", "name": "자회사", "stake": 30.0, "src": "공시 항목"}],   stake = 지분율 %
                      "unlisted": [{"name": "비상장사", "value": 0, "basis": "장부가|피어 배수", "src": "공시 항목"}],  value = 억원
                      "net_cash": {"value": 0, "src": "별도 BS"}}   억원, 없으면 연결 순차입금 차감
대조 키: kpi name + 3자 이상 별칭 앞 3개(짧은 낱말이 아무 문단에나 걸리는 것을 막는다).
검사: (a) 증권사 기준선 변수(broker_drivers)마다 서로 다른 kpi에 대응(선정, 또는 15자 이상 why_not). why_not 재사용 금지
      (b) 선정 변수마다 숫자가 든 본문 문단에 대조 키가 있고, 실제 그려진 도표·캡처의 "kpi", estimate_plan의 "kpi",
          또는 본문 표 줄로 연결된다
      (d) questions 2~3개: 각 질문 10자 이상 + 선정 변수 id 연결. 질문은 시장 쟁점이지 투자포인트 목록이 아니다
          (2026-12-08 덕산네오룩스: 질문 3개를 그대로 ### 3개로 옮겨 하락·제약 쟁점이 투자포인트가 됐다 — 포인트는 thesis.md '## 투자포인트')
      (c) cross_check가 있고 pending이 아니며, 코드로 계산한 차이(에이전트 목록 중 선정 변수와 안 맞는 것,
          선정 변수 중 에이전트 목록에 없는 것)마다 resolved에 그 이름이 적혀 있다
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
# 증권사 추정표·가정 줄에 나오는 동인 낱말 → 기준선 변수 이름. kpi 대조 키도 같은 패턴으로 맞춘다.
DRIVERS = {
    "수량(출하·CAPA)": r"수량|물량|출하|CAPA|생산능력|판매량",
    "단가(ASP)": r"단가|ASP|판가",
    "가동률": r"가동률",
    "점유율": r"점유율",
    "부문 이익률(OPM)": r"OPM|영업이익률|이익률",
    "수주잔고": r"수주잔고",
    "PER 배수": r"(?<![A-Za-z])PER(?![A-Za-z])|P/E",
    "PSR 배수": r"(?<![A-Za-z])PSR(?![A-Za-z])|EV/Sales",
    "EV/EBITDA 배수": r"EV/EBITDA",
}
MIN_LINES = 2  # 노트 전체에서 두 줄 이상 나온 동인만 기준선(한 번 스친 낱말 제외)
GENERIC = re.compile(r"^(기타|매출액|합계|소계|총계|계|차감.*)$")  # changes.md에서 변수가 될 수 없는 계정
MIN_WHY = 15


def _j(p, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _changes(base):
    f = base / "tables" / "changes.md"
    lines = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
    rows = [[x.strip() for x in ln.strip("|").split("|")] for ln in lines if ln.startswith("|")]
    rows = [r for r in rows if len(r) > 1 and r[0] not in ("표", "") and not r[0].startswith("---") and not GENERIC.match(r[1])]
    return [f"{r[0]} · {r[1]}" for r in rows][:10]


def broker_drivers(code):
    """증권사 추정 변수 기준선. 기준일(tech.json) 이전 종목 리포트가 0편이거나 노트에 동인이 없으면 changes.md 상위 10개,
    1편이면 노트 동인 + changes.md."""
    base = DATA / code
    name = _j(base / "meta.json", {}).get("name", "")
    asof = _j(base / "tech.json", {}).get("기준일", "9999")
    n_rep = sum(r.get("kind", "company") == "company" and str(r.get("date", ""))[:10] <= asof
                for r in _j(DATA / "reports" / name / "index.json", []))
    cnt = Counter()
    if n_rep:
        im = base / "deep" / "issue_map.md"  # 카드 방식: 같은 카드가 cards_*·issue_map_raw·issue_map에 겹치니 정리본과 훑기만 센다
        bc = base / "deep" / "broker_cards.md"  # 옛 종목만: K6 증권사별 카드(없앤 편집자가 떼어 두던 파일 — 지금은 issue_map.md K6 절에 그대로 있다)
        for p in ([im, *([bc] if bc.exists() else []), *sorted((base / "deep").glob("skim*.md"))] if im.exists()
                  else sorted((base / "deep").glob("*.md"))):
            for ln in p.read_text(encoding="utf-8").splitlines():
                cnt.update(k for k, pat in DRIVERS.items() if re.search(pat, ln))
    found = [k for k, n in cnt.most_common() if n >= MIN_LINES]
    if not found:
        return _changes(base)
    return found + _changes(base) if n_rep == 1 else found


def _keys(k):
    return [k["name"], *[a for a in k.get("aliases", []) if len(a) >= 3][:3]]


def _covers(label, k):
    if label in DRIVERS:
        return any(re.search(DRIVERS[label], s) for s in _keys(k))
    table, item = label.split(" · ", 1)
    return any(table in s and item in s for s in _keys(k) + k.get("sources", []))


def _match(drivers, kpis):
    """기준선 변수 ↔ kpi 일대일 대응(이분 매칭). 대응 못 한 변수 목록을 돌려준다."""
    owner = {}

    def try_(d, seen):
        for i, k in enumerate(kpis):
            if i not in seen and _covers(d, k):
                seen.add(i)
                if i not in owner or try_(owner[i], seen):
                    owner[i] = d
                    return True
        return False
    return [d for d in drivers if not try_(d, set())]


def _ids(obj):
    if isinstance(obj, dict):
        v = obj.get("kpi")
        return set([v] if isinstance(v, str) else v or []).union(*(_ids(x) for x in obj.values()))
    if isinstance(obj, list):
        return set().union(*(_ids(x) for x in obj))
    return set()


def _head(s):
    return re.split(r"[(（]", s)[0].strip()


def check(code, before_report=False):
    """before_report=True(--plan, 본문 전): 선정 변수의 본문 문단·그려진 도표 연결(b)은 건너뛴다."""
    base = DATA / code
    plan = _j(base / "kpi_plan.json")
    if not plan:
        return ["kpi_plan.json 없음 — biz_models.md 틀로 변수 선정표를 쓴다"]
    import plan_draft
    if todo := plan_draft.blanks(base, ("kpi_plan.json",)):
        return [f"'채우기'가 남았다 — {t}" for t in todo]
    kpis, probs = plan.get("kpis", []), []
    if (base / "consensus_naver.json").exists() and not plan.get("target"):
        probs.append("target 없음 — 목표주가 가정(형식은 facts_calc.target_price)을 쓴다. 첫 페이지에 실린다")
    if (plan.get("valuation") or {}).get("method", "band") == "band" and isinstance(plan.get("target"), dict) and len(plan["target"].get("methods", [])) < 2:
        probs.append("target 방법이 1개 — 회사 성격에 맞는 방법 2~3개로 계산해 비중을 둔다(적자 바이오·지주는 valuation.method를 runway·nav로 적으면 한 가지여도 된다)")
    ok = [k for k in kpis if k.get("selected") or len(k.get("why_not", "").strip()) >= MIN_WHY]
    for d in _match(broker_drivers(code), ok):
        probs.append(f"(a) 기준선 변수 '{d}': 따로 대응하는 kpi를 선정하거나 {MIN_WHY}자 이상 why_not을 적는다")
    whys = Counter(k.get("why_not", "").strip() for k in kpis if not k.get("selected") and k.get("why_not", "").strip())
    probs += [f"(a) 같은 why_not을 {n}번 재사용: '{w[:30]}'" for w, n in whys.items() if n > 1]
    sel = [k for k in kpis if k.get("selected")]
    if not sel:
        probs.append("(b) 선정 변수가 없다")
    md = (base / "report.md").read_text(encoding="utf-8") if (base / "report.md").exists() else ""
    lines = md.splitlines()
    cp = _j(base / "chart_plan.json", {})
    drawn = [c for c in cp.get("charts", []) + cp.get("captures", [])
             if (base / "charts" / f"{c.get('id')}.png").exists() or (base / "captures" / f"{c.get('id')}.png").exists()]
    linked = _ids(drawn) | _ids(_j(base / "estimate_plan.json", {}))
    for k in ([] if before_report else sel):
        hit = lambda ln: any(s in ln for s in _keys(k))  # noqa: E731
        miss = []
        if not any(hit(ln) and re.search(r"\d", ln) for ln in lines if ln.strip() and ln.lstrip()[0] not in "|#!"):
            miss.append("숫자가 든 본문 문단")
        if not k.get("id"):
            probs.append(f"(b) 선정 변수 {k.get('name')}: id 없음")
            continue
        if k["id"] not in linked and not any(hit(ln) for ln in lines if ln.lstrip().startswith("|")):
            miss.append("그려진 도표·추정·표 연결(\"kpi\": id)")
        if miss:
            probs.append(f"(b) 선정 변수 {k['id']}({k['name']}): {', '.join(miss)} 없음")
    cc = plan.get("cross_check")
    if not cc or not isinstance(cc.get("agent_list"), list) or not cc["agent_list"]:
        probs.append("(c) cross_check.agent_list 없음 — 독립 에이전트가 같은 자료로 뽑은 변수 목록과 대조한다")
    elif cc.get("status") == "pending":
        probs.append("(c) cross_check 대기 중(pending) — 독립 에이전트 대조 결과를 채운다")
    else:
        agent = cc["agent_list"]
        diff = [a for a in agent if not any(s in a for k in sel for s in _keys(k))]
        diff += [k["name"] for k in sel if not any(s in a for a in agent for s in _keys(k))]
        res = str(cc.get("resolved", ""))
        unres = [d for d in diff if _head(d) not in res]
        if unres:
            probs.append(f"(c) 교차 확인 차이를 resolved에 정리하지 않음: {', '.join(unres)}")
    qs = plan.get("questions", [])
    ids = {k.get("id") for k in sel}
    if len(qs) < 2:
        probs.append("(d) questions 2~3개 없음 — 시장이 이 종목에서 묻는 질문(리포트·뉴스 제목에 반복되는 주제)을 적고 선정 변수 id를 잇는다"
                     "(투자포인트 목록이 아니다 — 포인트는 thesis.md '## 투자포인트')")
    for q in qs:
        if len(str(q.get("q", ""))) < 10 or not set(q.get("kpis", [])) & ids:
            probs.append(f"(d) 질문 '{str(q.get('q', ''))[:30]}': 10자 이상 질문과 선정 변수 id(kpis) 연결 필요")
    return probs


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    code = sys.argv[1]
    print("기준선:", ", ".join(broker_drivers(code)) or "(없음)")
    probs = check(code, "--plan" in sys.argv)
    for p in probs:
        print("✗", p)
    print(f"\n문제 {len(probs)}개" + ("" if probs else " — 통과"))
    sys.exit(1 if probs else 0)

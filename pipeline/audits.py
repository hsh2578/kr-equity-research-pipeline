"""감사 함수(종목 공통): 본문에 적은 실적 숫자가 그 기간의 재무 데이터와 맞는지, 증감 서술이 숫자 방향과 맞는지 코드로 본다.

    python audits.py 062040   → 문제가 있으면 종료코드 1

기간 감사 period_audit: 기간 라벨(3Q26 · 2026년 3분기 · TTM · 최근 4개 분기 · 2025년)과 지표(매출·영업이익·순이익)와
    금액(억원·조원)이 한 문장에서 바로 붙어 있을 때만 quarterly.csv·annual.csv와 대조한다. 붙은 꼴은 둘이다.
      (가) 라벨 + 지표 + 금액   "3Q26 영업이익 445억원", "2026년 3분기 매출은 1,460억원, 영업이익은 445억원"
      (나) 지표 + 라벨 + 금액   "매출은 2024년 3,340억원에서 2025년 5,019억원으로"
    라벨·지표 앞에 다른 낱말이 붙으면(부문·고객·조정값: "전력망 3Q26 매출", "대손을 빼면 3Q25 영업이익") 전사 숫자가 아닐 수 있어 보지 않는다.
    건너뛰는 것: 추정·전망·증권사 의견·누적 실적 문장(SKIP), 증감 폭·범위("175억원 줄었다", "700억원 이상"),
                 아직 공시되지 않은 기간(데이터에 없음), 억원·조원이 아닌 단위.
    허용 오차: 적은 자릿수의 반올림 폭(억원 정수면 1억원, 0.146조원이면 5억원). '약'·'안팎'·'대'가 붙으면 끝자리 0을 뺀 자릿수 하나.
숫자 원천 대조(style_lint.body_vs_numbers, 여기서 부른다): 자체 추정(2027F·2027년 전망)과 영업이익률(%)을 numbers.json과.
방향 감사 sign_audit: "A억원에서 B억원으로 … 늘었다/줄었다"에서 A·B 크기와 동사가 반대면 오류.
    손실·적자·음수가 낀 문장은 방향이 뒤집히므로 보지 않고, 비용 문장의 개선·악화도 보지 않는다.
"""
import re
import sys
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data"
COL = {"매출": "rev", "매출액": "rev", "영업이익": "op", "순이익": "ni"}
SKIP = re.compile(r"추정|예상|전망|가정|목표|컨센서스|증권|기본|약세|강세|가이던스|계획|\d[EF](?![A-Za-z0-9])"
                  r"|누적|\d\s*[~∼～\-]\s*\d\s*분기|\d+월까지"
                  r"|(?:이라|였다|았다|었다|하|되|지|오르|내리|빼|넣으)면(?![가-힣])")   # 조건문 숫자는 확정 실적이 아니다
KQ = re.compile(r"(20\d\d)년\s*([1-4])분기")
QQ = re.compile(r"(?<![\dA-Za-z])([1-4])Q(\d\d)(?![\dA-Za-z])")
TTM = re.compile(r"TTM|최근 4개 분기")
YEAR = re.compile(r"(20\d\d)년(?!\s*(?:\d{1,2}\s*월|[1-4]\s*분기|[상하]반기|말|초|중|부터|까지|이후|이전))")
LABEL = "(?:" + "|".join(r.pattern for r in (KQ, QQ, TTM, YEAR)) + ")"  # 어느 기간인지는 _key가 글자에서 다시 읽는다
NUM = r"[-−]?\d[\d,]*(?:\.\d+)?"
AMT = rf"(?P<approx>약\s*)?(?:(?P<jo>\d+)조\s*)?(?P<num>{NUM})\s*(?P<unit>억원|조원)"
METRIC = r"(?:당기)?(?P<metric>매출액|매출|영업이익|순이익)"
# 라벨·지표 앞이 이 꼴로 끝나야 전사 숫자로 본다(문장 첫머리, 쉼표·괄호, 접속 부사, '분기 영업이익' 같은 무해한 수식)
CLEAN = re.compile(r"(?:^[-*#>\s\d.!\[|]*|[,(:|\[]|회사[는의]?|동사[는의]?|분기|연간|연결|전사"
                   r"|그 결과|반면|한편|특히|실제로|그래서|다만|결국|그러나|하지만)$")
A_HEAD = re.compile(LABEL)
A_FILL = re.compile(r"(?:\s|,|연결|전사|기준|실적|잠정|에는|의|은|는|에|\([^)]*\))*")
A_PAIR = re.compile(METRIC + r"(?:은|는|이|가|도|을|를)?\s*" + AMT)
A_JOIN = re.compile(r"(?:\([^)]*\))?(?:\s|,|·|과|와|및|이고|이며)*")
B_HEAD = re.compile(METRIC + r"(?:은|는|이|가)\s*")
B_PAIR = re.compile(rf"(?P<label>{LABEL})\s*" + AMT)
B_JOIN = re.compile(r"\s*(?:에서|→|,|과|와)\s*")
PRIOR = re.compile(r"\s*(?:에서|보다|대비)")  # (가)에서 금액 뒤에 오면 그 금액은 라벨 기간이 아니라 비교 기간 값이다
DELTA = re.compile(r"\s*(?:이상|이하|미만|초과|증가|감소|늘|줄|개선|악화|상회|하회|웃돌|밑돌|많|적|차이|씩|규모의|어치)")
ROUGH = re.compile(r"\s*(?:가량|안팎|내외|수준|대(?!비))")
SIGN = re.compile(rf"({NUM})억원에서\s*({NUM})억원으로([^억]{{0,15}}?)(늘|증가|개선|확대|줄|감소|악화|축소)")
UP = {"늘", "증가", "개선", "확대"}
LOSS = re.compile(r"손실|적자")
COST = re.compile(r"비용|원가|부채|차입|판관비|손상|충당")


def _sentences(md):
    md = md.replace("**", "").replace("`", "")
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", md) if s.strip()]


def _f(x):
    return float(x.replace(",", "").replace("−", "-"))


def _key(label):
    """라벨 글자 → quarterly.csv의 q('2026Q3') · 'TTM' · 연도('2025')."""
    if m := KQ.search(label):
        return f"{m[1]}Q{m[2]}"
    if m := QQ.search(label):
        return f"20{m[2]}Q{m[1]}"
    return "TTM" if TTM.search(label) else YEAR.search(label)[1]


def _actual(period, col, q, a):
    if period == "TTM":
        if q.empty or col not in q:
            return None
        v = q[col + "_ttm"].iloc[-1] if col + "_ttm" in q else (q[col].tail(4).sum() if len(q) >= 4 else None)
    elif "Q" in period:
        r = q[q["q"] == period] if "q" in q else q
        v = r[col].iloc[0] if len(r) and col in r else None
    else:
        v = a.loc[int(period), col] if int(period) in a.index and col in a else None
    return None if v is None or pd.isna(v) else float(v)


def _amount(m, after):
    """(억원 값, 허용 오차) — 증감 폭·범위 표현이면 None."""
    if DELTA.match(after):
        return None
    num, unit = m["num"], m["unit"]
    v = _f(num) * (10000 if unit == "조원" else 1) + (int(m["jo"]) * 10000 if m["jo"] else 0)
    digits = num.lstrip("-−").replace(",", "")
    dec = len(digits.split(".")[1]) if "." in digits else 0
    step = (10000 if unit == "조원" else 1) * 10 ** -dec          # 적은 마지막 자리 하나
    if m["approx"] or ROUGH.match(after):
        zeros = len(digits) - len(digits.rstrip("0")) if not dec else 0
        return v, max(1.0, step * 10 ** zeros)
    return v, max(1.0, step / 2)


def _pairs(s):
    """문장에서 (기간 키, 지표, 금액 매치, 금액 뒤 글자, 인용 구간) — 라벨·지표·금액이 바로 붙은 것만."""
    for h in A_HEAD.finditer(s):                       # (가) 라벨 + 지표 + 금액 [, 지표 + 금액 …]
        if not CLEAN.search(s[:h.start()].rstrip()):
            continue
        pos = A_FILL.match(s, h.end()).end()
        while m := A_PAIR.match(s, pos):
            pos = A_JOIN.match(s, m.end()).end()
            if not PRIOR.match(s, m.end()):
                yield _key(h[0]), m["metric"], m, s[m.end():], s[h.start():m.end()]
    for h in B_HEAD.finditer(s):                       # (나) 지표 + 라벨 + 금액 [에서 라벨 + 금액 …]
        if not CLEAN.search(s[:h.start()].rstrip()):
            continue
        pos = h.end()
        while m := B_PAIR.match(s, pos):
            yield _key(m["label"]), h["metric"], m, s[m.end():], h["metric"] + " " + m[0]
            j = B_JOIN.match(s, m.end())
            if not j:
                break
            pos = j.end()


def period_audit(md, q, a):
    if "year" in a.columns:
        a = a.set_index("year")
    probs = []
    for s in _sentences(md):
        if SKIP.search(s):
            continue
        for key, metric, m, after, quote in _pairs(s):
            amt, real = _amount(m, after), _actual(key, COL[metric], q, a)
            if amt and real is not None and abs(amt[0] - real) > amt[1]:
                src = "annual.csv" if key.isdigit() else "quarterly.csv"
                probs.append(f'기간 감사: "{quote}" — {src}의 {key} {metric}은 {real:,.1f}억원이다. '
                             f"숫자나 기간 라벨을 고친다 | {s[:90]}")
    return list(dict.fromkeys(probs))


def sign_audit(md):
    probs = []
    for s in _sentences(md):
        if LOSS.search(s):
            continue
        for m in SIGN.finditer(s):
            x, y, word = _f(m[1]), _f(m[2]), m[4]
            if x == y or x < 0 or y < 0 or (word in ("개선", "악화") and COST.search(s)):
                continue
            if (y > x) != (word in UP):
                probs.append(f'방향 감사: "{m[0]}" — 숫자는 {"늘었는데" if y > x else "줄었는데"} 서술은 반대다. '
                             f"숫자 순서나 동사를 고친다 | {s[:90]}")
    return probs


def check(code):
    base = DATA / code
    if not (base / "report.md").exists():
        return ["report.md 없음 — 본문을 먼저 쓴다"]
    md = (base / "report.md").read_text(encoding="utf-8")
    q, a = [pd.read_csv(base / f, encoding="utf-8-sig") if (base / f).exists() else pd.DataFrame()
            for f in ("quarterly.csv", "annual.csv")]
    # 실적 숫자 대조는 이 관문 한 곳(2026-12-08): 확정 실적은 period_audit, 자체 추정(F)·영업이익률은 numbers.json과(body_vs_numbers)
    import json
    from style_lint import body_vs_numbers, strip_side
    nj = base / "numbers.json"
    nums = body_vs_numbers(strip_side(md), json.loads(nj.read_text(encoding="utf-8"))) if nj.exists() else []
    return period_audit(md, q, a) + sign_audit(md) + nums


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    probs = check(sys.argv[1])
    for p in probs:
        print("✗", p)
    print(f"\n문제 {len(probs)}개" + ("" if probs else " — 통과"))
    sys.exit(1 if probs else 0)

"""DART 연결 재무 → 분기(3개월) 패널. 참고 리포트 차트 세트의 재료.

    python dart_q.py 디케이티 [2020]      → data/{코드}/quarterly.csv, annual.csv, checks.csv, rights_issues.json(유상증자 권리락·확정 발행가),
                                         restated.csv(뒤 보고서의 비교 열이 당초 공시와 다른 실적 — 무엇을 바꿨는지)

- 손익(IS/CIS): 1~3Q는 thstrm_amount(3개월), 4Q = 연간 - (1Q+2Q+3Q)
- 현금흐름(CF): 분기보고서 값이 누적 → 직전 누적을 뺀다, 4Q = 연간 - 3Q누적
- 재무상태(BS): 기말 잔액 그대로
계정은 account_id 우선, 없으면 계정명(공백 제거) 일치. 못 찾으면 0이 아니라 빈칸(None).
"""
import json
import os
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

from env_loader import load_env  # noqa: E402

load_env()
from dart_api import get_corp_code  # noqa: E402  (corpCode.xml + 통용명 보정 재사용)

DATA = Path(__file__).resolve().parent / "data"
RPT = {1: "11013", 2: "11012", 3: "11014", 4: "11011"}

# (구분, account_id 후보, 계정명 후보)
ACC = {
    "rev": ("IS", ["ifrs-full_Revenue"], ["매출액", "수익(매출액)", "영업수익", "매출"]),
    "cogs": ("IS", ["ifrs-full_CostOfSales"], ["매출원가", "영업비용"]),
    "gp": ("IS", ["ifrs-full_GrossProfit"], ["매출총이익", "매출총이익(손실)"]),
    "sga": ("IS", ["dart_TotalSellingGeneralAdministrativeExpenses"], ["판매비와관리비", "판매비와일반관리비"]),
    "op": ("IS", ["dart_OperatingIncomeLoss"], ["영업이익", "영업이익(손실)"]),
    "ni": ("IS", ["ifrs-full_ProfitLoss"], ["당기순이익", "당기순이익(손실)", "분기순이익", "반기순이익",
                                          "분기순이익(손실)", "반기순이익(손실)"]),
    "cfo": ("CF", ["ifrs-full_CashFlowsFromUsedInOperatingActivities"], ["영업활동현금흐름", "영업활동으로인한현금흐름"]),
    "cfi": ("CF", ["ifrs-full_CashFlowsFromUsedInInvestingActivities"], ["투자활동현금흐름", "투자활동으로인한현금흐름"]),
    "cff": ("CF", ["ifrs-full_CashFlowsFromUsedInFinancingActivities"], ["재무활동현금흐름", "재무활동으로인한현금흐름"]),
    "capex": ("CF", ["ifrs-full_PurchaseOfPropertyPlantAndEquipment",
                     "ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"], ["유형자산의취득"]),  # 뒤 ID: 덕산네오룩스
    "cash": ("BS", ["ifrs-full_CashAndCashEquivalents"], ["현금및현금성자산"]),
    "ar": ("BS", ["ifrs-full_CurrentTradeReceivables", "dart_ShortTermTradeReceivable"], ["매출채권", "매출채권및기타채권"]),
    "inv": ("BS", ["ifrs-full_Inventories"], ["재고자산"]),
    "ap": ("BS", ["ifrs-full_TradeAndOtherCurrentPayablesToTradeSuppliers", "dart_ShortTermTradePayables"],
           ["매입채무", "유동매입채무", "단기매입채무"]),  # '매입채무 및 기타채무'는 미지급금이 섞인 합산이라 쓰지 않는다(033500 3Q26 합산 820억, 매입채무 534억)
    "st_debt": ("BS", ["ifrs-full_ShorttermBorrowings"], ["단기차입금", "단기차입부채"]),
    "lt_debt": ("BS", ["dart_LongTermBorrowingsGross", "ifrs-full_LongtermBorrowings", "ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived"],
                ["장기차입금", "비유동차입금", "장기차입부채"]),  # 두산테스나처럼 '비유동 차입금' 한 줄로 공시하는 회사(빠지면 순차입금이 크게 작게 나온다)
    "cur_ltd": ("BS", ["ifrs-full_CurrentPortionOfLongtermBorrowings",
                       "ifrs-full_CurrentLoansReceivedAndCurrentPortionOfNoncurrentLoansReceived"],  # 한국카본 3Q26은 이 계정으로만 공시해 23억원이 빠졌다
                ["유동성장기차입금", "유동성장기부채", "유동성장기차입부채"]),
    "cur_bonds": ("BS", ["ifrs-full_CurrentBondsIssuedAndCurrentPortionOfNoncurrentBondsIssued", "dart_CurrentPortionOfBonds"], ["유동성사채"]),  # 1년 안에 만기인 사채(bonds와 따로 더한다)
    # 사채·CB·EB·BW·금융부채로 분류된 RCPS. 덕산네오룩스 3Q26은 사채·CB·RCPS를 '유동/비유동복합금융부채'(표준계정 없음)로만 공시해 1,162억원이 빠졌다
    "bonds": ("BS", ["dart_BondsIssued", "dart_ConvertibleBondsNet", "dart_CurrentPortionOfConvertibleBonds",
                     "dart_ExchangeableBondsNet", "dart_CurrentPortionOfExchangeableBond",
                     "dart_ConvertibleRedeemablePreferredStockLiabilities", "dart_CurrentPortionOfConvertibleRedeemablePreferredStockLiabilities"],
              ["사채", "전환사채", "유동성전환사채", "유동전환사채", "비유동전환사채", "교환사채", "유동성교환사채",
               "신주인수권부사채", "유동성신주인수권부사채", "복합금융부채", "유동복합금융부채", "비유동복합금융부채",
               "상환전환우선주부채", "전환상환우선주부채", "유동성상환전환우선주부채", "유동성전환상환우선주부채"]),
    # 현금성 이외의 유동 여유자금: 공정가치금융자산·단기금융상품(순차입금 계산에 넣는다)
    "st_fvpl": ("BS", ["ifrs-full_CurrentFinancialAssetsAtFairValueThroughProfitOrLossMandatorilyMeasuredAtFairValue",
                       "ifrs-full_CurrentFinancialAssetsAtFairValueThroughProfitOrLoss"], ["당기손익-공정가치금융자산", "당기손익-공정가치측정금융자산"]),
    "st_dep": ("BS", ["dart_ShortTermDepositsNotClassifiedAsCashEquivalents", "ifrs-full_ShorttermDepositsNotClassifiedAsCashEquivalents",
                      "ifrs-full_OtherCurrentFinancialAssets"],
               ["단기금융상품", "단기금융자산", "유동기타금융자산"]),
    "ppe": ("BS", ["ifrs-full_PropertyPlantAndEquipment"], ["유형자산"]),
    "equity": ("BS", ["ifrs-full_Equity"], ["자본총계"]),
    # 지배주주 기준(2026-12-07 도메인 검토: PER·PBR·EPS·BPS는 지배 기준 — 피어 peers.py도 지배 기준). 별도재무제표에는 없어 총계로 채운다
    "ni_ctrl": ("IS", ["ifrs-full_ProfitLossAttributableToOwnersOfParent"],
                ["지배기업소유주지분", "지배기업의소유주지분", "지배기업소유주", "지배기업의소유주에게귀속되는당기순이익"]),
    "nci": ("BS", ["ifrs-full_NoncontrollingInterests"], ["비지배지분"]),  # 비지배지분이 없으면 지배 = 총계
    "equity_ctrl": ("BS", ["ifrs-full_EquityAttributableToOwnersOfParent"],
                    ["지배기업소유주지분", "지배기업의소유주지분", "지배기업의소유주에게귀속되는자본"]),
}
CURRENT = ("ar", "ap")  # 이름으로 찾을 때 비유동 계정(ifrs-full_NoncurrentPayables 등)을 건너뛴다 — 이름이 유동 계정과 같다
SUM_KEYS = {"bonds"}  # 사채·전환사채를 따로 공시하면 모두 더한다(처음 찾은 하나만 쓰면 순차입금이 작게 나온다)
FLOW_IS = [k for k, v in ACC.items() if v[0] == "IS"]
FLOW_CF = [k for k, v in ACC.items() if v[0] == "CF"]
STOCK = [k for k, v in ACC.items() if v[0] == "BS"]
DEBT = ["st_debt", "lt_debt", "cur_ltd", "bonds", "cur_bonds"]


SRC = {}  # (연도, 보고서) → "dartlab CFS" 등: 어디서 어떤 재무제표를 받았는지


def _dartlab(code):
    """다트랩(HuggingFace 미러, DART fnlttSinglAcntAll 원본 행). stockkit provider의 24시간 캐시를 쓴다."""
    try:
        from stockkit.providers import dartlab
        df = dartlab._read(code)
        return df[df.collect_status.astype(str) != "no_data"]
    except Exception as e:  # 미러 장애면 OpenDART만 쓴다
        print(f"[다트랩 실패] {type(e).__name__}: {e}")
        return None


def fetch(corp, year, rc, raw, code=None, lab=None):
    """재무제표 원본 행. 순서: 다트랩 연결 → 다트랩 별도 → OpenDART 연결 → OpenDART 별도.
    자회사가 없던 해(상장 전·초기)는 별도만 있으므로 별도로 받는다(연결만 고집하면 그 해가 비어 버린다)."""
    if lab is not None:
        for fs in ("CFS", "OFS"):
            rows = lab[(lab.bsns_year.astype(str) == str(year)) & (lab.reprt_code.astype(str) == rc) & (lab.fs_div == fs)]
            if len(rows):
                SRC[(year, rc)] = f"dartlab {fs}"
                return rows.where(rows.notna(), None).to_dict("records")
    for fs in ("CFS", "OFS"):
        f = raw / (f"{year}_{rc}.json" if fs == "CFS" else f"{year}_{rc}_OFS.json")
        if not f.exists():
            r = requests.get("https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json", timeout=30, params={
                "crtfc_key": os.environ["DART_API_KEY"], "corp_code": corp, "bsns_year": str(year),
                "reprt_code": rc, "fs_div": fs}).json()
            if r.get("status") not in ("000", "013"):  # 013 = 데이터 없음(아직 미공시)
                raise RuntimeError(f"DART {year} {rc}: {r.get('status')} {r.get('message')}")
            f.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            time.sleep(0.3)
        rows = json.loads(f.read_text(encoding="utf-8")).get("list", [])
        if rows:
            SRC[(year, rc)] = f"opendart {fs}"
            return rows
    return []


def num(v):
    s = str(v or "").replace(",", "").strip()
    if s in ("", "-"):
        return None
    try:
        return int(s) / 1e8  # 억원
    except ValueError:
        return None


def pick(rows, key):
    sj, ids, names = ACC[key]
    sjs = ("IS", "CIS") if sj == "IS" else (sj,)
    rows = [r for r in rows if r.get("sj_div") in sjs]
    if key == "ap":  # 차입금에 매입채무 표준계정을 붙여 공시한 회사(와이지엔터 2022~2023 '단기차입부채')
        rows = [r for r in rows if "차입" not in str(r.get("account_nm"))]
    for i in ids:  # 후보는 적힌 순서가 우선순위다(표의 행 순서가 아니라)
        for r in rows:
            if r.get("account_id") == i:
                return r
    if key in CURRENT:
        rows = [r for r in rows if not re.search("noncurrent|longterm", str(r.get("account_id")), re.I)]
    for n in names:
        for r in rows:
            if r.get("account_nm", "").replace(" ", "") == n:
                return r
    return None


# CAPEX 합계 계정이 없고 자산별로 나눠 공시하는 회사용(예: 더블유씨피). 유형자산만, 무형자산 제외.
PPE_PARTS = ("Land", "Buildings", "Structures", "Machinery", "Vehicles", "ConstructionInProgress",
             "FixturesAndFittings", "Tools", "Facilities", "OtherPropertyPlantAndEquipment")


DEBT_ROW = re.compile("차입금|차입부채|사채|우선주부채|복합금융부채")
NOT_DEBT = re.compile("이자|리스|할인|할증|조정|대가|권|대여|투자|자산|자본|미지급|채무")


def debts(rows, col):
    """재무상태표의 빚 줄을 DEBT 다섯 칸에 나눈다 — 한 줄은 한 칸에만(KCC는 '단기차입금' 줄이 유동성장기 계정에도 걸려 8,549억원을 두 번 더했다).
    아는 이름·계정에 안 걸린 빚 줄(그냥 '차입금' — LG화학 유동분 10.6조원)도 유동·비유동을 가려 더하고, 아래 세부 줄의 합과 같은 제목 줄은 뺀다."""
    bs, out, used = [r for r in rows if r.get("sj_div") == "BS"], dict.fromkeys(DEBT), set()

    def add(k, r):
        used.add(id(r))
        v = num(r.get(col))
        if v is not None:
            out[k] = (out[k] or 0) + v

    for k in ("st_debt", "cur_ltd", "cur_bonds", "bonds", "lt_debt"):
        seen = set()
        while r := pick([x for x in bs if id(x) not in used], k):
            sig = (r.get("account_id"), r.get("account_nm"))
            if sig in seen:   # 같은 줄이 두 번 실린 원본
                used.add(id(r))
                continue
            seen.add(sig)
            add(k, r)
            if k not in SUM_KEYS:
                break
    name = lambda r: str(r.get("account_nm")).replace(" ", "")  # noqa: E731
    is_debt = lambda r: DEBT_ROW.search(name(r)) and not NOT_DEBT.search(name(r))  # noqa: E731
    for i, r in enumerate(bs):
        v = num(r.get(col))
        if id(r) in used or not v or not is_debt(r):
            continue
        s, head = 0.0, False
        for x in bs[i + 1:]:
            if not is_debt(x):
                break
            s += num(x.get(col)) or 0
            head = head or abs(s - v) < 0.02
        if head:
            continue
        acc, n = str(r.get("account_id")).split("_")[-1], name(r)
        cur = acc.startswith(("Current", "Shortterm")) or not acc.startswith(("Noncurrent", "Longterm")) and bool(re.search("(?<!비)유동|단기", n))
        bond = "차입" not in n
        add(("cur_bonds" if bond else "st_debt") if cur else ("bonds" if bond else "lt_debt"), r)
    return out


def val(rows, key, col):
    if key in DEBT:
        return debts(rows, col)[key]
    r = pick(rows, key)
    if r and key == "ni_ctrl":   # 비지배지분이 없는데 지배순이익 ≠ 순이익 = 지배 총포괄손익이면 회사가 칸을 잘못 적은 것(원익머트리얼즈 2020Q1·2021년) — 순이익을 쓴다
        by = lambda i: [num(x.get(col)) for x in rows if x.get("account_id") == f"ifrs-full_{i}"]   # noqa: E731
        v, ni = num(r.get(col)), val(rows, "ni", col)
        if None not in (v, ni) and v != ni and v in by("ComprehensiveIncomeAttributableToOwnersOfParent") \
                and not any(by("NoncontrollingInterests") + by("ProfitLossAttributableToNoncontrollingInterests")):
            return ni
        return v
    if r:
        return num(r.get(col))
    if key == "capex":
        parts = [num(x.get(col)) for x in rows if x.get("sj_div") == "CF"
                 and any(x.get("account_id", "") == f"dart_PurchaseOf{p}" for p in PPE_PARTS)]
        parts = [p for p in parts if p is not None]
        return sum(parts) if parts else None
    return None


OTHER_OP = re.compile("기타|지분법|관계기업|공동기업|보조금|세액공제|연구|개발|대손|손상|환입|금융|투자")


def audit(rows, col="thstrm_amount"):
    """손익·자본 식 검산 → (부호를 뒤집을 칸, 빈칸으로 둘 칸, 영업이익 − (총이익 − 판관비) 중 기타영업손익 등으로 설명되는 금액).
    부호는 모양이 아니라 식으로 정한다: 비용을 음수로 적는 회사도 있고(347850) 환입이 커서 정말 음수인 분기도 있다(033100 판관비).
    식이 안 맞고 이유도 못 찾으면 회사별 예외를 만들지 않고 빈칸 — 틀린 값보다 낫다."""
    v = {k: val(rows, k, col) for k in ("rev", "cogs", "gp", "sga", "op", "equity", "equity_ctrl", "nci")}
    rev, cogs, gp, sga, op = (v[k] for k in ("rev", "cogs", "gp", "sga", "op"))
    flip, blank, gap = set(), set(), 0.0
    near = lambda a, b: abs(a - b) <= max(0.02, abs(b) * 0.005)  # noqa: E731
    if None not in (rev, cogs, gp) and not near(rev - cogs, gp):
        if near(rev + cogs, gp):
            flip.add("cogs")
        else:
            blank |= {"cogs", "gp"}
    elif gp is None and None not in (rev, cogs, op) and cogs < 0 and near(rev + cogs - abs(sga or 0), op) and not near(rev - cogs - (sga or 0), op):
        flip |= {"cogs"} | ({"sga"} if (sga or 0) < 0 else set())
    if None not in (gp, sga, op) and "gp" not in blank and not near(gp - sga, op):
        gap = op - (gp - sga)
        if near(gp + sga, op):
            flip.add("sga")
            gap = 0.0
        else:   # 기타영업손익을 따로 적는 회사(삼성SDI 세액공제, YG엔터)는 그 줄로 차이가 설명된다
            xs = [x for r in rows if r.get("sj_div") in ("IS", "CIS") and OTHER_OP.search(str(r.get("account_nm"))) and (x := num(r.get(col)))]
            xs = [s * x for x in xs for s in (1, -1)]
            if not (any(near(x, gap) for x in xs) or any(near(x + y, gap) for i, x in enumerate(xs) for y in xs[i + 1:])):
                blank.add("sga")
                gap = 0.0
    g = {k: next((num(r.get(col)) for r in rows if r.get("sj_div") == "BS" and r.get("account_id") == f"ifrs-full_{i}"), None)
         for k, i in (("a", "Assets"), ("l", "Liabilities"))}
    if None not in (g["a"], g["l"], v["equity"]) and not near(g["a"] - g["l"], v["equity"]):
        blank |= {"equity", "equity_ctrl"}
    elif None not in (v["equity"], v["equity_ctrl"], v["nci"]) and not near(v["equity_ctrl"] + v["nci"], v["equity"]):
        blank.add("equity_ctrl")
    return flip, blank, round(gap, 2)


def loose_cash(rows, col="thstrm_amount"):
    """순차입금에 안 넣은 유동 금융자산 줄 [(이름, 억원)] — 빈칸을 0으로 본 것이 맞는지 사람이 확인할 재료."""
    used = {id(pick(rows, k)) for k in ("cash", "st_fvpl", "st_dep")}
    return [(r["account_nm"], round(v, 1)) for r in rows if r.get("sj_div") == "BS" and id(r) not in used
            and re.search("금융자산|금융상품|예금|예치금", str(r.get("account_nm"))) and not re.search("비유동|장기|손익$|평가|적립", str(r.get("account_nm")).replace(" ", ""))
            and not re.search("noncurrent|longterm|reserve", str(r.get("account_id")), re.I) and (v := num(r.get(col))) and v > 10]


def cur_lease(rows, col="thstrm_amount"):
    """유동 리스부채(억원) — FnGuide는 '유동성장기부채' 줄에 이것을 합치고 네이버증권에는 따로 줄이 없다(삼성전기). 없으면 None."""
    v = [num(r.get(col)) for r in rows if r.get("sj_div") == "BS" and (
        r.get("account_id") == "ifrs-full_CurrentLeaseLiabilities"
        or "ifrs-full" not in str(r.get("account_id")) and re.match("유동(성)?(금융)?리스부채", str(r.get("account_nm")).replace(" ", "")))]
    return next((x for x in v if x is not None), None)


def borrow_flow(rows):
    """현금흐름표 차입금·사채 조달 − 상환(분기 보고서는 연초부터 누적, 억원). 해당 줄이 없으면 None.
    부호는 이름으로: '상환·감소'는 −, '증가(감소)·증감'은 공시 부호 그대로, 나머지(증가·차입·발행)는 +. 이자·리스는 뺀다."""
    hit = [r for r in rows if r.get("sj_div") == "CF" and re.search("차입|사채", str(r.get("account_nm")))
           and not re.search("이자|리스", str(r.get("account_nm")))]
    if not hit:
        return None
    s = 0.0
    for r in hit:
        v, n = num(r.get("thstrm_amount")) or 0.0, r["account_nm"]
        s += v if re.search(r"증가\(감소\)|증감", n) else -abs(v) if re.search("상환|감소", n) else abs(v)
    return s


def fill_by_flow(debt, flow):
    """빈 차입금 분기를 이웃 분기 잔액 ± 그 사이 순차입(현금흐름표 누적값의 분기 차이)으로 채운다 — 앞에서 뒤로, 그다음 뒤에서 앞으로.
    환율·상각·비현금 변동은 빠진 근사값(104830 2022: 계산 790.8 vs 공시 810.3억). debt를 고치고 채운 분기 목록을 돌려준다."""
    seq = {q: int(q[:4]) * 4 + int(q[-1]) for q in debt.index}

    def step(q):  # 전 분기 말 → q 분기 말 순차입
        f = flow.get(q)
        if f is None:   # 현금흐름표는 있는데 차입·상환 줄이 없는 분기 = 잔액 그대로
            return 0.0 if q in flow else None
        return f if q.endswith("Q1") else f - (flow.get(f"{q[:4]}Q{int(q[-1]) - 1}") or 0.0)

    done = []
    for order in (list(debt.index), list(debt.index)[::-1]):
        for o, q in zip(order, order[1:]):
            if pd.notna(debt[q]) or pd.isna(debt[o]) or abs(seq[o] - seq[q]) != 1:
                continue
            fwd = seq[o] < seq[q]
            s = step(q if fwd else o)
            if s is not None:
                debt[q] = max(0.0, debt[o] + s if fwd else debt[o] - s)
                done.append(q)
    return sorted(done)


def outflow(v):
    """CAPEX는 출처(OFS/CFS)마다 부호가 달라 양의 유출액으로 통일한다."""
    return None if v is None else abs(v)


def sub(a, b):
    return None if a is None or b is None else a - b


GROUPS = (("rev", "cogs", "gp", "sga", "op"), ("ni", "ni_ctrl"), ("equity", "equity_ctrl"))  # 재작성은 묶음째 반영한다(매출만 새 기준이면 이익률이 틀린다). 자본은 연말 잔액만
NAMES = {"rev": "매출", "cogs": "매출원가", "gp": "매출총이익", "sga": "판관비", "op": "영업이익", "ni": "순이익", "ni_ctrl": "지배순이익", "equity": "자본총계", "equity_ctrl": "지배자본"}


def restated(L):
    """뒤 보고서의 비교 열(전기·전전기·전년 동기)이 당초 공시와 다른 손익·연말 자본 → (연간 {(연도, 항목)}, 분기 {(연도, 분기, 항목)}, 기록 목록).

    L = {(연도, 분기): 원본 행}. 연간은 늘 최신 값. 분기는 1~3분기를 연간과 같은 기준으로 맞출 수 있을 때만 바꾼다 —
    새·옛 기준을 섞으면 4분기(연간 − 1~3분기)가 크게 틀어진다(삼성SDI 2023: 3분기만 새 기준). 못 맞추면 분기는 당초 값으로 두고 기록에 남긴다."""
    def later(y, q, yy, col, k):
        """(yy, q) 보고서 비교 열의 값. 재무제표 구분이 다르거나 당초 보고서(정정본 포함)보다 먼저 낸 보고서면 None."""
        a, b = L.get((y, q)), L.get((yy, q))
        if not a or not b or SRC.get((y, RPT[q]), "")[-3:] != SRC.get((yy, RPT[q]), "")[-3:] or b[0]["rcept_no"] <= a[0]["rcept_no"]:
            return None
        return val(b, k, col) or None

    def diff(y, q, g, cols):
        """{항목: (새 값, 보고서 연도, 열)} — 0.5억원 넘게 다른 것만."""
        out = {}
        for k in g:
            old = val(L.get((y, q)) or [], k, "thstrm_amount")
            new = next(((v, yy, c) for yy, c in cols if (v := later(y, q, yy, c, k)) is not None), None)
            if old is not None and new and abs(new[0] - old) > 0.5:
                out[k] = new
        return out if g[0] in out or "ni" not in g else {}  # 순이익은 그대로인데 지배순이익만 다르면 계정을 달리 잡은 것

    def disc(rows, col):
        return next((v for r in rows if r.get("sj_div") in ("IS", "CIS") and "주당" not in r.get("account_nm", "")
                     and ("ProfitLossFromDiscontinuedOperations" in str(r.get("account_id")) or "중단영업" in r.get("account_nm", ""))
                     and (v := num(r.get(col))) is not None), 0)

    ann, qtr, log = {}, {}, []
    for y in sorted({y for y, _ in L}):
        A = {g: diff(y, 4, g, ((y + 2, "bfefrmtrm_amount"), (y + 1, "frmtrm_amount"))) for g in GROUPS}
        Q = {(g, q): diff(y, q, g, ((y + 1, "frmtrm_q_amount"),)) for g in GROUPS for q in (1, 2, 3)}
        for g in GROUPS:
            if A[g]:
                ok = "equity" in g or all(Q[g, q] for q in (1, 2, 3))
            else:  # 연간은 그대로: 연간이 이미 새 기준인지 확인될 때만(다음 해 사업보고서가 있거나, 이 해 사업보고서가 전년을 이미 고쳤을 때)
                ok = any(later(y, 4, y + 1, "frmtrm_amount", k) is not None for k in g) or bool(diff(y - 1, 4, g, ((y, "frmtrm_amount"),)))
            for q, D in [(4, A[g])] + [(q, Q[g, q]) for q in (1, 2, 3)]:
                for k, (v, yy, col) in D.items():
                    src, old = L[yy, q], L[y, q]
                    ni = "ni" in (A[GROUPS[1]] if q == 4 else Q[GROUPS[1], q])
                    why = [w for w, c in (("중단영업 재분류(사업 범위가 바뀜)", abs(disc(src, col) - disc(old, "thstrm_amount")) > 0.5),
                                          ("순이익도 바뀜(회계 정정·회계정책 변경·합병 — 원문 확인)", ni)) if c]
                    if q == 4:
                        ann[y, k] = v
                    elif ok:
                        qtr[y, q, k] = v
                    log.append({"기간": str(y) if q == 4 else f"{y}Q{q}", "항목": NAMES[k], "당초": round(val(old, k, "thstrm_amount"), 2), "재작성": round(v, 2),
                                "근거": f"{yy}{'년 사업보고서' if q == 4 else f'Q{q} 보고서'} {src[0]['rcept_no']}",
                                "구분": " + ".join(why) or "구별 안 됨(순이익은 그대로 — 표시 재분류일 수 있음, 원문 확인)", "분기 반영": "예" if ok else "아니오"})
    return ann, qtr, log


def restated_note(log):
    """수집 기록에 남길 경고 한 줄(연간은 매출·영업이익·순이익만, 나머지는 restated.csv)."""
    out = []
    for p in dict.fromkeys(x["기간"] for x in log):
        rows = [x for x in log if x["기간"] == p]
        s = "·".join(f"{x['항목']} {x['당초']:,.1f}→{x['재작성']:,.1f}" for x in rows if x["항목"] in ("매출", "영업이익", "순이익"))
        if not s:
            continue
        no = any(x["분기 반영"] == "아니오" for x in rows)
        out.append(f"{p} {s} [{' / '.join(dict.fromkeys(x['구분'] for x in rows))}]"
                   + ("" if not no else " 분기는 당초 값 그대로 — 재작성된 분기 값이 없어 분기 합이 연간과 다르다" if "Q" not in p
                      else " 반영 안 함 — 연간·다른 분기와 기준을 맞출 수 없다"))
    return "[경고] 재작성 실적(restated.csv): " + " | ".join(out) if out else None


def ytd_check(L, y):
    """3Q 누적 - 1~3Q 합(당초 공시끼리). 상장 첫해처럼 1·2Q 보고서가 없으면 검산할 수 없으니 건너뛴다."""
    out = []
    if not all(L[n] for n in (1, 2, 3)):
        return out
    for k in ("rev", "op"):
        cum = val(L[3], k, "thstrm_add_amount")
        s = [val(L[n], k, "thstrm_amount") for n in (1, 2, 3)]
        if cum is not None and None not in s:
            out.append({"year": y, "item": k, "check": "3Q누적-합", "diff": round(cum - sum(s), 2)})
    return out


def derive(d):
    """비율·여유자금·순차입금·운전자본·TTM 열. fnguide_first.py도 값을 바꾼 뒤 이걸로 다시 계산한다."""
    d["gpm"] = d.gp / d.rev * 100
    d["opm"] = d.op / d.rev.where(d.rev != 0) * 100   # 매출 0인 분기(바이오)는 빈칸 — 무한대로 찍혔다
    d["cogs_r"] = d.cogs / d.rev * 100
    d["sga_r"] = d.sga / d.rev * 100
    d["capex_r"] = d.capex / d.rev * 100
    d["liquid"] = d[["cash", "st_fvpl", "st_dep"]].sum(axis=1, min_count=1)  # 현금 + 바로 쓸 수 있는 유동 금융자산
    d["net_debt"] = d.debt - d.liquid
    d["nwc"] = d.ar + d.inv - d.ap
    # TTM: 최근 4개 분기 합
    basis = d.src.astype(str).str.split().str[-1]  # CFS/OFS
    seq = pd.Series([int(i[:4]) * 4 + int(i[-1]) for i in d.index], index=d.index)
    ok = (basis.eq(basis.shift(3)) & basis.eq(basis.shift(2)) & basis.eq(basis.shift(1)) & (seq - seq.shift(3)).eq(3))
    for k in ("rev", "op"):  # 연결·별도가 섞이거나 빠진 분기가 있으면 TTM을 만들지 않는다
        d[f"{k}_ttm"] = d[k].rolling(4, min_periods=4).sum().where(ok)
    d["opm_ttm"] = d.op_ttm / d.rev_ttm * 100
    return d


def build(name, start=2020, end=None):
    corp, code = get_corp_code(name)
    end = end or pd.Timestamp.today().year
    raw = DATA / code / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    rec, chk, ann, lump, filled, flow, lease = [], [], [], [], [], {}, {}
    lab = _dartlab(code)
    reports = {(y, q): fetch(corp, y, RPT[q], raw, code, lab) for y in range(start, end + 1) for q in (1, 2, 3, 4)}
    new_a, new_q, log = restated(reports)
    aud = {k: audit(r) for k, r in reports.items() if r}

    def ok(y, q, k, v):
        """검산 결과 반영: 식이 안 맞는 칸은 빈칸, 부호가 반대인 칸은 뒤집는다."""
        flip, blank, _ = aud[y, q]
        return None if k in blank or v is None else -v if k in flip else v

    for y in range(start, end + 1):
        L = {q: reports[y, q] for q in (1, 2, 3, 4)}
        if L[4]:  # 연간은 사업보고서 값을 그대로(분기 보고서가 빠진 해도 연간은 있다: 상장 첫해 등)
            ann.append({"year": str(y), **{k: new_a.get((y, k), val(L[4], k, "thstrm_amount")) for k in ("rev", "op", "ni", "ni_ctrl")}})
        cf_prev = {k: 0.0 for k in FLOW_CF}
        for q in (1, 2, 3, 4):
            if not L[q]:
                continue
            row = {"q": f"{y}Q{q}", "src": SRC.get((y, RPT[q]), "")}
            for k in FLOW_IS:
                if q < 4:
                    row[k] = ok(y, q, k, new_q.get((y, q, k), val(L[q], k, "thstrm_amount")))
                else:  # 4Q = 연간 - 1~3Q. 상장 첫해처럼 1·2Q 보고서가 없으면 연간 - 3Q 누적(thstrm_add_amount)
                    parts = [rec_q.get(k) for rec_q in rec if rec_q["q"].startswith(f"{y}Q")]
                    a = ok(y, 4, k, val(L[4], k, "thstrm_amount"))
                    if any((y, n, k) in new_q for n in (1, 2, 3)):  # 분기도 새 값이면 연간도 새 값에서 뺀다(아니면 둘 다 당초 값)
                        a = ok(y, 4, k, new_a.get((y, k), val(L[4], k, "thstrm_amount")))
                    cum3 = ok(y, 3, k, val(L[3], k, "thstrm_add_amount")) if L[3] else None
                    if a is not None and len(parts) == 3 and None not in parts:
                        row[k] = a - sum(parts)
                    elif a is not None and cum3 is not None:
                        row[k] = a - cum3
                    else:
                        row[k] = None
            for k in FLOW_CF:
                ytd = val(L[q], k, "thstrm_amount")
                if k == "capex":
                    ytd = outflow(ytd)
                row[k] = sub(ytd, cf_prev[k]) if cf_prev[k] is not None else None
                cf_prev[k] = ytd
            for k in STOCK:
                row[k] = ok(y, q, k, new_a.get((y, k) if q == 4 else None, val(L[q], k, "thstrm_amount")))
            if (v := cur_lease(L[q])) is not None:
                lease[row["q"]] = v
            if any(r.get("sj_div") == "CF" for r in L[q]):
                flow[row["q"]] = borrow_flow(L[q])
            if all(row[k] is None for k in DEBT) and any(r.get("account_id") == "ifrs-full_TradeAndOtherCurrentPayables" for r in L[q]):
                # 차입금 줄 없이 '매입채무 및 기타채무' 합산만 있다 — 차입금이 그 안에 섞였을 수 있다(104830 2022Q1 단기차입금 260억)
                prior = {k: val(reports.get((y + 1, 4)) or [], k, "frmtrm_amount") for k in DEBT} if q == 4 else {}
                if any(v is not None for v in prior.values()):  # 연말은 다음 해 사업보고서 재무상태표 전기 칸(공시 값, 104830 2021년 말 260억)
                    row.update(prior)
                    filled.append(row["q"])
                else:
                    lump.append(row["q"])
            rec.append(row)
            if q == 3:  # 검산: 3Q 누적 = 1~3Q 합
                for c in ytd_check(L, y):  # 뒤 보고서로 재작성한 분기는 3Q 누적이 이미 새 기준이라(삼성SDI 2024 중단영업) 반영한 값으로 다시 잰다
                    fix = sum(val(L[n], c["item"], "thstrm_amount") - new_q[y, n, c["item"]] for n in (1, 2, 3) if (y, n, c["item"]) in new_q)
                    chk.append({**c, "diff": min(c["diff"], round(c["diff"] + fix, 2), key=abs)})
    df = pd.DataFrame(rec).set_index("q")
    d = df
    d["sga"] = d.sga.astype(float).fillna((d.gp - d.op).astype(float))  # 판관비를 항목별로만 공시한 분기(한국카본 4Q24~) — 매출총이익 - 영업이익
    debt_cols = DEBT
    # 빚 줄을 하나라도 찾은 분기는 재무상태표의 빚 줄을 다 훑은 것이라 나머지 칸은 0. 하나도 못 찾은 분기는 0이 아니라 모르는 것(빈칸)
    d[debt_cols] = d[debt_cols].astype(float)
    d[debt_cols] = d[debt_cols].where(d[debt_cols].isna().all(axis=1), d[debt_cols].fillna(0))
    d["debt"] = d[debt_cols].sum(axis=1, min_count=1)
    debt = d.debt.copy()
    calc = fill_by_flow(debt, flow)   # 빈 분기는 이웃 잔액 ± 현금흐름표 차입·상환(계산값, 항목별 칸은 빈칸)
    d["debt"] = debt
    lump = [q for q in lump if q not in calc]
    none = [q for q in d.index[d.debt.isna()] if q not in lump]
    (raw / "cur_lease.json").write_text(json.dumps(lease), encoding="utf-8")   # crosscheck.with_lease가 이자발생부채 총액에서 뺀다
    (raw / "borrow_flow.json").write_text(json.dumps(flow), encoding="utf-8")   # fnguide_first가 최근 분기 차입금을 확인한 뒤 과거 빈칸을 잇는다
    ofs = d.src.astype(str).str.endswith("OFS") | d.nci.fillna(0).eq(0)  # 별도재무제표·비지배지분 없는 연결은 총계가 곧 지배 몫
    for c, t in (("ni_ctrl", "ni"), ("equity_ctrl", "equity")):
        d[c] = d[c].where(~ofs | d[c].notna(), d[t])
    derive(d)
    out = DATA / code
    d.round(2).to_csv(out / "quarterly.csv", encoding="utf-8-sig")
    if ann:
        pd.DataFrame(ann).set_index("year").round(2).to_csv(out / "annual.csv", encoding="utf-8-sig")
    pd.DataFrame(chk).to_csv(out / "checks.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(log, columns=["기간", "항목", "당초", "재작성", "근거", "구분", "분기 반영"]).to_csv(out / "restated.csv", index=False, encoding="utf-8-sig")
    lump_w = lump and (f"[경고] {', '.join(lump)} 차입금·순차입금 빈칸 — 재무상태표에 차입금 줄이 없고 '매입채무 및 기타채무'(유동)에 섞여 있다"
                       ". 값은 그 분기 주석 '차입금'에서 확인")
    none_w = none and (f"[경고] {', '.join(none)} 차입금·순차입금 빈칸 — 재무상태표에서 차입금 줄을 못 찾았다. 빚이 없는 회사인지 이름이 다른 줄인지 최신 주석 '차입금'에서 확인")
    bad = {f"{y}Q{q}": b for (y, q), (_, b, _) in aud.items() if b}
    bad_w = bad and "[경고] 식이 안 맞아 빈칸으로 둔 칸(매출 − 원가 = 총이익 − 판관비 = 영업이익, 자산 − 부채 = 자본): " + ", ".join(f"{k} {'·'.join(sorted(b))}" for k, b in bad.items())
    flips = {f"{y}Q{q}": f for (y, q), (f, _, _) in aud.items() if f}
    flip_w = flips and "[참고] 비용을 음수로 적은 보고서라 부호를 바꿈: " + ", ".join(f"{k} {'·'.join(sorted(f))}" for k, f in flips.items())
    ly, lq = max(aud) if aud else (None, None)
    loose = loose_cash(reports[ly, lq]) if ly else []
    loose_w = loose and (f"[경고] {ly}Q{lq} 순차입금에 안 넣은 유동 금융자산: " + ", ".join(f"{n} {v:,}억원" for n, v in loose)
                         + " — 바로 쓸 수 있는 돈이면 주석 확인 뒤 estimate_plan net_cash_adj에 적는다")
    calc_w = calc and (f"[경고] {', '.join(calc)} 차입금 계산값 — 재무상태표에 차입금 줄이 없어('매입채무 및 기타채무'에 섞임) 이웃 분기 잔액 ± 현금흐름표 "
                       "차입·상환으로 계산(환율·비현금 변동 빠짐, 단기·장기 칸은 빈칸). 인용 전 그 분기 주석 '차입금'과 대조")
    filled_w = filled and (f"[참고] {', '.join(filled)} 차입금은 다음 해 사업보고서 재무상태표 전기 칸(공시 값) — 그해 재무상태표엔 차입금 줄이 없다")
    d.attrs["warn"] = [w for w in (ap_note(reports, d), restated_note(log), lump_w, none_w, calc_w, filled_w, bad_w, flip_w, loose_w) if w]
    if name.isdigit():  # 종목코드로 실행하면 이름은 DART 기업개황의 종목명으로(코드가 이름 자리에 들어가지 않게)
        info = requests.get("https://opendart.fss.or.kr/api/company.json", timeout=30,
                            params={"crtfc_key": os.environ["DART_API_KEY"], "corp_code": corp}).json()
        name = info.get("stock_name") or info.get("corp_name") or name
    meta = {"name": name, "code": code, "corp_code": corp}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    try:  # 과거 EPS·BPS 소급 조정(facts_calc.rights_factors) 재료 — 실패해도 재무 패널은 살린다
        rights_issues(corp, code, start)
    except Exception as e:  # noqa: BLE001
        print(f"[경고] 유상증자 권리락 수집 실패(과거 EPS 소급 조정 없음): {e}")
    return d, chk, meta


def ap_note(reports, d):
    """최신 분기 매입채무가 빈칸이고 '매입채무 및 기타채무' 합산 계정만 있으면 알린다(주석에서 매입채무만 찾아야 한다)."""
    if not len(d) or pd.notna(d.ap.iloc[-1]):
        return None
    y, q = int(d.index[-1][:4]), int(d.index[-1][-1])
    v = next((num(r.get("thstrm_amount")) for r in reports[y, q] if r.get("account_id") == "ifrs-full_TradeAndOtherCurrentPayables"), None)
    return v and (f"[경고] {d.index[-1]} 매입채무 빈칸 — 재무상태표에는 미지급금이 섞인 '매입채무 및 기타채무'(유동) {v:,.1f}억원만 있다. "
                  "매입채무는 주석에서 확인(순운전자본도 빈칸)")


def parse_exright(t):
    """KRX 권리락 공시 본문 → 권리락 실시일."""
    m = re.search(r"권리락\s*실시일.*?(\d{4}-\d{2}-\d{2})", t)
    return m.group(1) if m else None


def parse_final_price(t):
    """유상증자 최종발행가액확정 본문 → (확정 발행가, 신주 수)."""
    p, n = re.search(r"확정가액\s*\(원\)\s*([\d,]+)", t), re.search(r"주식수\s*\(주\)\s*([\d,]+)", t)
    return (int(p.group(1).replace(",", "")), int(n.group(1).replace(",", ""))) if p and n else None


def rights_issues(corp, code, start=2020):
    """거래소 공시(권리락(유상증자) + 바로 뒤 최종발행가액확정) → data/{코드}/rights_issues.json [{권리락일, 발행가, 신주수, rcept}]."""
    from filings_detail import text
    rows, page = [], 1
    while True:
        r = requests.get("https://opendart.fss.or.kr/api/list.json", timeout=30, params={
            "crtfc_key": os.environ["DART_API_KEY"], "corp_code": corp, "bgn_de": f"{start}0101", "end_de": "20991231",
            "pblntf_ty": "I", "page_no": page, "page_count": 100}).json()
        rows += r.get("list", [])
        if page >= int(r.get("total_page", 1) or 1):
            break
        page += 1
    fin = sorted((x for x in rows if "최종발행가액확정" in x["report_nm"]), key=lambda x: x["rcept_dt"])
    out = []
    for x in (x for x in rows if "권리락" in x["report_nm"] and "유상" in x["report_nm"]):
        ex = parse_exright(text(x["rcept_no"]))
        f = next((y for y in fin if y["rcept_dt"] >= x["rcept_dt"]), None)
        pf = parse_final_price(text(f["rcept_no"])) if f else None
        if ex and pf:
            out.append({"권리락일": ex, "발행가": pf[0], "신주수": pf[1], "rcept": [x["rcept_no"], f["rcept_no"]]})
        else:
            print(f"[경고] 권리락 {x['rcept_no']}: 실시일 또는 확정 발행가를 못 읽었다 — 그 증자는 소급 조정에서 빠진다")
    (DATA / code / "rights_issues.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main(argv):
    """검산(3Q 누적 = 1~3Q 합) 차이 0.5억원 초과면 1 — '실패한 단계'에 보인다. quarterly.csv는 새로 써지고 meta.json도 있으니
    수집·--finish를 멈추지는 않는다(research.collect·still_failed)."""
    d, chk, meta = build(argv[0], int(argv[1]) if len(argv) > 1 else 2020)
    print(meta)
    print(d[["rev", "op", "opm", "rev_ttm", "op_ttm", "cfo", "capex", "net_debt", "inv"]].round(1).tail(12).to_string())
    bad = [c for c in chk if abs(c["diff"]) > 0.5]
    print("검산 차이 없음" if not bad else bad)
    miss = d.iloc[-1][d.iloc[-1].isna()].index.tolist()
    print("최신 분기 빈 항목:", miss)
    for w in d.attrs.get("warn", []):
        print(w)
    if bad:
        print("[실패] 검산 차이(3Q 누적 ≠ 1~3Q 합, checks.csv): " + ", ".join(f"{c['year']} {c['item']} {c['diff']:+,.1f}" for c in bad), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))

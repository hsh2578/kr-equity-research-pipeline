"""사업의 내용 표 → 분기 시계열. 표 위치·행 이름은 Claude가 종목마다 쓴 recipe.json을 따른다.

    python biz_series.py 290550   → data/{코드}/biz_quarterly.csv (+ 검산 출력)

recipe.json:
{"series": [{"name": "스마트폰", "hint": "매출 실적", "row": ["제품","스마트폰","소계"],
             "scale": 1e-5, "cum": true}, ...]}
- hint: 이 글자가 나온 뒤 처음 만나는 표들 중 row가 있는 첫 표
- row: 행 앞쪽 셀들(공백 무시). 값 = 그 뒤 첫 번째 숫자 칸(= 당기)
- col: 그 뒤 몇 번째 숫자를 읽을지(1부터, 기본 1). 가동률 표처럼 한 행에 가동가능시간·실제가동시간이 있으면 "col": 2
- exact: true면 row 바로 뒤 칸이 숫자인 행만 — '합계,합계,합계'가 '합계,합계,합계,수출' 행에 먼저 걸리는 것 방지
- scale: 단위 변환(천원→억원 1e-5, 천점→백만점 1e-3), cum: 누적값이면 분기 환산(분기값이 음수면 기준 변경으로 보고 빈칸 + '기준변경' 열 + biz_warnings.md — 손익처럼 음수가 정상이면 signed: true)
- '-' 는 0, 행 자체가 없으면 빈칸
"""
import io
import json
import re
import sys
from pathlib import Path

import pandas as pd

from dart_doc import business_section

DATA = Path(__file__).resolve().parent / "data"


def norm(s):
    return re.sub(r"\s+", "", str(s))


def number(s):
    s = norm(s).replace(",", "").replace("%", "")
    if s in ("-", "—"):
        return 0.0
    neg = s.startswith("(") and s.endswith(")")
    try:
        v = float(s.strip("()"))
    except ValueError:
        return None
    return -v if neg else v


def parts(html):
    """[(text, None) | (None, DataFrame)] 순서대로."""
    out = []
    for p in re.split(r"(<TABLE.*?</TABLE>)", html, flags=re.S | re.I):
        if p[:6].upper() == "<TABLE":
            try:
                out.append((None, pd.read_html(io.StringIO(p))[0].astype(str)))
            except (ValueError, IndexError):
                pass
        else:
            t = norm(re.sub(r"<[^>]+>", " ", p))
            if t:
                out.append((t, None))
    return out


def find(ps, hint, row, col=1, exact=False):
    """row: ["제품","와치","소계"] 또는 별칭 목록 [["제품","웨어러블","소계"], ["제품","와치","소계"]].
    col: row 뒤 몇 번째 숫자(1부터). exact: row 바로 뒤 칸이 숫자인 행만(라벨 칸이 더 붙은 행은 건너뜀)."""
    h = norm(hint)
    alts = [[norm(x) for x in r] for r in (row if isinstance(row[0], list) else [row])]
    started = False
    for text, df in ps:
        if text is not None:
            started = started or h in text
            continue
        if not started:
            continue
        for _, r in df.iterrows():
            cells = [norm(c) for c in r.values]
            for want in alts:
                if cells[:len(want)] == want:
                    rest = cells[len(want):]
                    if exact and (not rest or number(rest[0]) is None):
                        continue
                    nums = [v for v in map(number, rest) if v is not None]
                    if len(nums) >= col:
                        return nums[col - 1]
    return None


def build(code):
    recipe = json.loads((DATA / code / "recipe.json").read_text(encoding="utf-8"))
    idx = pd.read_csv(DATA / code / "biz" / "index.csv", dtype=str)
    ytd = {}
    for q, rc in zip(idx.q, idx.rcept):
        ps = parts(business_section((DATA / code / "doc_cache" / f"{rc}.html").read_text(encoding="utf-8")))
        # absent0: 행이 없으면 그 분기엔 해당 품목 매출이 없던 것(0)으로 본다
        ytd[q] = {s["name"]: (v if (v := find(ps, s["hint"], s["row"], s.get("col", 1), s.get("exact", False))) is not None
                              or not s.get("absent0") else 0.0)
                  for s in recipe["series"]}
    out, neg = quarterly(pd.DataFrame(ytd).T.sort_index(), recipe)
    out.round(3).to_csv(DATA / code / "biz_quarterly.csv", encoding="utf-8-sig")
    return out, neg


FLAG = "기준변경"  # biz_quarterly.csv 열: 기준 변경으로 비운 계열 이름(;로 구분). charts.biz_set이 그 분기를 도표에서 뺀다


def quarterly(ytd, recipe):
    """연누적 → 분기 환산 + 묶음·비율. 공시가 연누적을 소급 수정(분류·산정 기준 변경)하면 분기 환산이 음수가 된다
    (피엠티 2025Q3 생산능력 -135장) — 그 값은 실제 분기 실적이 아니므로 빈칸으로 두고 FLAG 열에 적는다.
    그 계열로 만든 묶음·비율도 같은 분기는 빈칸. 반환: (분기 표, [(분기, 계열, 음수값)])."""
    out = pd.DataFrame(index=ytd.index)
    flag = {q: [] for q in ytd.index}
    neg = []
    for s in recipe["series"]:
        v = ytd[s["name"]] * s.get("scale", 1)
        if s.get("cum"):  # 누적 → 분기: 1Q는 그대로, 나머지는 같은 해 직전 분기 누적을 뺀다(없으면 빈칸)
            v = pd.Series({q: x if q.endswith("Q1") else x - v.get(f"{q[:5]}{int(q[-1]) - 1}", float("nan"))
                           for q, x in v.items()})
            if not s.get("signed"):  # 손익처럼 음수가 정상인 계열은 recipe에 "signed": true
                for q in v.index[v < 0]:
                    neg.append((q, s["name"], float(v[q])))
                    flag[q].append(s["name"])
                v = v.mask(v < 0)
        out[s["name"]] = v

    def spread(k, cols):  # 구성 계열이 비워진 분기는 묶음·비율도 비운다(부분 합·엉뚱한 비율 방지)
        for q in out.index:
            if set(cols) & set(flag[q]):
                out.loc[q, k] = float("nan")
                flag[q].append(k)

    for k, cols in recipe.get("sums", {}).items():  # 차트용 묶음. "-이름"은 뺀다(예: 모빌리티 = 합계 - 방산 - …)
        plus, minus = [c for c in cols if c[0] != "-"], [c[1:] for c in cols if c[0] == "-"]
        out[k] = out[plus].sum(axis=1, min_count=1) - (out[minus].sum(axis=1) if minus else 0)
        spread(k, plus + minus)
    for k, (a, b) in recipe.get("ratios", {}).items():
        out[k] = out[a] / out[b] * 100
        spread(k, [a, b])
    out[FLAG] = [";".join(flag[q]) for q in out.index]
    return out, neg


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    code = sys.argv[1]
    out, neg = build(code)
    print(out.round(1).to_string())
    rec = json.loads((DATA / code / "recipe.json").read_text(encoding="utf-8"))
    bad = []
    for total, parts_ in rec.get("part_checks", {}).items():  # 부분 합 = 전체인지(품목 하나를 빠뜨리면 차트 합계가 틀린다)
        q = out[[total] + parts_].dropna()
        gap = (q[parts_].sum(axis=1) - q[total]).round(1)
        bad += [f"{k} {total}: 부분합-전체 {v:+}억원" for k, v in gap.items() if abs(v) > max(1.0, abs(q.loc[k, total]) * 0.02)]
    print("\n부분합 검산:", "; ".join(bad) if bad else "통과")
    # 누적 공시를 분기로 바꾸면 보고서 중간의 기준 변경(중단사업 제외·비교연도 재작성)이 그 분기에 몰린다(삼성SDI 2024Q3 전자재료 음수).
    # quarterly()가 그 값을 빈칸으로 두고 기준변경 열에 적는다(도표는 그 분기를 자동 제외)
    warn = [f"{q} {n}: 분기값 {v:,.0f} 음수 → 빈칸 처리(biz_quarterly.csv {FLAG} 열)" for q, n, v in neg]
    chk = rec.get("check_total")
    if chk:  # 품목 합 vs DART 재무 매출(억원)
        fin = pd.read_csv(DATA / code / "quarterly.csv", index_col=0)
        rev = fin.rev.reindex(out.index)
        diff = (out[chk].sum(axis=1, min_count=1) - rev).round(1)
        print("\n품목합-재무매출(억원):", diff.to_dict())
        warn += [f"{q}: 품목합-재무매출 {v:+,.0f}억원({v / rev[q] * 100:+.0f}%)" for q, v in diff.items()
                 if pd.notna(v) and rev[q] and abs(v) > abs(rev[q]) * 0.03]
    wf = DATA / code / "biz_warnings.md"
    if warn:
        msg = ["# 사업의 내용 시계열 경고 — 기준 변경 의심 분기(본문·도표에 인용 전 원문 확인, 쓰면 '기준 변경' 표시)", ""] + [f"- {w}" for w in warn]
        wf.write_text("\n".join(msg) + "\n", encoding="utf-8")
        print("\n[경고] 기준 변경 의심:", "; ".join(warn), f"→ {wf.name}")
    elif wf.exists():
        wf.unlink()
    if bad:  # 경고 파일을 먼저 갱신한 뒤 멈춘다(옛 경고가 남지 않게)
        sys.exit(1)

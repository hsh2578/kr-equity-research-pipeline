"""핵심 주장표(data/{코드}/claims.md) 검사 — 본문을 쓰기 전에 해석(원인·비교·기준선·구조·확정도)을 한 줄씩 적어 검수받는다.

    python claims.py {코드}          꼴과 근거가 실제로 있는지(실행 A가 쓴 직후)
    python claims.py {코드} --ready  + 주장마다 검수 판정이 있고 '고침'이 모두 처리됐는지(실행 B를 띄우기 전 관문)

왜: 여섯 종목 첫 검수의 심각 지적 33건 중 23건이 숫자가 아니라 해석 문장이었다(이유·비교·결론이 표·추정·원문과 어긋남).

claims.md 한 줄에 주장 하나 — 칸은 ' | ' 다섯 개:
- C01 | 원인 | 04 | 2027년 영업이익이 줄어드는 가장 큰 이유는 A 부문 매출 감소다 | 근거: n:op.2027F, estimate_tables.md, [R03-p12] / 셈: A −120억, B −40억, 판관비 +10억
  번호  C01~ (실행 B가 본문을 쓰다 더한 주장은 B01~ — 마지막 검수가 먼저 본다)
  종류  원인 · 비교 · 기준선 · 구조 · 확정도
  절    본문 절 번호 두 자리(01~12)
  근거  [R03-p12] 꼴 원문 쪽, n:키(numbers.json), 종목 폴더 안 파일 이름 중 하나 이상을 쉼표로. 셈이나 나란히 놓은 값은 ' / 셈:' 뒤에
검수 파일 claims_check_a.md·claims_check_b.md 한 줄: '- C01: 맞음 — 확인한 것' 또는 '- C01: 고침 — 무엇이 틀렸나와 맞는 값'
  추정 검수(주장표보다 먼저)가 찾은 오류는 '- E01: 고침 — …'. 번호를 'C01·C02'로 묶거나 '고침(경미)'로 써도 된다.
  E 줄이 주장을 가리키면('- E12: 고침 — C18의 원인이 …') 그 주장의 판정도 '고침'이고, 가리킨 E를 모두 처리하면 그 주장도 처리된 것이다
실행 A의 처리: 같은 번호 자리에서 주장을 바로잡고(대신할 주장도 같은 번호로), 버린 주장은 줄을 지운다. claims.md 끝 '## 처리'에
  '- C01: 바로잡음 — 무엇을' 또는 '- C01: 버림 — 이유'. 추정이 바뀌어 뜻이나 숫자가 달라진 '맞음' 주장도 '바로잡음'으로 적는다
"""
import argparse
import json
import re
import sys
from pathlib import Path

from citations import CITE, bad_cite, source_ids

DATA = Path(__file__).parent / "data"
KINDS = {"원인", "비교", "기준선", "구조", "확정도"}
NEED = {"02": "기업개요", "03": "산업현황", "04": "투자포인트", "05": "실적", "07": "Valuation"}   # 심각 지적이 나온 절
LINE = r"^- *\**([CE]\d+(?:[·, ]+[CE]\d+)*)\**:\** *\**(%s)\** *(?:\([^)\n]*\))?\** *[—–-]+ *(\S.*)"
VERDICT = re.compile(LINE % "맞음|고침", re.M)
DONE = re.compile(LINE % "바로잡음|버림", re.M)


def marks(pat, text):
    """판정·처리 줄 → [(번호, 판정, 이유)] — 'C01·C02: …'처럼 묶은 줄은 번호마다 하나."""
    return [(i, v, why) for g, v, why in pat.findall(text) for i in re.findall(r"[CE]\d+", g)]


def parse(text):
    """주장 줄 → [{id, kind, sec, text, basis}]. 칸 수가 틀린 줄은 bad로 돌려준다."""
    rows, bad = [], []
    for line in text.splitlines():
        m = re.match(r"^-\s*\**([CB]\d+)\**\s*\|(.*)$", line)
        if not m:
            continue
        cells = [c.strip() for c in m[2].split(" | ")]
        if len(cells) != 4 or not all(cells):
            bad.append(m[1])
            continue
        rows.append(dict(zip(("id", "kind", "sec", "text", "basis"), [m[1], *cells])))
    return rows, bad


def check(code, ready=False):
    """문제 목록(비면 통과)."""
    base = DATA / code
    f = base / "claims.md"
    if not f.exists():
        return [f"claims.md 없음 — 실행 A가 outline.md 뒤에 쓴다(형식: claims.py 머리)"]
    text = f.read_text(encoding="utf-8-sig")
    rows, bad = parse(text)
    out = [f"{i}: 칸이 5개가 아니다(번호 | 종류 | 절 | 주장 | 근거 — 주장이나 셈 안에는 ' | '를 쓰지 않는다)" for i in bad]
    ids = [r["id"] for r in rows]
    out += [f"{i}: 번호가 두 번 나온다" for i in sorted({i for i in ids if ids.count(i) > 1})]
    nf = base / "numbers.json"
    keys = json.loads(nf.read_text(encoding="utf-8-sig")) if nf.exists() else {}
    src = source_ids(code) if (base / "source_ids.json").exists() else {}
    for r in rows:
        if r["kind"] not in KINDS:
            out.append(f"{r['id']}: 종류 '{r['kind']}' — {'·'.join(sorted(KINDS))} 중 하나")
        if not re.fullmatch(r"\d\d", r["sec"]):
            out.append(f"{r['id']}: 절 '{r['sec']}' — 두 자리 절 번호")
        basis = re.sub(r"^근거:|[`(){}]", " ", r["basis"].split("셈:")[0])
        nkeys = [k.rstrip(".;") for k in re.findall(r"n:([^\s,/|]+)", basis)]
        files = [p.strip(" /") for p in re.split(r"[,;]", basis) if re.search(r"\.(?:md|json|csv|png)[ /]*$", p)]   # 이름에 공백이 있다
        cites = list(CITE.finditer(basis))
        out += [f"{r['id']}: {why}" for m in cites if (why := bad_cite(m, src, code))]
        out += [f"{r['id']}: numbers.json에 '{k}' 키가 없다" for k in nkeys if k not in keys]
        out += [f"{r['id']}: 근거 파일 {p}이 종목 폴더에 없다" for p in files if not ((base / p).exists() or list(base.rglob(Path(p).name)))]
        if not (nkeys or files or cites):
            out.append(f"{r['id']}: 근거에 원문 쪽·숫자 키·파일이 없다(예: [R03-p12], [R05-p3], n:op.2027F, tables/판관비.csv)")
    have = {r["sec"] for r in rows}
    out += [f"{s} {n} 절의 주장이 하나도 없다" for s, n in NEED.items() if s not in have]
    if ready:
        files = sorted(base.glob("claims_check_*.md"))
        if not files:
            out.append("주장표 검수 없음 — claims_check_a.md·claims_check_b.md")
        verdict, link = {}, {}   # link: 주장 C → 그 주장을 고치라고 한 E 번호들
        found = [m for c in files for m in marks(VERDICT, c.read_text(encoding="utf-8-sig"))]
        for i, v, why in found:
            verdict[i] = "고침" if "고침" in (v, verdict.get(i)) else v
            if i[0] == "C" and v == "고침" and (m := re.match(r"(E\d+)(?:[·, ]+E\d+)* *(?:참조|참고|와 같음)", why)):
                link.setdefault(i, set()).update(re.findall(r"E\d+", m[0]))
        own = set(verdict)
        for i, v, why in found:
            for c in re.findall(r"C\d+", why) if i[0] == "E" and v == "고침" else ():
                if c in ids and c not in own:   # 본인 판정이 있는 주장은 그 판정을 따른다
                    verdict[c] = "고침"
                    link.setdefault(c, set()).add(i)
        done = {i: v for i, v, _ in marks(DONE, text)}
        done.update({c: "바로잡음" for c, es in link.items() if c not in done and all(e in done for e in es)})
        out += [f"{i}: 버린 주장이 표에 남아 있다 — 줄을 지운다" for i in ids if done.get(i) == "버림"]
        out += [f"{i}: 검수 판정이 없다" for i in ids if i.startswith("C") and i not in verdict]
        out += [f"{i}: 검수가 '고침'이라 했는데 '## 처리' 줄이 없다" for i, v in sorted(verdict.items()) if v == "고침" and i not in done]
    return out


def main():
    ap = argparse.ArgumentParser(description="핵심 주장표 검사")
    ap.add_argument("code")
    ap.add_argument("--ready", action="store_true", help="검수 판정과 처리까지 확인(실행 B 전 관문)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    out = check(a.code, a.ready)
    print("\n".join(f"[실패] {x}" for x in out) or f"주장표 통과{' — 본문을 써도 된다' if a.ready else ' — 검수로 넘긴다'}")
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main())

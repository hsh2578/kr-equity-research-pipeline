"""종목 리서치 한 번에 돌리기. 사람(Claude)이 해야 하는 단계(레시피 작성·정독·본문 작성)에서 멈추고 할 일을 알려 준다.

    python research.py 437730 2026-12-01 [--since 2025-06-01]   1단계: 수집·정리·도표 → 정독 목록(reading_tasks.md)
    python research.py 437730 2026-12-01 --finish               2단계: 본문(report.md) 검증 → Word
    python research.py 437730 2026-12-01 --archive-run          재실행 전: 이전 실행 산출물을 data/_이전/{코드}_{시각}/으로

규칙 문서: reading_rules.md(정독), writing_rules.md(작성). 기준일 이후 자료는 쓰지 않는다.
"""
import argparse
import json
from collections import Counter
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

H = Path(__file__).resolve().parent
from sources import REPORT_NOISE as NOISE
DATA = H / "data"


SECRET = re.compile(r"(crtfc_key|serviceKey|api_key|apikey)=[^&\s]+", re.I)


def mask(text):
    """출력에 찍히는 API 키 값을 가린다."""
    return SECRET.sub(r"\1=***", text)


import threading
import time

_PRINT = threading.Lock()


def run(step, *args, full=False, warns=None):
    """한 단계를 돌리고, 출력은 끝난 뒤 한 덩어리로(수집 단계가 동시에 돌아도 섞이지 않게) 걸린 시간과 함께 찍는다.
    full: True면 전부, False면 '[경고]' 줄과 마지막 4줄, 함수면 그 함수가 고른 줄. warns(목록)를 주면 '[경고]' 줄을 단계 이름과 함께 모은다."""
    t0 = time.time()
    r = subprocess.run([sys.executable, *args], cwd=H, capture_output=True, text=True, encoding="utf-8",
                       env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    lines = (r.stdout or "").strip().splitlines()
    tail = full(lines) if callable(full) else lines[0 if full else -4:]
    if not full:  # 마지막 4줄에 안 든 경고도 보인다(비지배지분·CAPEX 경고가 --numbers 화면에서 사라졌다)
        tail = [ln for ln in lines[:-4] if ln.lstrip().startswith("[경고]")] + tail
    if warns is not None:
        warns += [f"{step}: {ln.strip()}" for ln in lines if ln.lstrip().startswith("[경고]")]
    out = [f"\n=== {step}: {' '.join(args)} ({time.time() - t0:.0f}초)", mask("\n".join(tail))]
    if r.returncode:
        out.append(mask(f"[실패] {step}\n{(r.stderr or '')[-800:]}"))
    with _PRINT:
        print("\n".join(out), flush=True)
    return r.returncode == 0


def verify_summary(lines):
    """verify_numbers 출력 요약: 첫 줄(판정별 개수) + 막는 판정 '출처없음' 줄 전부. 나머지 판정(우리 계산·확인 필요 …)은 개수만 —
    마지막 4줄만 보이던 것은 판정과 상관없는 임의의 행이었다(코드 지도 H6)."""
    return lines[:1] + [ln for ln in lines[1:] if ln.startswith("[출처없음]")]


# 단계 → 산출물(data/{코드}/ 기준). 실패 기록 뒤에 산출물이 새로 생겼으면 고쳐진 것으로 본다(still_failed)
OUTPUTS = {"재무 패널": "quarterly.csv", "재무 교차검증": "crosscheck.json", "FnGuide 재무(1차 출처)": "fnguide.json", "사업의 내용 표": "biz/index.csv", "최대주주·주요 공시": "facts.json",
           "증권신고서": "sec/index.json", "공시 본문(시설투자·공급계약·CB)": "filings_detail.json",
           "종속법인·유형자산 주석": "ppe_quarterly.csv", "주석 핵심 표(판관비·재고 등)": "tables/changes.md",
           "로고": "logo.png", "수급": "flow.json", "컨센서스": "consensus.json", "회사 IR 자료": "ir_index.json",
           "뉴스 수집": "news/clusters.json", "뉴스 선별": "news/triage.json", "리포트 누락 점검(IRGO)": "report_checklist.json"}


def still_failed(base, failed, since):
    """실패한 단계 중 아직 고쳐지지 않은 것. since = 실패를 기록한 수집의 시작 시각(failed_since) — 그 뒤에 산출물이 새로 생긴 단계는 뺀다
    (피엠티: 다시 돌려 고친 단계가 '## 실패한 단계'에 남아 --finish가 매번 막혔다). 산출물을 모르는 단계는 그대로 둔다."""
    def fixed(f):
        p = base / OUTPUTS[f] if f in OUTPUTS else None
        return p is not None and p.exists() and p.stat().st_mtime > since
    return [f for f in failed if not fixed(f)]


def retriage(code, asof):
    run("뉴스 선별(제외 반영)", "news_triage.py", code, asof)


def exclude(code, name, pubs, asof):
    """블라인드 시험(--exclude): 발행처 pubs의 리포트를 목록(index.json)·source_ids에서 빼고 파일은 data/reports/_blind_{코드}/로 옮긴다.
    그 발행처를 인용한 뉴스도 clusters.json에서 빼(_blind에 보관) 뉴스 선별을 다시 돌린다. 기록은 data/{코드}/blind_exclude.json."""
    hit = lambda s: any(p in (s or "") for p in pubs)
    rep, base, blind = DATA / "reports" / name, DATA / code, DATA / "reports" / f"_blind_{code}"
    blind.mkdir(parents=True, exist_ok=True)
    rec_f = base / "blind_exclude.json"
    rec = json.loads(rec_f.read_text(encoding="utf-8")) if rec_f.exists() else {"pubs": [], "reports": [], "news": []}
    idx = rep / "index.json"
    rows = json.loads(idx.read_text(encoding="utf-8")) if idx.exists() else []
    gone = [r for r in rows if hit(r.get("broker"))]
    if gone:
        for r in gone:
            for g in (Path(r["file"]), Path(r["file"]).with_suffix(".txt")):
                if g.exists():
                    g.replace(blind / g.name)
        idx.write_text(json.dumps([r for r in rows if r not in gone], ensure_ascii=False, indent=1), encoding="utf-8")
    sid = base / "source_ids.json"
    if sid.exists():
        moved = {r["file"] for r in gone}
        ids = json.loads(sid.read_text(encoding="utf-8"))
        sid.write_text(json.dumps({k: v for k, v in ids.items() if v["file"] not in moved and not hit(v.get("label"))},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
    cl = base / "news" / "clusters.json"
    news = json.loads(cl.read_text(encoding="utf-8")) if cl.exists() else []
    cited = [n for n in news if hit(n.get("title")) or hit(n.get("body"))]
    if cited:
        nb = blind / "news_excluded.json"
        nb.write_text(json.dumps((json.loads(nb.read_text(encoding="utf-8")) if nb.exists() else []) + cited,
                                 ensure_ascii=False, indent=1), encoding="utf-8")
        cl.write_text(json.dumps([n for n in news if n not in cited], ensure_ascii=False, indent=1), encoding="utf-8")
        retriage(code, asof)
    rec = {"pubs": sorted(set(rec["pubs"]) | set(pubs)),
           "reports": rec["reports"] + [f"{r.get('date', '')} {r.get('broker', '')} {r.get('title', '')}" for r in gone],
           "news": rec["news"] + [f"{n.get('date', '')[:10]} [뉴스] {n.get('title', '')}" for n in cited]}
    rec_f.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[블라인드 제외] {', '.join(pubs)}: 리포트 {len(gone)}건·뉴스 {len(cited)}건 → {blind}", flush=True)
    return {"reports": len(gone), "news": len(cited)}


def blind_lines(code):
    """reading_tasks.md 맨 위 블라인드 제외 목록(exclude가 남긴 기록)."""
    f = DATA / code / "blind_exclude.json"
    if not f.exists():
        return []
    b = json.loads(f.read_text(encoding="utf-8"))
    return ["## 블라인드 제외 (--exclude)",
            f"- 발행처 {', '.join(b['pubs'])}: 리포트 {len(b['reports'])}건·뉴스 {len(b['news'])}건 → data/reports/_blind_{code}/ "
            "— 정독·인용하지 않는다. 컨센서스에 그 추정이 섞였을 수 있어 컨센서스는 비교용으로만",
            *[f"  - {t}" for t in b["reports"] + b["news"]], ""]


# 회사 IR 대용 기사: 대표 인터뷰·회사 전략(피엠티: IR협의회에만 있던 사실 7개가 회사 탐방·대표 인터뷰발 — 2027 물량·신공장 일정)
INTERVIEW = re.compile(r"인터뷰|대표|CEO|전략|공략|비전|청사진|로드맵|성장 ?기반|탐방|간담회")   # '사장'은 '검사장치'에 걸린다


def ir_substitute(base, ir, asof, empty_sec, n_news=5):
    """최근 13개월 회사 IR이 0건이면 증권신고서·투자설명서(사업의 내용·투자위험)를 ② 자리로 올리고 대표 인터뷰·회사 전략 기사(news/triage.json)를 함께."""
    if any(x["date"] >= str(date.fromisoformat(asof) - timedelta(days=395)) for x in ir):
        return []
    secs = sorted((base / "sec").glob("*.md"), key=lambda q: (q.name in empty_sec, q.name))
    tj = base / "news" / "triage.json"
    items = json.loads(tj.read_text(encoding="utf-8")).get("items", []) if tj.exists() else []
    news = sorted((n for n in items if INTERVIEW.search(n.get("title", ""))), key=lambda n: n["date"], reverse=True)[:n_news]
    out = ["- [IR 대용] 회사 IR 0건 — 아래 증권신고서·투자설명서의 '사업의 내용·투자위험'과 대표 인터뷰·회사 전략 기사를 IR 대신 카드 정독(회사 주장으로 표시)"]
    out += [f"- [IR 대용] {q}" + (" (빈 구간 — 본문 없음, 목록만)" if q.name in empty_sec else "") for q in secs]
    # 정독 RA는 웹을 못 연다 — 본문(clusters.json, news_collect가 받아 둔 것)을 파일로 떨궈 경로를 준다(2026-12-07 피엠티: 리드만 있었다)
    cj = base / "news" / "clusters.json"
    bodies = {c.get("url"): c.get("body", "") for c in json.loads(cj.read_text(encoding="utf-8"))} if cj.exists() else {}
    for i, n in enumerate(news):
        if len(bodies.get(n.get("url")) or "") >= 1800 and n.get("url", "").startswith("http"):   # clusters.json은 1,800자에서 자른다 — 정독용은 전문
            try:
                from news_collect import body as fetch_body
                full, _ = fetch_body({"link": n["url"], "originallink": n["url"]})
                if len(full) > len(bodies[n["url"]]):
                    bodies[n["url"]] = full
            except Exception as e:  # noqa: BLE001 — 못 받으면 잘린 본문이라도 준다
                print(f"[경고] 기사 전문 못 받음 {n['url']}: {e}")
        if bodies.get(n.get("url")):
            p = base / "news" / "articles" / f"{n['date'][:10]}_{i + 1}.md"
            p.parent.mkdir(exist_ok=True)
            p.write_text(f"# {n['title']}\n\n{n['date']} · {n.get('url', '')}\n\n{bodies[n['url']]}\n", encoding="utf-8")
            n["file"] = str(p)
    out += [f"- [IR 대용·기사] {n['date']} {n['title']} — {n.get('file') or n.get('url', '') + ' (본문 없음 — 원문 확인 필요)'}" for n in news]
    return out if secs or news else out + ["- [IR 대용] 증권신고서·인터뷰 기사도 없음 — IR 찾기 순서대로 더 찾는다"]


KW_STOP = set("당사 회사 사업 제품 개발 공급 상용화 기반 장치 사용 기술 고객사 최근 매출 부문 주요 경우 사업부문 연결 종속회사 "
              "보고서 기준 현재 이후 관련 통해 위해 대한 등의 있으며 영위 영위하고 구분 단위 백만원 기타 합계 내용 매출액 증감 전년 "
              "억원 조원 증가 증가한 감소 감소한 대비 전년동기대비 전년대비 분기 비율 개요 확대 축소".split())
JOSA = re.compile(r"(으로|에서|이며|이란|하여|하였으며|하고|합니다|입니다|있습니다|란|은|는|을|를|의|에|와|과)$")


def kw_hint(text, n=8):
    """사업의 개요 문단 → 업종 키워드 후보(2번 이상 나온 낱말, 조사·일반어 제외, 많이 나온 순). 정하지 않고 보이기만 한다."""
    toks = [JOSA.sub("", w) for w in re.findall(r"\d차[가-힣]+|[A-Za-z][A-Za-z\-]+|[가-힣]{2,}", text)]
    words = Counter(w for w in toks if len(w) >= 2 and w not in KW_STOP)
    # 띄어 쓴 업종 이름('프로브 카드', 'Probe Card')은 붙여서 하나로 — 같은 글자끼리 이어진 두 낱말이 2번 이상
    pairs = Counter((a, b) for a, b in zip(toks, toks[1:]) if words[a] and words[b] and a[0].isascii() == b[0].isascii())
    for (a, b), c in pairs.items():
        if c >= 2:
            words[f"{a} {b}" if a[0].isascii() else a + b] = c
            words[a] -= c
            words[b] -= c
    return [w for w, c in words.most_common() if c >= 2][:n]


def kw_candidates(code, asof):
    """--kw 없이 수집할 때: DART 개황(업종 코드)과 최신 정기보고서 '사업의 개요' 첫 문단, 거기서 뽑은 키워드 후보를 보인다
    (자동 추출은 '수주'·'호전' 같은 제목 일반어를 잡는다). 원문은 doc_cache에 받아 두어 dart_doc이 다시 받지 않는다."""
    import os
    import requests
    from dart_doc import business_section, document_html, periodic_reports
    base = DATA / code
    corp = json.loads((base / "meta.json").read_text(encoding="utf-8"))["corp_code"]
    co = requests.get("https://opendart.fss.or.kr/api/company.json", timeout=30,
                      params={"crtfc_key": os.environ["DART_API_KEY"], "corp_code": corp}).json()
    reps = [v for v in periodic_reports(corp, int(asof[:4]) - 1).values() if v[:8] <= asof.replace("-", "")]
    (base / "doc_cache").mkdir(exist_ok=True)
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", business_section(document_html(max(reps), base / "doc_cache")))) if reps else ""
    i = txt.find("사업의 개요")
    intro = txt[i:i + 1500] if i >= 0 else txt[:1500]
    print(f"\n[업종 키워드 후보] --kw 없음 — DART 업종코드 {co.get('induty_code', '?')} · 사업의 개요: {intro[:300]} …\n"
          f"  후보: {', '.join(kw_hint(intro)) or '(못 뽑음)'} — 키워드는 주 애널리스트 ①의 analyst_primary.md 사업 구성(매출 20% 넘는 부문마다 1개 이상)을 보고 "
          f"증권사가 쓰는 업종 이름으로 정한다. 이 수집이 끝난 뒤 find_reports.py --kw로 산업 리포트만 다시 받고 --tasks(스킬 collect.md 1절)", flush=True)


def failed_since(base):
    """실패를 기록한 수집의 시작 시각(failed_steps.json). 기록이 없는 옛 수집은 0 — 산출물이 있으면 고친 것으로 본다.
    reading_tasks.md 수정 시각은 쓰지 않는다: --tasks가 옛 실패 목록을 옮겨 쓰며 시각을 새로 찍는다(피엠티)."""
    f = base / "failed_steps.json"
    return json.loads(f.read_text(encoding="utf-8"))["since"] if f.exists() else 0


def collect(code, asof, since, kw=None, excl=None):
    t_start = time.time()
    start = int(asof[:4]) - 6
    fin = [("재무 패널", "dart_q.py", code, str(start)), ("재무 교차검증", "crosscheck.py", code),
           ("FnGuide 재무(1차 출처)", "fnguide_first.py", code),   # 교차검증 뒤 — 검증은 DART 패널을 본다
           ("재무 보충(FnGuide)·주가", "market_data.py", code, asof)]
    fin_failed = [s[0] for s in fin if not run(*s)]  # and로 잇지 않는다 — 다트랩이 끊겨도 주가·tech.json은 받는다
    if not (DATA / code / "meta.json").exists():
        print("[중단] 재무 패널이 meta.json을 못 만들었다 — DART 점검·키 확인 뒤 다시 돌린다", flush=True)
        return
    name = json.loads((DATA / code / "meta.json").read_text(encoding="utf-8"))["name"]
    if kw is None:
        try:
            kw_candidates(code, asof)
        except Exception as e:  # 후보 제시는 보조 — 실패해도 수집은 계속
            print(mask(f"[경고] 업종 키워드 후보 못 만듦: {e}"), flush=True)
    # DART를 쓰는 단계는 한 줄로(동시 접속 제한), DART와 무관한 단계는 그와 동시에 돈다(두산테스나 실측 수집 13.8분)
    dart_steps = [
        ("사업의 내용 표", "dart_doc.py", code, str(int(asof[:4]) - 4)),
        ("최대주주·주요 공시", "dart_facts.py", code, str(int(asof[:4]) - 2)),
        ("증권신고서", "sec_filings.py", code, asof),
        ("공시 본문(시설투자·공급계약·CB)", "filings_detail.py", code, str(int(asof[:4]) - 7)),
        ("종속법인·유형자산 주석", "notes_extract.py", code),
        ("주석 핵심 표(판관비·재고 등)", "note_tables.py", code),
    ]
    # DART 밖 단계는 다시 세 줄로 나눠 동시에(삼성SDI 실측: 리포트 751초 + 뉴스 638초가 한 줄에서 순서대로 돌아 수집 24분)
    other_chains = [
        [("수급", "flow.py", code, asof, str(date.fromisoformat(asof) - timedelta(days=180))),
         ("컨센서스", "consensus.py", code, asof)],
        [("증권사 리포트(종목+산업)", "find_reports.py", name, since, "--code", code, "--asof", asof, *(["--kw", *kw] if kw else [])),
         ("리포트 누락 점검(IRGO)", "report_checklist.py", code, name, since, asof),
         ("리포트 누락 대조(네이버 종목코드 목록)", "check_reports.py", code, since)],   # 빠진 게 있으면 실패한 단계로 남는다
        [("회사 IR 자료", "ir_collect.py", code, name, str(int(asof[:4]) - 3) + "-01-01"),
         ("뉴스 수집", "news_collect.py", name, code, str(date.fromisoformat(asof) - timedelta(days=120)), asof),
         ("뉴스 선별", "news_triage.py", code, asof)],
    ]

    def dart_chain():
        bad = []
        for i, s in enumerate(dart_steps):
            good = run(*s, full=s[1] == "sec_filings.py")
            if not good:
                bad.append(s[0])
            if i == 0 and good:  # 사업의 내용이 나오면 바로 주석 발췌 → 주 애널리스트가 수집과 동시에 1차 자료를 읽기 시작할 수 있다
                from notes_digest import digest
                try:
                    made = digest(code)
                except Exception as e:  # 발췌가 실패해도 수집은 계속(정독 목록 단계에서 다시 만든다)
                    made = None
                    with _PRINT:
                        print(f"[경고] 주석 발췌 실패: {e}", flush=True)
                if made:
                    with _PRINT:
                        print(f"\n[준비] 1차 자료 준비됨 — data/{code}/biz/ 최신 분기 · notes_digest.md (체크리스트 1단계 — 주 애널리스트 ①-a를 지금 시작)", flush=True)
        return bad

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(1 + len(other_chains)) as ex:
        fa = ex.submit(dart_chain)
        fbs = [ex.submit(lambda ch=ch: [s[0] for s in ch if not run(*s)]) for ch in other_chains]
        failed = fin_failed + fa.result() + [f for fb in fbs for f in fb.result()]
    if not run("로고", "logo.py", code):  # DART 뒤: 최대주주(facts.json)와 같은 로고인지 본다
        failed.append("로고")
    if excl:
        exclude(code, name, excl, asof)
    (DATA / code / "failed_steps.json").write_text(json.dumps({"since": t_start, "steps": failed}, ensure_ascii=False), encoding="utf-8")
    recipe = DATA / code / "recipe.json"
    if recipe.exists():
        run("사업 시계열", "biz_series.py", code)
    run("도표", "charts.py", code)
    from sources import source_ids
    print(f"\n출처 ID {len(source_ids(code))}개 → data/{code}/source_ids.json (노트·본문 인용 [R03-p12]에 쓴다)")
    tasks(code, name, asof, recipe.exists(), failed)


def ir_gap(ir, asof):
    """최근 13개월 회사 IR 자료가 4건(4개 분기 실적 발표) 미만이면 경고 한 줄(대형사는 자기 홈페이지에만 올린다)."""
    since = str(date.fromisoformat(asof) - timedelta(days=395))
    n = sum(x["date"] >= since for x in ir)
    import fitz
    pages = {}  # IRGO가 1쪽 요약본만 줄 때가 있다(삼성SDI 3분기: IRGO 1쪽 vs 회사 홈페이지 8쪽)
    for x in ir:
        if x["date"] >= since and Path(x.get("file", "")).is_file():
            try:
                with fitz.open(x["file"]) as d:
                    pages.setdefault(x["date"], []).append((len(d), x["title"]))
            except Exception:  # 받다 만 PDF·오류 페이지가 할 일 목록 만들기를 멈추지 않게
                pages.setdefault(x["date"], []).append((0, x["title"] + " (열리지 않음)"))
    out = [f"- [경고] {dt} {t} {n}쪽 — 요약본 의심, 회사 홈페이지의 전체 판을 찾는다"
           for dt, xs in sorted(pages.items()) if max(n for n, _ in xs) <= 2 for n, t in xs]  # 같은 날 전체 판이 있으면 조용히
    if n >= 4:
        return out
    return out + [f"- [경고] 최근 13개월 회사 IR 자료 {n}건(목표 4개 분기 + IR북) — 스킬 3절 'IR 자료는 반드시 찾는다' 순서(홈페이지 → 모회사 → KIND → DART)로 끝까지 찾는다. 찾은 PDF는 ir_found.json에 적고 --tasks를 다시 돌리면 IR/·ir_index.json에 합치고 쪽 이미지까지 만든다"]


def spans(ps):
    """[1,2,3,7,9,10] → '1-3,7,9-10' (page_images.py 'R257:1-76,81-84' 꼴)"""
    out = []
    for p in ps:
        if out and p == out[-1][1] + 1:
            out[-1][1] = p
        else:
            out.append([p, p])
    return ",".join(f"{a}-{b}" if a != b else str(a) for a, b in out)


def merge_ir_found(code, name):
    """IR 찾기 에이전트 결과 data/{코드}/ir_found.json([{date,title,file(H 기준 상대),src}], PDF는 data/reports/{회사}/IR_found/)를
    IR/ 로 복사하고 ir_index.json에 md5로 중복을 빼고 합친다(최신순). 덕산네오룩스: 메인이 임시 스크립트로 손으로 했다. 반환: 더한 건수."""
    import hashlib
    import shutil
    base = DATA / code
    found_f, idx_f = base / "ir_found.json", base / "ir_index.json"
    if not found_f.exists():
        return 0
    idx = json.loads(idx_f.read_text(encoding="utf-8")) if idx_f.exists() else []
    md5 = lambda p: hashlib.md5(Path(p).read_bytes()).hexdigest()
    seen = {x.get("md5") or (md5(x["file"]) if Path(x["file"]).is_file() else None) for x in idx}
    ir_dir = DATA / "reports" / name / "IR"
    ir_dir.mkdir(parents=True, exist_ok=True)
    added = 0
    for x in json.loads(found_f.read_text(encoding="utf-8")):
        src = H / x["file"]
        if not src.is_file() or (h := md5(src)) in seen:
            continue
        dst = ir_dir / src.name
        shutil.copy2(src, dst)
        idx.append({"date": x["date"], "title": x["title"], "file": str(dst), "src": x.get("src", ""), "md5": h})
        seen.add(h)
        added += 1
        print(f"[IR 합침] {x['date']} {x['title']} → {dst}")
    if added:
        idx.sort(key=lambda r: r["date"], reverse=True)
        idx_f.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
    return added


def ir_quarter(title):
    """IR 제목의 분기: '2026년 3분기'·'23년 3분기'·'2023년 4Q'·'3Q26' → '2026Q3', 못 읽으면 None."""
    m = re.search(r"([1-4])Q\s*'?(\d{2})\b", title)
    if m:
        return f"20{m.group(2)}Q{m.group(1)}"
    y, q = re.search(r"(?:20)?(\d{2})\s*년", title), re.search(r"([1-4])\s*(?:분기|Q)", title)
    return f"20{y.group(1)}Q{q.group(1)}" if y and q else None


def irgo_superseded(ir):
    """같은 분기 회사 홈페이지판(src가 IRGO가 아님)이 있는 IRGO판 → {IRGO 파일: 홈페이지판 파일}.
    덕산네오룩스: IRGO '3분기 경영실적'은 표지만 새 분기이고 본문 일부가 직전 분기 숫자였다(2건 연속)."""
    irgo = lambda x: "irgo" in x.get("src", "").lower()
    home = {q: x["file"] for x in ir if not irgo(x) and "자회사" not in x["title"] and (q := ir_quarter(x["title"]))}
    return {x["file"]: home[q] for x in ir if irgo(x) and (q := ir_quarter(x["title"])) in home}


def ir_line(x, ids, mark=""):
    """회사 IR 줄에 출처 ID([I07])를 붙인다 — 없으면 image_specs가 못 잡아 IR 쪽 이미지가 안 만들어진다(덕산네오룩스).
    mark: 최신 1건은 MARK_AN(애널리스트 ①-b 직접 정독 — RA 묶음·빠진 쪽 검사에서 빠진다)."""
    norm = lambda p: str(p).replace("\\", "/").lower()
    i = next((k for k, v in ids.items() if k.startswith("I") and norm(v.get("file", "")) == norm(x["file"])), None)
    return f"- {f'[{i}] ' if i else ''}{x['date']} {x['title']} — {x['file']}" + (f"{direct_tail(x['file'])} · {mark}" if mark else "")


def latest_ir(ir, sup):
    """정독할 최신 회사 IR 1건의 파일(같은 분기 홈페이지판이 있는 IRGO판은 목록만이라 건너뛴다), 없으면 None."""
    return max((x for x in ir if x["file"] not in sup), key=lambda x: x["date"], default={}).get("file")


def irc_note(r, asof):
    """1년 넘은 IR협의회 편 표시 — 구조·사업 설명은 쓰되 숫자는 쓰지 않는다."""
    if r["date"] >= str(date.fromisoformat(asof) - timedelta(days=365)):
        return ""
    return f" · [오래된 편 {r['date']} — 사업 구조·제품·시장 설명용, 최신 숫자·전망의 근거로 쓰지 않는다]"


def reading_section(code, asof, base, ir, empty_sec, missing=()):
    """할 일 목록의 정독 절: 주 애널리스트·산업 자료 담당·정독 RA(카드 몫과 훑기 몫) 몫을 나눠 적는다(스킬 3절)."""
    from sources import EARN_MAX, EVENT_BROKERS, INDUSTRY_FULL_MAX, LATEST_MAX, THEME_MAX, reading_split
    from style_lint import release_date
    docs = sorted(q.stem[:8] for q in (base / "doc_cache").glob("*.html"))
    rel, found = release_date(base, docs[-1]) if docs else (asof.replace("-", ""), False)
    rel = f"{rel[:4]}-{rel[4:6]}-{rel[6:]}"
    s = reading_split(code, asof, rel, LATEST_MAX)
    sid = base / "source_ids.json"
    ids = json.loads(sid.read_text(encoding="utf-8")) if sid.exists() else {}
    from notes_digest import digest
    digest(code)
    from sources import DEEP_PAGES, SEG_MIN, industry_pages, recent_titles, segments
    seg_words = [w for _, share, ws in segments(code) if share >= SEG_MIN for w in ws]
    name = json.loads((base / "meta.json").read_text(encoding="utf-8")).get("name", "")
    titles = "\n".join(f"- {x}" for x in recent_titles(code, asof))
    (base / "recent_titles.md").write_text("# 최근 3개월 리포트·뉴스 제목\n\n" + titles, encoding="utf-8")

    def line(r):
        return f"- [{r['id']}] {r['date']} {r['broker']} {r['title'][:40]} ({r['n_pages']}쪽) — {r['file']}"

    def stale(r):  # 못 구한 목록에 같은 증권사의 더 늦은 종목 리포트가 있으면 이 편의 목표가는 옛 값이다(와이지엔터 IBK 3월 편)
        n = max((m for m in missing if m["broker"] == r["broker"] and m["date"] > r["date"]), key=lambda m: m["date"], default=None)
        return f" · [낡음 — 같은 증권사의 {n['date']} 리포트를 못 구했다. 의견·목표가·추정은 발간일을 적고 최신 값으로 쓰지 않는다]" if n else ""

    from find_reports import mention_counter
    pat = mention_counter(name)  # '삼현'이 '삼현철강'에 걸리지 않게(네트워크가 안 되면 이름 그대로)

    def pages_of(r, label, cap=25):  # 산업 리포트 3번째·훑기: 고른 쪽, 못 고르면 경고
        if not r["id"]:
            return f" · [{label} 못 정함 — 출처 ID 없음, source_ids를 다시 만든다]"
        try:
            ps = industry_pages(r["file"], name, code, cap=cap, pat=pat,
                                words=seg_words if (r["n_pages"] or 0) > INDUSTRY_FULL_MAX and label == "읽을 쪽" else ())
        except Exception:
            return f" · [{label} 못 정함 — PDF가 열리지 않음]"
        return f" · {label} {r['id']}:{spans(ps)}" if ps else f" · [{label} 못 정함 — 이 종목 언급 쪽 없음]"

    m3 = str(date.fromisoformat(asof) - timedelta(days=92))  # 산업 전망 숫자가 낡는 기준
    ind_lines = [line(r) + (f" · [부문 '{r['segment']}' 산업 — 매출 20% 넘는 부문의 최신 산업 리포트, 이 종목 언급과 상관없이 산업 장 정독]" if r.get("segment") else "")
                 + (f" · [이 종목 장 {r['chapter']}쪽이 따로 있는 편]" if r.get("chapter") else "")
                 + (full_read(r, name, code, pat) + f" · {MARK_IND}" if (k < 2 or r.get("segment") or r.get("chapter")) and (r["n_pages"] or 0) <= INDUSTRY_FULL_MAX
                    else pages_of(r, "읽을 쪽"))
                 + (" · [3개월 넘음 — 구조·논리 근거로, 전망 숫자는 더 최근 자료로 확인한 것만]" if r["date"] < m3 else "")
                 for k, r in enumerate(s["industry"])]

    sup = irgo_superseded(ir)
    top_ir = latest_ir(ir, sup)
    out = ["## 1. 정독 — 자료별로 나눠 읽고 쟁점 카드로 넘긴다 (card_format.md·reading_rules.md, 출처 ID는 source_ids.json: 사실·숫자 줄 끝에 [R03-p12])",
           f"최근 실적 발표일 {rel}" + ("" if found else "(공정공시를 못 찾아 정기보고서 제출 14일 전으로 추정)"),
           *[f"[기간 넓힘] {n}" for n in s.get("notes", [])],
           f"### A. 핵심 자료 — 쓰는 사람이 직접 읽는다(스킬 3절). {MARK_AN} = 주 애널리스트가 전 쪽 직접 읽고 deep/cards_analyst.md에 카드(①은 cards_dart.md) — "
           "읽는 순서(hg-analyst 정의): ① 회사 뼈대(아래 ① 사업보고서 + ② 최신 회사 IR 1건) → ② 증권사 심층·주제·탐방(아래 ④ 전부 + ⑥의 탐방 표시 편, 가장 길게 — 성장 동력·산업 구조·핵심 숫자·원 출처·그림 쪽) → ③ IR협의회(아래 ③, 구조·논리 대조, 복사 금지) → ④ 조사 RA 결과(research/)로 확인(④가 2편 미만이면 ⑥에서 긴 편부터 합쳐 2편이 되게 코드가 [④ 보충]으로 표시). "
           f"{MARK_IND} = 산업 자료 담당(hg-industry — 편마다 한 실행, 병렬)이 직접 읽고 deep/cards_industry_{{ID}}.md에 카드. "
           f"직접 정독은 **글은 전 쪽, 이미지는 읽은 사람이 고른 쪽만**: {TXT_MARK} 줄은 그 txt(쪽은 \\f로 나뉨)를 전 쪽 읽고, 표·그림·차트가 핵심인 쪽만 "
           f"`python page_images.py {code} ID:쪽`으로 열어 본다. 읽은 쪽은 사실·숫자 줄 인용이 덮고, 쓸 게 없던 쪽만 카드 끝 '## 버린 쪽'에 '- 버린 쪽: ID-p시작-끝 — 이유 한 줄'(인용 쪽 + 버린 쪽이 전 쪽을 덮는지 코드가 경고로 본다). "
           "'… — 쪽 이미지 전 쪽]' 표시 편(txt 없음·스캔 PDF)은 쪽 이미지 전 쪽. 나머지(②의 회사 IR 분기 묶음·⑤의 셋째 편·⑥ 증권사 리포트)는 정독 RA가 쪽 이미지로 글자·그림을 함께 읽고 쟁점 카드(card_format.md)로 — 쟁점 K와 별도로 [산업](시장·고객 숫자 + 원 출처 이름·날짜)·[동력](꼽은 성장 동력 + 수요 단위 논리)·그림 쪽을 빠짐없이",
           f"① 사업보고서: data/{code}/biz/ 최신 분기(사업의 내용) · data/{code}/notes_digest.md(원문에서 부문·차입금·우발부채·특수관계자·종속기업 주석과 최대주주만 코드가 잘라 둔 것 — doc_cache/ 원문 전체는 뒤지지 않는다) · tables/changes.md · filings_detail.json",
           f"② 회사 IR(전 쪽, 이미지로 — 최근 13개월만 카드 정독, 그 이전은 목록만. 최신 1건은 {MARK_AN}, 나머지 분기 묶음은 정독 RA):",
           *[ir_line(x, ids, MARK_AN if x["file"] == top_ir else "") if x["file"] not in sup else  # 목록만 줄에는 파일 경로·[ID]를 적지 않는다(카드 대조·쪽 이미지 대상에서 빠지게)
             f"- (목록만 — 같은 분기 회사 홈페이지판 {Path(sup[x['file']]).name}을 정독. IRGO판은 표지만 새 분기이고 본문이 직전 분기 숫자인 적이 있다) {x['date']} {x['title']}"
             for x in ir if x["date"] >= str(date.fromisoformat(asof) - timedelta(days=395))],
           *([f"- (그 이전 {n}건은 목록만 — 분기 숫자는 quarterly.csv에 있다)"] if (n := sum(x["date"] < str(date.fromisoformat(asof) - timedelta(days=395)) for x in ir)) else []),
           *ir_gap(ir, asof),
           *ir_substitute(base, ir, asof, empty_sec),
           "③ IR협의회:", *([line(r) + irc_note(r, asof) + direct_tail(r["file"]) + f" · {MARK_AN}" for r in s["ircouncil"]] or ["- 없음"]),
           f"④ 심층·주제 리포트(20쪽 이상 심층 + 12개월 안 주제 리포트 최대 {THEME_MAX}편 — 증권사가 1차 자료를 분석해 찾은 성장 동력·산업 구조·핵심 숫자·원 출처를 가장 빨리 주는 핵심 재료; 애널리스트가 직접 정독(산업 장은 산업 자료 담당도), 낡은 추정 숫자는 최신 실적으로 확인):",
           *([line(r) + (" · [주제]" if r.get("theme") else "") + direct_tail(r["file"]) + f" · {MARK_AN}" for r in s["deep"]] or ["- 없음"]),
           "⑤ 산업 리포트(산업 자체를 분석하려고 읽는다 — 이 종목이 2쪽 이상 나오는 15쪽 이상 산업 리포트(정독은 20쪽 이상, 정기물·다른 회사 리포트 아님; 12개월 안 2편 미만이면 업종 키워드 리포트로 대체 — 목록 맨 위 [기간 넓힘]에 표시). 앞 2편은 이 종목 언급 쪽이 많은 순·증권사 분산(이 종목이 표 한 줄로만 나오는 리포트는 뒤로, 150쪽 넘으면 목차·언급 쪽만; 앞 2편은 산업 자료 담당이 직접 정독): 산업 분석 장 전부 + 이 종목 장 + 다른 회사 장은 이 종목 언급 쪽만"
           "(고객·경쟁사 비교를 놓치지 않게), 나머지 다른 회사 장은 카드의 '버린 쪽'에 쪽 번호만; 3번째는 이 종목을 가장 깊이 다룬 편의 종목 절 + 언급 쪽(앞 2편에 이 종목 장이 따로 있는 편이 없으면 그런 편을 전 쪽). "
           "직접 정독 편(앞 2편·부문 편)은 산업 자료 담당 한 명이 txt 전 쪽을 읽고 표·그림이 핵심인 쪽만 이미지로 연다 — 정독 RA에게 나누지 않는다. "
           "논지(--plan) 확인은 앞 2편만, 부문 편([부문 … 산업])은 --finish 관문에서):",
           *(ind_lines or ["- 없음"]),
           f"⑥ 증권사 리포트 {len(s['latest'])}건 — 최신 실적 코멘트 {EARN_MAX}편 + 정독에 아직 없는 증권사 대표, ④와 합쳐 상한 {LATEST_MAX} + 종목 리포트보다 늦은 같은 증권사 산업 편의 이 종목 의견(증권사마다 1편)(정독 RA가 전 쪽 — [애널리스트 직접 정독] 표시 편은 애널리스트가; 증권사별 K6 카드에 의견·목표가·추정·부문 가정·핵심 논리·직전 대비 변화 + [동력]·[산업]·원 출처·그림 쪽을 빠짐없이):",
           *([line(r) + ("" if r.get("after_release") else " · [실적 발표 전]") + (f" · [탐방]{direct_tail(r['file'])} · {MARK_AN}" if r.get("visit") else "")
              + (f" · [④ 보충]{direct_tail(r['file'])} · {MARK_AN}" if r.get("fill") else "")
              + (" · [산업 편 — 그 증권사 종목 리포트보다 늦다, 이 종목 의견·목표가는 보유한 것 중 이 편이 최신(추정 금액은 실린 경우만)]" + (pages_of(r, "읽을 쪽", cap=8) if r["n_pages"] > DEEP_PAGES else "")
                 if r.get("opinion") else "") + stale(r)
              for r in s["latest"]] or ["- 없음 — 증권사 커버리지 없음"]),
           "### B. 정독 RA 훑기 몫 (카드 정독과 동시에, 넘김에 '훑기' — 결과 deep/skim_{n}.md, 핵심 변수 후보는 skim_1만)",
           f"훑을 리포트 {len(s['helpers'])}건(정독 밖 증권사의 대표·대표 뒤 최신 코멘트·이벤트 리포트, 산업은 이 종목을 2쪽 이상 다룬 15쪽 이상 리포트 — 필요한 것만 골랐다) — 편당 첫 쪽·요약·추정 표만(산업 리포트는 첫 쪽 대신 '볼 쪽' — 이 종목 절·많이 언급한 쪽, 8쪽 상한): 리포트마다 핵심 논리 2~3줄(무엇 때문에 + 근거 숫자 1~2개 + 직전 대비 바뀐 점)·목표가 이력·고유 사실, 같은 증권사 논리가 바뀌면 '논리 변화', 끝에 '논리의 흐름'.",
           "변수 교차 확인(훑기 몫 skim_1을 맡은 정독 RA가 노트 끝 '## 핵심 변수 후보'): 주 애널리스트의 선정을 보지 않은 채 이 종목의 이익·가치를 가장 크게 움직이는 변수 5~7개(이름 | 왜 중요한가 | 숫자 근거) → kpi_plan.json cross_check.agent_list. 재료: 읽은 리포트 + "
           f"biz_models.md(틀 9개) · data/{code}/biz/ 최신 분기(사업의 내용·부문별 매출) · 회사 IR 최신 1건(②의 첫 줄) · tables/changes.md · quarterly.csv · data/{code}/recent_titles.md(최근 3개월 리포트·뉴스 제목 — 새 쟁점 확인용).",
           *[line(r) + (" · [상한 밖 증권사 대표 — 의견·목표가·직전 목표가·올해·내년 매출·영업이익·핵심 논리까지]" if r.get("over_cap") else "")
             + (f" · [{r['why']}]" if r.get("why") in ("이벤트", "대표 뒤 최신 코멘트", "이전 리포트 — 첫 쪽만(논리의 흐름)") else "")
             + (" · [상한 밖 증권사 최신 — 정독 기간 밖, 의견·목표가·추정·핵심 논리까지]" if r.get("why") == "상한 밖 증권사 최신" else "")
             + (f" · [{r['why']} — 증권사 {EVENT_BROKERS}곳 이상이 같은 주에 다룬 새 소식, 전 쪽 읽기]" if r.get("why", "").startswith("업종 사건")
                else pages_of(r, "볼 쪽", cap=8) if r.get("kind") == "industry" else "")
             for r in s["helpers"]],
           "증권신고서·투자설명서:", *[f"- {q}{' (빈 구간)' if q.name in empty_sec else ''}" for q in sorted((base / "sec").glob("*.md"))],
           f"뉴스: data/{code}/news/triage.md (A~D 등급, 기준선에 없는 사실만)",
           f"### C. 목록만 ({len(s['old'])}건, 읽지 않는다 — 뺀 이유: "
           + ", ".join(f"{k} {v}" for k, v in Counter(r.get("why", "기타") for r in s["old"]).most_common()) + ")",
           *[f"- {r['date']} {r['broker']} {r['title'][:40]} — {r.get('why', '')}" for r in s["old"] if r["date"] >= str(date.fromisoformat(asof) - timedelta(days=183))],
           ""]
    return out


def data_status(base, asof, chk, ir, idx=(), errs=None):
    """수집 결과가 비었거나 잘린 곳을 목록 맨 위에 보인다(막지 않는다) — 2026-12-03 점검: 뉴스 1,000건 상한(삼성SDI 일주일치),
    빈 컨센서스(라온로보틱스), 증권사 보유율 절반(IRGO 대비)이 아무 표시 없이 본문까지 갔다."""
    out = []
    cov = base / "news" / "coverage.json"
    if cov.exists():
        c = json.loads(cov.read_text(encoding="utf-8"))
        t = c.get("주제 질의만")
        out.append(f"- 뉴스: 전체 기사 {c['전체 기사'][0]}~{c['전체 기사'][1]}" + (f" (검색 1,000건 상한) — 그 앞 {t[0]}~는 주제 질의로만" + (f", {c['요청'][0]}~{t[0]}는 비어 있음" if t[0] > c["요청"][0] else "") if t else ""))
    cs = base / "consensus.json"
    rows = json.loads(cs.read_text(encoding="utf-8")).get("rows", {}) if cs.exists() else {}
    if not any(v.get("now") is not None for v in rows.values()):
        out.append("- 컨센서스: **비어 있음** — 증권사 추정은 리포트에서 직접 모은다(broker_views)")
    if chk.get("exist"):
        out.append(f"- 증권사 리포트: IRGO 목록 {chk['exist']}건 중 {chk['have']}건 보유({chk['have'] / chk['exist']:.0%}) — 못 구한 것은 2절")
    # 2026-12-08 덕산네오룩스: 현대차(404)·삼성(로그인 전환) 수집기가 깨져 최신이 8월인데 아무 표시 없이 지나갔다
    comp = sorted(x["date"] for x in idx if x.get("kind") == "company")
    m3 = str(date.fromisoformat(asof) - timedelta(days=92))
    if comp and comp[-1] < m3:
        miss = [f"{x['broker']} {x['date']}" for x in chk.get("list", []) if not x.get("have") and x["date"] > comp[-1]]
        out.append(f"- [경고] 최근 3개월 종목 리포트 0편(자료함 최신 {comp[-1]}) — 다른 출처 확인 필요"
                   + (f": IRGO 목록엔 있음 {', '.join(miss)}" if miss else ""))
    if errs:
        out.append(f"- [경고] 수집기 오류 {len(errs)}곳 — 그 증권사 홈페이지 리포트는 0건으로 처리됨(포털에 없으면 빠진다): "
                   + ", ".join(f"{k}({v[:60]})" for k, v in errs.items()))
    return ["## 자료 상태", *out, ""] if out else []


def image_specs(text):
    """정독 목록 A의 쪽 이미지 대상: '쪽 이미지 R919:1-38,44' 는 그 쪽만, 그 밖의 '- [R246]'·'- [I03]' 줄은 전 쪽.
    2026-12-07 피엠티 2회차: 메인 세션이 손으로 돌리느라 준비 5분 — 목록을 만들 때 같이 만든다.
    TXT_MARK 줄(직접 정독, txt 있음)은 미리 만들지 않는다 — 읽은 사람이 고른 쪽만 page_images.py로 연다(2차 감사)."""
    a = "\n".join(ln for ln in text.split("### A", 1)[-1].split("### B", 1)[0].splitlines() if TXT_MARK not in ln)
    specs = dict(re.findall(r"(?:쪽 이미지|읽을 쪽) ([RI]\d{2,4})(:[\d,\-]+)?", a))
    for k in re.findall(r"^- \[([RI]\d{2,4})\]", a, flags=re.M):
        specs.setdefault(k, "")
    return [k + v for k, v in specs.items()]


MARK_AN, MARK_IND = "[애널리스트 직접 정독]", "[산업 자료 담당 직접 정독]"   # 2026-12-08 덕산네오룩스: 쓰는 사람이 핵심 원문을 안 읽고 issue_map만 받아 썼다
MARK_IND_OLD = "[산업현황 담당 직접 정독]"   # 2차 감사 전 표시 — 옛 reading_tasks.md도 읽는다(같은 몫으로 센다)
# 카드 파일(glob). 산업 자료 담당은 편마다 한 실행 → deep/cards_industry_{ID}.md(3차 감사: 한 종목 직접 정독 txt 26만 자가 한 명 몫이었다) —
# 옛 cards_industry.md도 같은 glob에 걸린다
DIRECT_CARDS = {MARK_AN: "cards_analyst.md", MARK_IND: "cards_industry*.md", MARK_IND_OLD: "cards_industry*.md"}
TXT_MARK = "[txt 전 쪽 → 이미지는 고른 쪽]"   # 직접 정독: 글은 전 쪽 txt로, 표·그림이 핵심인 쪽만 이미지로(2차 감사 — 이미지 전 쪽 184쪽이 한 명 몫이었다)
TXT_MIN_CHARS = 100   # 쪽당 평균 글자(공백 제외)가 이보다 적으면 스캔 PDF로 보고 쪽 이미지 전 쪽


def direct_card(m, k):
    """표시 m 자료 k를 적을 카드 파일 이름(산업 자료 담당은 cards_industry_{k}.md)."""
    return DIRECT_CARDS[m].replace("*", f"_{k}")


def direct_files(deep, m):
    """표시 m 몫의 카드 파일들(산업 자료 담당은 cards_industry*.md 전부)."""
    return sorted(Path(deep).glob(DIRECT_CARDS[m]))


def txt_pages(file):
    """리포트 옆 같은 이름 .txt(수집기가 만든 것, 쪽은 \\f) → (경로, 쪽 수). 없거나 쪽 구분이 없거나 글자가 적으면(스캔 PDF) None."""
    t = Path(file).with_suffix(".txt")
    if not t.is_file():
        return None
    text = t.read_text(encoding="utf-8", errors="ignore")
    pages = text.split("\f")
    if len(pages) < 2 or len(re.sub(r"\s", "", text)) < TXT_MIN_CHARS * len(pages):
        return None
    return t, len(pages)


def direct_tail(file):
    """직접 정독 줄 꼬리: txt가 쓸 만하면 TXT_MARK + txt 경로, 아니면 원인대로 쪽 이미지 전 쪽.
    txt가 없는 PDF(회사 IR 폴더 — 수집기가 txt를 만들지 않는다, 3차 감사 I21)는 find_reports.pdf_txt로 만들어 같은 방식으로 읽는다."""
    p = Path(file)
    if p.suffix.lower() == ".pdf" and p.is_file() and not p.with_suffix(".txt").exists():
        try:
            from find_reports import pdf_txt
            pdf_txt(p)
        except Exception:  # 깨진 PDF — 쪽 이미지로
            pass
    tp = txt_pages(file)
    if tp:
        return f" · {TXT_MARK} txt {tp[0]} ({tp[1]}쪽)"
    if not p.with_suffix(".txt").is_file():
        return " · [txt 없음 — 쪽 이미지 전 쪽]"
    return " · [txt 글자 적음·쪽 구분 없음(스캔 PDF) — 쪽 이미지 전 쪽]"


def direct_ids(text):
    """정독 목록 A에서 쓰는 사람이 직접 읽는 자료 {ID: 표시} — 카드 정독 RA 몫의 관문(빠진 쪽·카드 없는 자료)에서 빼고, 논지·마무리 때 그 사람의 카드 파일로 본다.
    옛 산업 표시(MARK_IND_OLD)는 MARK_IND로 돌려준다."""
    a = text.split("### A", 1)[-1].split("### B", 1)[0]
    return {k: (MARK_IND if m == MARK_IND_OLD else m) for ln in a.splitlines() for m in DIRECT_CARDS if m in ln and ln.startswith("- ")
            for k in re.findall(r"^- \[([RI]\d{2,4})\]", ln)}


def segment_ids(text):
    """정독 목록 A의 부문 편([부문 '…' 산업]) ID — 논지(--plan) 산업 확인에서 빼고 --finish에서 본다."""
    a = text.split("### A", 1)[-1].split("### B", 1)[0]
    return {k for ln in a.splitlines() if "[부문 '" in ln for k in re.findall(r"^- \[([RI]\d{2,4})\]", ln)}


def full_read(r, name, code, pat):
    """⑤ 앞 2편·부문 편(산업 자료 담당 한 명이 직접 정독): txt가 있으면 글은 전 쪽, 이미지는 읽은 사람이 고른 쪽만(TXT_MARK) — 코드가 쪽을
    자르지 않는다. 다른 회사 장 쪽(sources.read_plan)은 '버린 쪽' 후보로만 보인다. txt가 없으면 예전처럼 쪽 이미지(다른 회사 장 빼고)."""
    if not r["id"]:
        return " · [정독 — 출처 ID 없음, source_ids를 다시 만든다]"
    import sources
    ment = f" · 이 종목 언급 쪽 {spans(r['pages'])}" if r.get("pages") else " · 이 종목 언급 쪽 없음"
    try:
        p = sources.read_plan(r["file"], name, code, pat)
    except Exception:  # PDF가 안 열리면 전 쪽
        p = {"read": [], "skip": []}
    other = f" · 다른 회사 장 {spans(p['skip'])}(버린 쪽 후보 — 읽고 판단)" if p["skip"] else ""
    if txt_pages(r["file"]):
        return f" · [산업 장 정독 — 목차 먼저]{direct_tail(r['file'])}{ment}{other}"
    img = f"{r['id']}:{spans(p['read'])}" if p["skip"] and p["read"] else r["id"]
    return f" · [산업 장 정독 — 목차 먼저, 다른 회사 장은 언급 쪽만 읽고 나머지는 '버린 쪽']{direct_tail(r['file'])} · 쪽 이미지 {img}{ment}"



def segment_pending(code):
    """실행 B(본문·산업현황) 전 관문 — 부문 편([부문 … 산업]) 산업 자료 담당 카드가 아직 없으면 경고 글(없으면 ''). --numbers가 부른다
    (3차 감사: 부문 편은 2차 --tasks 뒤에 띄워 늦게 끝나는데 산업현황이 그 카드 없이 쓰일 수 있었다)."""
    from issue_cards import direct_unread
    rt = DATA / code / "reading_tasks.md"
    seg = segment_ids(rt.read_text(encoding="utf-8")) if rt.exists() else set()
    miss = [m for m in direct_unread(code, [MARK_IND]) if m.split("(")[0] in seg]
    return (f"부문 편 산업 자료 담당 카드가 아직 없다: {', '.join(miss)} — 그 편의 hg-industry가 끝나고 python issue_cards.py {code} 다음 "
            f"--final을 다시 돌린 뒤 실행 B(산업현황)를 띄운다") if miss else ""


def segment_warning(code):
    """analyst_primary.md '## 사업 구성' 부문 줄이 0건이면 맨 위 경고 — 부문 산업 리포트를 못 고른다(①-a 뒤 --tasks를 다시)."""
    from sources import segments
    if segments(code):
        return []
    return ["## [경고] 사업 구성 0건",
            f"- data/{code}/deep/analyst_primary.md '## 사업 구성'에 '- 부문: 이름 | 매출 비중 n% | 키워드: …' 줄이 없다 — 매출 20% 넘는 부문의 "
            "산업 리포트(⑤ 부문 편)를 고르지 못했다. 주 애널리스트 ①-a를 쓴 뒤 `research.py {코드} {기준일} --tasks`를 다시 돌린다", ""]


def auto_page_images(code, text):
    specs = image_specs(text)
    if specs:
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("page_images.py")), code, *specs],
                           capture_output=True, text=True, encoding="utf-8")
        print(f"[쪽 이미지] {' '.join(specs)} → {'완료' if r.returncode == 0 else '실패: ' + r.stderr[-200:]}")


def tasks(code, name, asof, has_recipe, failed):
    """사람이 할 일 목록: 레시피, 정독 묶음(종목 리포트·산업 리포트 삼현 부분·IR·DART·뉴스), 작성."""
    base = DATA / code
    rep = DATA / "reports" / name
    idx = json.loads((rep / "index.json").read_text(encoding="utf-8")) if (rep / "index.json").exists() else []
    chk = json.loads((base / "report_checklist.json").read_text(encoding="utf-8")) if (base / "report_checklist.json").exists() else {}
    ir = json.loads((base / "ir_index.json").read_text(encoding="utf-8")) if (base / "ir_index.json").exists() else []
    sec_idx = base / "sec" / "index.json"
    empty_sec = {Path(r["file"]).name for r in (json.loads(sec_idx.read_text(encoding="utf-8")) if sec_idx.exists() else [])
                 if "file" in r and not (r.get("risk_len") and r.get("biz_len"))}
    L = [f"# {name}({code}) 정독·작성 할 일 (기준일 {asof})", "", *segment_warning(code), *blind_lines(code), *data_status(base, asof, chk, ir, idx, json.loads((rep / "collector_errors.json").read_text(encoding="utf-8"))
                                                   if (rep / "collector_errors.json").exists() else None)]
    kwf = rep / "keywords.json"
    if kwf.exists():
        k = json.loads(kwf.read_text(encoding="utf-8"))
        L += [f"산업 리포트 업종 키워드: {', '.join(k['kw'])}" + ("  **[확인 필요] 자동 추출 — 틀리면 find_reports.py --kw로 산업 리포트만 다시 받고 --tasks(스킬 collect.md 1절)**" if k.get("auto") else ""), ""]
    if failed:
        L += ["## 실패한 단계", *[f"- {f}" for f in failed], ""]
    if not has_recipe:
        L += ["## 0. 사업의 내용 레시피", f"- data/{code}/biz/*.md의 매출실적·생산능력 표를 보고 recipe.json 작성 → `python biz_series.py {code}` → `python charts.py {code}`", ""]
    L += reading_section(code, asof, base, ir, empty_sec, chk.get("missing") or ())
    if chk.get("missing"):
        L += [f"## 2. 못 구한 리포트 {len(chk['missing'])}건 (IRGO 기준 {chk['exist']}건 중 보유 {chk['have']}건) — 참고용(본문에 적지 않는다)",
              *[f"- {m['date']} {m['broker']} {m['title']}" for m in chk["missing"]], ""]
    L += ["## 3. 이후 순서 — 스킬 stock-research-report SKILL.md 체크리스트를 본다(원본 하나 — 여기에 사본을 두지 않는다)", ""]
    (base / "reading_tasks.md").write_text("\n".join(L), encoding="utf-8")
    print(f"\n할 일 목록: {base / 'reading_tasks.md'}")
    auto_page_images(code, "\n".join(L))
    print("\n".join(role_lines("\n".join(L))))


def role_lines(text):
    """--tasks 끝 '띄울 담당 목록'(편 → 역할) — 2차 --tasks 뒤 새로 생긴 ⑤ 셋째 편·부문 편을 메인이 배정하지 않아 모으기에서 막혔다(원익머트리얼즈)."""
    ids = lambda part: list(dict.fromkeys(re.findall(r"^- \[([RI]\d{2,4})\]", part, flags=re.M)))  # noqa: E731
    a, b = text.split("### A", 1)[-1].split("### B", 1) if "### B" in text else (text.split("### A", 1)[-1], "")
    d = direct_ids(text)
    an = [k for k in ids(a) if d.get(k) == MARK_AN]
    ind = [k for k in ids(a) if d.get(k) == MARK_IND]
    ra = [k for k in ids(a) if k not in d]
    skim = ids(b.split("### C", 1)[0])
    return ["", "== 띄울 담당 목록(편 → 역할) — 지난 목록과 비교해 새로 생긴 편도 배정한다",
            f"- 애널리스트 직접 정독(hg-analyst → deep/cards_analyst.md): {', '.join(an) or '없음'}",
            f"- 산업 자료 담당(hg-industry, 편마다 한 실행 → deep/cards_industry_{{ID}}.md): {', '.join(ind) or '없음'}",
            f"- 정독 RA 카드(hg-reader → deep/cards_{{묶음}}.md): {', '.join(ra) or '없음'}",
            f"- 정독 RA 훑기(hg-reader → deep/skim_{{n}}.md): {', '.join(skim) or '없음'}"]


# 재실행 정리(--archive-run): 이전 실행의 판단·작성·계산 산출물. 수집 자료(reports·tables·biz·pages·source_ids·quarterly·consensus·
# recipe)는 남긴다. numbers.json·estimates·valuation·model.xlsx는 --numbers(facts_calc·estimate·valuation·model)가 다시 만든다 —
# 수집 단계는 numbers.json을 만들지 않고 charts.py가 있으면 읽기만 한다(2차 감사: 옛 F 키가 새 실행 본문 자리표시를 채웠다)
ARCHIVE = ["deep/cards_*", "deep/issue_map*", "deep/edit_*", "deep/broker_cards*", "deep/skim_*", "deep/analyst_primary.md",
           "body", "draft", "outline.md", "claims*.md", "thesis.md", "pitch.md", "challenge.md", "chief_*", "factcheck*", "fixes.md",
           "*_plan.json", "model.json", "model.xlsx", "panel_*.md", "panel", "numbers.json", "estimates.json", "estimate_tables.md",
           "valuation.json", "broker_views.json", "broker_views.md", "issues.md", "report.md", "cite_check.md", "run_log.md", "research",
           "deep/figures_*", "captures", "checked_negatives.txt", "peers.md", "filled_values.json", "verify_trace.csv", "blog.md"]   # captures/는 수집이 아니라 plan_charts가 chart_plan.json(판단)으로 자른 것(3차 감사)


def archive_run(code, now=None):
    """이전 실행의 산출물을 data/_이전/{코드}_{YYYYMMDD_HHMM}/으로 옮긴다 — 종목 폴더 D 밖(D 안에 두면 glob('*.md')·rglob이 옛 파일을 다시 읽는다).
    2026-12-08 실행 전 감사: 옛 thesis·검수·카드가 남아 새 실행의 관문을 풀거나 직접 정독 확인을 속였다.
    같은 이름이 이미 있으면 덮어쓰지 않고 남긴다. 옮긴 상대 경로 목록을 돌려준다."""
    from datetime import datetime
    base = DATA / code
    dst = DATA / "_이전" / f"{code}_{(now or datetime.now()):%Y%m%d_%H%M}"
    moved = []
    for pat in ARCHIVE:
        for p in sorted(base.glob(pat)):
            rel = p.relative_to(base).as_posix()
            t = dst / rel
            if t.exists():
                print(f"[건너뜀] {rel} — {dst.name}에 같은 이름이 있다(덮어쓰지 않음)")
                continue
            t.parent.mkdir(parents=True, exist_ok=True)
            p.replace(t)
            moved.append(rel)
    print(f"[이전 실행 정리] {len(moved)}개 → {dst}" + "".join(f"\n- {m}" for m in moved))
    return moved


def numbers(code):
    """숫자 원천을 확정한다(--numbers, --finish 첫 단계): 추정(estimate) → 모델(model_plan.json 있을 때) → 밸류(밴드·피어) → numbers.json.
    작성자는 본문 전에 이것을 돌려 numbers.json 키를 보고 자리표시를 쓴다.
    피치 관문(thesis_check.pitch_gate): pitch.md가 있으면 센터장 '통과' 뒤에만 — 본문 직전 코드 단계가 여기다(--plan은 피치보다 앞)."""
    base = DATA / code
    from thesis_check import pitch_gate
    ok, msg = pitch_gate(code)
    if not ok:
        print(f"[중단] {msg}. (숫자 원천·Word는 만들지 않았다)")
        return False
    if msg:
        print(f"[경고] {msg}")
    if seg := segment_pending(code):
        print(f"[경고] {seg}")
    import plan_draft
    if todo := plan_draft.blanks(base):
        print(f"[중단] 추정 입력에 '채우기' {len(todo)}칸이 남았다: " + ", ".join(todo[:12]))
        return False
    if not (base / "estimate_plan.json").exists() or not run("자체 추정(estimate_plan.json)", "estimate.py", code):
        print("[중단] 자체 추정 계획(estimate_plan.json)을 쓰고 다시. (Word는 만들지 않았다)")
        return False
    if not (base / "model_plan.json").exists():  # IR 양식 Forecast 표(지배순이익·EPS·BPS·PER F)와 예상 PER 비교의 원천
        print("[중단] model_plan.json이 없다 — 분기 부문 추정 → 지배순이익·EPS·BPS(model.py 상단 형식)를 쓰고 다시")
        return False
    if not run("추정 모델(model_plan.json)", "model.py", code):
        print("[중단] model.py 검사 실패 — model_plan.json을 고친 뒤 다시. (Word는 만들지 않았다)")
        return False
    e = json.loads((base / "estimates.json").read_text(encoding="utf-8"))  # 숫자 한 벌: 시나리오 '기본' = 모델(같은 연도)
    years = json.loads((base / "estimate_plan.json").read_text(encoding="utf-8"))["years"]
    m = json.loads((base / "model.json").read_text(encoding="utf-8"))["annual"]
    off = [f"{y} {lab} 시나리오 기본 {e['시나리오']['기본'][k][i]:,} ≠ 모델 {m[str(y)][mk]:,.0f}"
           for i, y in enumerate(years) if str(y) in m for lab, k, mk in (("매출", "매출", "rev"), ("영업이익", "영업이익", "op"))
           if abs(e["시나리오"]["기본"][k][i] - m[str(y)][mk]) > 0.02 * max(abs(m[str(y)][mk]), 1)]
    if off:
        print("[중단] estimate_plan.json 기본 시나리오가 model_plan.json과 다르다(2% 초과) — 리포트에 숫자가 두 벌 실린다. 기본을 모델에 맞추고 약세·강세만 따로 둔다:")
        print("\n".join("  " + x for x in off))
        return False
    for f in ("valuation.json", "charts/30_pbr_band.png"):  # 실패하면 옛 기준일 값·그림이 남지 않게
        (base / f).unlink(missing_ok=True)
    if not run("Valuation(밴드·피어)", "valuation.py", code):
        print("[중단] valuation.py 실패 — 시세·재무 수집을 확인하고 다시(밴드·피어 없이 Valuation 절을 쓰지 않는다)")
        return False
    if not run("숫자 원천(numbers.json)", "facts_calc.py", code):
        print("[중단] numbers.json을 만들지 못했다. (Word는 만들지 않았다)")
        return False
    v = json.loads((base / "valuation.json").read_text(encoding="utf-8"))
    if v.get("peer_error"):
        print(f"[경고] 피어 조회 실패 — 피어 대비 할인/할증 문장을 쓰지 않는다: {v['peer_error']}")
    keys = json.loads((base / "numbers.json").read_text(encoding="utf-8"))
    import facts_calc
    import fnguide_first
    if gap := fnguide_first.formula_gap(base, keys):   # 확정된 기간의 입력이 틀리면 거기서 이어지는 추정·목표주가도 틀린다
        (base / "numbers.json").unlink()
        print("[중단] 이미 확정된 기간의 배수·감가상각이 FnGuide와 다르다 — 식·주식 수·입력을 고치거나, 이유를 확인했으면 fill.json '대조 예외'에 적는다:")
        print("\n".join("  " + x for x in gap))
        return False
    for w in facts_calc.nonop_gap(base) + facts_calc.model_warnings(base) + facts_calc.market_gap(base):  # 영업이익 ≠ 지배순이익·모델 계획의 빈 곳·시장 예상과의 차이(막지 않음)
        print(f"[경고] {w}")
    if not any(".band_" in k for k in keys):
        print("[알림] 밴드 키 없음(공시 재무가 있는 달 24개월 미만) — Valuation에 밴드 문장·30_pbr_band 도표를 쓰지 않고 피어 중심으로")
    if not any(k.startswith("peer.") for k in keys):
        print("[알림] 피어 키 없음 — 피어 대비 문장을 쓰지 않는다(kpi_plan.json peers 확인)")
    print(f"numbers.json 키 {len(keys)}개 — 시장·밸류 키: " + ", ".join(k for k in keys if "@" in k))
    return True


LITE_BLOCK = {"citations.py", "verify_numbers.py", "audits.py"}   # 가벼운 판이 막는 관문: 출처·숫자 대조(+ 절 순서는 아래에서)


def finish(code, force=False, lite=False):
    """검사를 모두 통과해야 Word를 만든다(사람이 깜빡해도 막힌다).
    lite(가벼운 판 평가 — 스킬 stock-research-lite): 숫자 대조·출처·절 순서만 막고 나머지 관문 실패는 경고, 결과물 이름 '_lite'."""
    import os
    import style_lint
    if lite:
        os.environ["HG_LITE"] = "1"   # build_docx(하위 프로세스)·build_pdf·thesis_check.review_missing이 읽는다
    rt = DATA / code / "reading_tasks.md"
    failed = re.search(r"## 실패한 단계\s*\n(.*?)(?:\n\s*\n|$)", rt.read_text(encoding="utf-8"), re.S) if rt.exists() else None
    bad = [x[2:] for x in failed.group(1).splitlines() if x.startswith("- ") and "누락 대조" not in x] if failed else []  # 누락 대조는 다시 수집해도 안 풀린다 — 2절 목록으로 본다
    bad = ["- " + x for x in still_failed(DATA / code, bad, failed_since(DATA / code))]  # 그 뒤 다시 돌려 고친 단계는 뺀다
    if bad and not force:  # 2026-12-03 점검: 수집이 실패한 채로 Word까지 갔다
        print("[중단] 수집 실패한 단계가 있다 — 그 단계만 다시 돌리거나, 영향이 없으면 --finish --force\n" + "\n".join(bad))
        return
    if not numbers(code):
        return
    if not run("도표 계획(chart_plan.json)", "plan_charts.py", code):  # 밸류 뒤: 30_pbr_band.png가 먼저 있어야 한다
        print("[중단] 도표 계획을 고친 뒤 다시 --finish. (Word는 만들지 않았다)")
        return
    if not run("증권사 통합(broker_views.json)", "broker_views.py", code, full=True):
        print("[중단] 증권사 통합 표를 채운 뒤 다시 --finish. (Word는 만들지 않았다)")
        return
    if not (DATA / code / "body").exists():
        print("[중단] body/가 없다 — 본문은 data/{코드}/body/NN_절이름.md에 쓴다(옛 report.md로 검사하지 않는다)")
        return
    try:
        if style_lint.join_body(code):
            print(f"본문 합침: data/{code}/body/*.md → report.md")
    except ValueError as e:
        print(f"[중단] {e}")
        return
    gates = [("논지·반박(thesis.md·challenge.md)", "thesis_check.py", True), ("변수 선정표(kpi_plan.json)", "kpi_check.py", True),
             ("인용 검사(출처 ID)", "citations.py", True), ("숫자 검증(출처없음)", "verify_numbers.py", verify_summary),
             ("실적 숫자 대조·방향 감사(공시 실적·numbers.json)", "audits.py", True), ("필수 항목 점검(블로그·증권사 기준)", "coverage.py", True),
             ("문체·구성 검사", "style_lint.py", True)]
    warns = []   # 경고(칸 채우기 등)는 막지 않고 모아서 한 번 더 보인다 — Word·PDF '_초안' 여부와 무관
    bad = []   # 2026-12-08 덕산네오룩스: 하나 걸릴 때마다 멈춰 13분씩 재실행 — 다 돌리고 모아서 멈춘다
    for step, py, full in gates:
        if not run(step, py, code, full=full, warns=warns):
            if lite and py not in LITE_BLOCK:
                warns.append(f"{step}: 실패 — 가벼운 판(--lite)이라 막지 않음(위 출력 참고)")
            else:
                bad.append(step)
    if lite:
        order = [p for p in style_lint.structure((DATA / code / "report.md").read_text(encoding="utf-8")) if "순서가 다르다" in p]
        if order:
            print("\n=== 절 순서(가벼운 판 관문)\n" + "\n".join("  " + p for p in order))
            bad.append("절 순서")
    if warns:
        print(f"\n=== 경고 {len(warns)}개(막지 않음 — 고칠지는 작성자가 판단)\n" + "\n".join("  " + w for w in warns))
    if bad:
        print(f"[중단] 걸린 관문 {len(bad)}개 — {', '.join(bad)}. 위 출력을 한꺼번에 고친 뒤 다시 --finish. (Word는 만들지 않았다)")
        return
    from thesis_check import review_hint
    hint = review_hint(code)  # 멈추지 않는다 — 빠진 게 있으면 Word·PDF 이름이 '_초안'
    if hint:
        print(f"[알림] {hint}\n  채우기 전까지 Word·PDF 이름이 '_초안'")
    if run("Word", "build_docx.py", code):
        import track
        track.snapshot(code)  # 발간 시점 우리 추정·컨센서스 기록(output/track.csv) — 실적 공시 뒤 python track.py
    try:
        import build_pdf
        print(f"PDF: {build_pdf.build(code)}")
    except ModuleNotFoundError as e:
        print(f"[알림] PDF 건너뜀 — {e.name} 없음(pip install playwright 후 playwright install chromium)")
    except Exception as e:  # PDF는 Word 다음 산출물 — 실패해도 Word는 남긴다
        print(f"[경고] PDF 실패: {e}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("code")
    ap.add_argument("asof")
    ap.add_argument("--since", default=None, help="리포트 수집 시작일(기본: 기준일 1년 반 전)")
    ap.add_argument("--finish", action="store_true")
    ap.add_argument("--numbers", action="store_true", help="본문 쓰기 전: 추정 → 모델 → 밸류 → numbers.json만(자리표시 키 확인용)")
    ap.add_argument("--force", action="store_true", help="--finish와 함께: 수집 실패한 단계가 남아 있어도 진행")
    ap.add_argument("--lite", action="store_true", help="--finish와 함께(가벼운 판 평가): 숫자 대조·출처·절 순서만 막고 나머지는 경고, 결과물 이름 '_lite'")
    ap.add_argument("--kw", nargs="*", default=None, help="산업 리포트 업종 키워드(증권사가 쓰는 업종 이름, 예: 2차전지 ESS) — 없으면 자동 추출 [확인 필요]")
    ap.add_argument("--tasks", action="store_true", help="수집 없이 reading_tasks.md만 다시 만든다(IR 찾기 결과를 합친 뒤)")
    ap.add_argument("--exclude", nargs="*", default=None, help="블라인드 시험: 이 발행처(예: 한국IR협의회)의 리포트·그 리포트를 인용한 뉴스를 빼고 _blind_{코드}/로 옮긴다")
    ap.add_argument("--archive-run", action="store_true", help="재실행 전: 이전 실행 산출물(카드·논지·본문·검수·계획·숫자·조사)을 data/_이전/{코드}_{시각}/으로 옮긴다")
    a = ap.parse_args()
    if a.archive_run:
        archive_run(a.code)
    elif a.finish:
        finish(a.code, a.force, a.lite)
    elif a.numbers:
        sys.exit(0 if numbers(a.code) else 1)
    elif a.tasks:
        from sources import source_ids
        nm = json.loads((DATA / a.code / "meta.json").read_text(encoding="utf-8"))["name"]
        if a.exclude:
            exclude(a.code, nm, a.exclude, a.asof)
        merge_ir_found(a.code, nm)   # IR 찾기 결과 → IR/ + ir_index.json (source_ids가 새 I 번호를 붙이기 전에)
        source_ids(a.code)
        old = DATA / a.code / "reading_tasks.md"  # 수집 때 실패한 단계는 다시 만들어도 남긴다 — 그 뒤 산출물이 새로 생긴 단계만 뺀다
        prev = re.search(r"## 실패한 단계\s*\n(.*?)\n\s*\n", old.read_text(encoding="utf-8"), re.S) if old.exists() else None
        failed = [x[2:] for x in prev.group(1).splitlines() if x.startswith("- ")] if prev else []
        fixed = [f for f in failed if f not in still_failed(DATA / a.code, failed, failed_since(DATA / a.code))]
        if fixed:
            print("실패 목록에서 뺌(산출물이 새로 생김): " + ", ".join(fixed))
        failed = [f for f in failed if f not in fixed]
        tasks(a.code, nm, a.asof, (DATA / a.code / "recipe.json").exists(), failed)
    else:
        collect(a.code, a.asof, a.since or str(date.fromisoformat(a.asof) - timedelta(days=540)), a.kw, a.exclude)

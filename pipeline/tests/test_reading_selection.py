"""정독 목록 A 선정 — 날짜가 아니라 정보량 기준(덕산네오룩스 213420, 2026-12-08).
A⑥이 8월 실적 코멘트 3편(6~7쪽)뿐이고 자회사 심층(iM 「현대중공업터보기계 기업 가치 재평가」)·NR 심층(하나)·테마 리포트가 빠졌다.
산업은 이 회사가 표 한 줄씩 2쪽 나온 반도체 리포트(신한 「Upgrade!(폼팩터, 메모리 CapEx)」)가 증권사 최신이라 맨 앞에 왔다."""
import json

import fitz

import sources


def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "DATA", tmp_path)
    b = tmp_path / "X"
    b.mkdir(parents=True)
    (b / "meta.json").write_text(json.dumps({"name": "테스트"}, ensure_ascii=False), encoding="utf-8")
    root = tmp_path / "reports" / "테스트"
    root.mkdir(parents=True)
    return root, []


def add(root, rows, kind, d, br, title, n, pages=(1,), hits=None):
    f = root / f"{d}_{br}_{len(rows)}.pdf"
    doc = fitz.open()
    for _ in range(n):
        doc.new_page()
    doc.save(f)
    doc.close()
    rows.append({"kind": kind, "broker": br, "date": d, "title": title, "file": str(f), "pages": list(pages),
                 "hits": len(pages) if hits is None else hits})


def save(root, rows):
    (root / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")


def test_company_a_is_two_earnings_plus_theme_reports(tmp_path, monkeypatch):
    root, rows = setup(tmp_path, monkeypatch)
    # 실적 시즌(8월) — 세 증권사가 며칠 사이에 낸 실적 코멘트
    add(root, rows, "company", "2026-08-13", "신한투자증권", "신모델 사이클 진입", 7)
    add(root, rows, "company", "2026-08-13", "IBK투자증권", "수익성이 증명한 최선호주 자격", 6)
    add(root, rows, "company", "2026-08-07", "iM증권", "과도한 저평가 상황", 7)
    # 실적 시즌 밖 — 주제 리포트
    add(root, rows, "company", "2026-06-10", "iM증권", "하방 리스크 제한적, 적극적 비중 확대 구간", 9)   # 주가·밸류 코멘트
    add(root, rows, "company", "2026-03-24", "iM증권", "현대중공업터보기계 기업 가치 재평가 필요", 9)
    add(root, rows, "company", "2026-03-09", "iM증권", "마법 같은 프라이버시 디스플레이의 최대 수혜", 8)
    add(root, rows, "company", "2026-01-20", "SK증권", "프라이버시 디스플레이의 최대 수혜 마법", 8)   # 같은 주제 — 하나만
    add(root, rows, "company", "2025-12-07", "하나증권", "테스트 (213420.KQ/NR): IT OLED 채용 확대", 5)
    add(root, rows, "company", "2026-02-13", "IBK투자증권", "4Q25 Review: 명확한 성장 시그널", 6)   # 실적 리뷰
    add(root, rows, "company", "2025-07-18", "키움증권", "Black PDL이 바꿀 기업 가치", 7)   # 12개월 밖
    add(root, rows, "company", "2026-04-29", "스터닝밸류리서치", "플래그십 필수요소 블랙 PDL 주목", 3)   # 3쪽 이하 코멘트
    save(root, rows)
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    # 실적 코멘트는 최신 2편 + 정독에 아직 없는 증권사(IBK)의 대표만 — 남는 몫은 주제 리포트
    assert [(r["broker"], r["date"]) for r in s["latest"]] == [("신한투자증권", "2026-08-13"), ("iM증권", "2026-08-07"), ("IBK투자증권", "2026-08-13")]
    assert [(r["broker"], r["date"]) for r in s["deep"]] == [   # 정보량(쪽수) 순, 시즌 밖 우선, 같은 주제·주가 코멘트·리뷰 제외
        ("iM증권", "2026-03-24"), ("iM증권", "2026-03-09"), ("하나증권", "2025-12-07")]
    assert all(r.get("theme") for r in s["deep"])
    assert ("SK증권", "2026-01-20") not in [(r["broker"], r["date"]) for r in s["deep"]]


def test_broker_with_theme_pick_main_goes_to_skim(tmp_path, monkeypatch):
    """주제 리포트로 이미 정독하는 증권사의 대표(실적 코멘트)는 정독을 늘리지 않고 정독 RA 훑기 몫이 의견·목표가를 적는다."""
    root, rows = setup(tmp_path, monkeypatch)
    add(root, rows, "company", "2026-08-13", "신한투자증권", "신모델 사이클 진입", 7)
    add(root, rows, "company", "2026-08-12", "iM증권", "과도한 저평가 상황", 7)
    add(root, rows, "company", "2026-08-13", "IBK투자증권", "수익성이 증명한 최선호주 자격", 6)
    add(root, rows, "company", "2026-07-10", "IBK투자증권", "불황을 극복한 기술 경쟁력", 6)
    save(root, rows)
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    assert [r["broker"] for r in s["latest"]] == ["신한투자증권", "iM증권"]
    assert [(r["broker"], r["date"]) for r in s["deep"]] == [("IBK투자증권", "2026-07-10")]
    assert [(r["broker"], r["date"]) for r in s["helpers"] if r.get("over_cap")] == [("IBK투자증권", "2026-08-13")]


def test_visit_note_in_latest_marked_for_analyst(tmp_path, monkeypatch):
    """⑥ 안의 탐방·NDR·방문 리포트는 애널리스트 직접 정독(visit) — 탐방을 못 하는 우리에게 '새로 들어가는 것'의 원천.
    직접 정독 몫은 ④ 상한(심층 2 + THEME_MAX) 안에서만 — 꽉 차면 표시하지 않는다."""
    root, rows = setup(tmp_path, monkeypatch)
    add(root, rows, "company", "2026-11-10", "KB증권", "NDR 후기: 신공장 순항", 6)
    add(root, rows, "company", "2026-11-09", "NH투자증권", "기업방문 노트", 5)
    add(root, rows, "company", "2026-11-08", "메리츠증권", "3Q 실적 코멘트", 7)
    add(root, rows, "company", "2026-11-07", "DS투자증권", "방문객 증가", 6)   # '방문객'은 탐방이 아니다
    save(root, rows)
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    assert {r["broker"] for r in s["latest"] if r.get("visit")} == {"KB증권", "NH투자증권"}
    monkeypatch.setattr(sources, "THEME_MAX", 0)
    for k in range(2):   # 심층 2편으로 ④ 상한(2 + 0)이 찬다
        add(root, rows, "company", f"2026-0{k + 3}-01", f"심층{k}", "심층 분석", 25)
    save(root, rows)
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    assert len(s["deep"]) == 2 and not any(r.get("visit") for r in s["latest"])


def test_theme_budget_within_latest_max(tmp_path, monkeypatch):
    """주제 리포트(6개월 밖 증권사들 — 대표가 아니라 후보)는 THEME_MAX까지, 실적 코멘트와 합쳐 latest_max 안."""
    root, rows = setup(tmp_path, monkeypatch)
    add(root, rows, "company", "2026-11-06", "KB증권", "3Q Review", 6)
    add(root, rows, "company", "2026-11-06", "NH투자증권", "3Q 리뷰", 6)
    add(root, rows, "company", "2026-11-07", "메리츠증권", "3Q 실적 코멘트", 6)
    for k, br in enumerate(["DS투자증권", "SK증권", "교보증권", "유진투자증권", "한화투자증권", "대신증권", "LS증권", "하나증권"]):
        add(root, rows, "company", ["2025-10-15", "2025-11-15", "2025-12-15", "2026-01-15", "2026-02-15", "2026-03-15", "2026-04-15", "2026-05-15"][k], br, ["전고체 배터리", "로봇 감속기", "원전 기자재", "해상풍력 케이블", "HBM 패키징", "수소 연료전지", "우주 위성", "바이오 CDMO"][k], 8)
    save(root, rows)
    s = sources.reading_split("X", "2026-12-07", "2026-11-05", latest_max=5)
    assert len(s["latest"]) == 2 and len(s["deep"]) == 3   # 정독 총 상한 = latest_max
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    assert len(s["latest"]) + len(s["deep"]) <= sources.LATEST_MAX and len(s["deep"]) == sources.THEME_MAX


def test_industry_table_line_mention_ranked_last(tmp_path, monkeypatch):
    """이 회사가 쪽마다 한 번씩(표 한 줄)만 나오는 리포트는 증권사 최신이어도 맨 뒤 — 이 회사를 여러 번 다룬 리포트가 먼저."""
    root, rows = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(sources, "listed", lambda q: False)   # 'Begin'·'Upgrade!'는 상장사가 아님(실제로는 네이버 자동완성이 확인)
    add(root, rows, "industry", "2026-11-11", "신한투자증권", "Upgrade!(폼팩터, 메모리 CapEx)", 54, [12, 46], hits=2)
    add(root, rows, "industry", "2026-05-28", "신한투자증권", "Begin(기술 패러다임 변화의 시작)", 39, [7, 10, 22, 27, 28, 30, 31, 33], hits=15)
    add(root, rows, "industry", "2026-03-24", "신한투자증권", "[the Blue Book] 생산적금융", 121, [96, 112, 116, 119], hits=4)
    add(root, rows, "industry", "2026-02-26", "신한투자증권", "OLED 초격차", 90, [3, 12, 13, 55, 65, 66, 67, 68, 69], hits=17)
    save(root, rows)
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    assert [r["title"][:5] for r in s["industry"]] == ["Begin", "OLED "]
    assert "Upgrade!(폼팩터, 메모리 CapEx)" in [r["title"] for r in s["helpers"]]   # 볼 쪽만 훑기


def _txt(rows, first):
    from pathlib import Path
    Path(rows[-1]["file"]).with_suffix(".txt").write_text(first + "\f본문" * 3, encoding="utf-8")


def test_serial_issue_ranked_after_analysis_in_industry_top2(tmp_path, monkeypatch):
    """정기물(월보·Weekly)은 ⑤ 앞 2편 순위에서 뒤로 — index 제목에 시리즈 머리말이 없어도 첫 쪽 머리로 알아본다.
    SNT모티브 R473(대신 '결국은 본업' — 첫 쪽 '2026.10월 월보'), 원익머트리얼즈 R790(하나 — 첫 쪽 '반도체 및 소부장 Weekly')."""
    root, rows = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(sources, "listed", lambda q: False)
    add(root, rows, "industry", "2026-11-20", "대신증권", "결국은 본업", 56, [1, 3, 5, 7, 9], hits=12)
    _txt(rows, " \n \n산업분석 2026.10.07 \nwww.daishin.com \n2026.10월 월보 & 3Q26 Preview \n자동차/ \n2차전지 \n 결국은 본업")
    add(root, rows, "industry", "2026-11-19", "하나증권", "DRAM 가격 상향 예상되는 가운데 공포감은 극대", 31, [2, 4, 6, 8], hits=10)
    _txt(rows, " \n  DRAM 가격 상향 예상되는 가운데 공포감은 극대 \n  반도체 및 소부장 Weekly  I 2026.10.19 \n")
    add(root, rows, "industry", "2026-11-13", "KB증권", "로봇과 자율주행이 돌려줄 가치", 72, [33, 49], hits=5)
    _txt(rows, "2026년 11월 13일 I Equity Research\n자동차 Overweight\n지난 한 주간 주가는 2주간 하락")   # '한 주간'·'2주간'은 정기물 표시가 아니다
    add(root, rows, "industry", "2026-10-01", "NH투자증권", "자동차에 더해질 로봇의 가치", 78, [19, 20], hits=4)
    save(root, rows)
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    assert [r["broker"] for r in s["industry"][:2]] == ["KB증권", "NH투자증권"]


def test_serial_issue_still_read_when_only_serials(tmp_path, monkeypatch):
    """정기물밖에 없으면 지금처럼 ⑤ 정독에 들어간다(빼지 않고 순위만 낮춘다)."""
    root, rows = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(sources, "listed", lambda q: False)
    add(root, rows, "industry", "2026-11-20", "대신증권", "결국은 본업", 56, [1, 3, 5], hits=6)
    _txt(rows, "산업분석 2026.10.07 \n2026.10월 월보 & 3Q26 Preview")
    add(root, rows, "industry", "2026-11-19", "하나증권", "DRAM 가격 상향", 31, [2, 4], hits=4)
    _txt(rows, "DRAM 가격 상향 \n반도체 및 소부장 Weekly I 2026.10.19")
    save(root, rows)
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    assert [r["broker"] for r in s["industry"][:2]] == ["대신증권", "하나증권"]


def test_serial_issue_not_third_when_analysis_exists(tmp_path, monkeypatch):
    """셋째 자리(가장 깊이 다룬 1편)도 정기물이 아닌 편이 있으면 그것만 — 원익머트리얼즈 R755·R790(하나 Weekly)이 셋째로 들어갔다."""
    root, rows = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(sources, "listed", lambda q: False)
    add(root, rows, "industry", "2026-11-20", "KB증권", "반도체 전망", 40, [3, 5, 7, 9, 11], hits=12)
    add(root, rows, "industry", "2026-11-18", "NH투자증권", "소부장 전망", 40, [2, 4, 6, 8], hits=10)
    add(root, rows, "industry", "2026-11-19", "하나증권", "DRAM 가격 상향", 31, [2, 4, 6, 8, 10, 12], hits=14)
    _txt(rows, "DRAM 가격 상향 \n반도체 및 소부장 Weekly I 2026.10.19")
    add(root, rows, "industry", "2026-11-17", "신한투자증권", "장비 업황", 30, [2, 4], hits=5)
    save(root, rows)
    s = sources.reading_split("X", "2026-12-07", "2026-11-05")
    assert s["industry"][2]["title"] == "장비 업황"

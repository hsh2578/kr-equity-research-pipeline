import json

import broker_views as bv


def put(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def test_check_and_table(tmp_path, monkeypatch):
    monkeypatch.setattr(bv, "DATA", tmp_path)
    b = tmp_path / "X"
    put(b / "meta.json", {"name": "테스트"})
    put(b / "tech.json", {"기준일": "2026-12-01"})
    put(tmp_path / "reports" / "테스트" / "index.json", [
        {"kind": "company", "broker": "KB증권", "date": "2026-08-01"},
        {"kind": "company", "broker": "KB증권", "date": "2026-10-13"},
        {"kind": "company", "broker": "NH투자증권", "date": "2026-10-12"},
        {"kind": "company", "broker": "현대차증권", "date": "2025-10-10"},   # 6개월 밖 → 필수 아님
        {"kind": "industry", "broker": "DS투자증권", "date": "2026-11-16"}])
    kb = {"증권사": "KB증권", "날짜": "2026-10-13", "의견": "매수", "목표가": 75000, "직전목표가": 80000, "직전날짜": "2026-08-01",
          "추정": {"2026E": {"매출": 51200, "영업이익": 980}}, "핵심논리": "광고 반등", "어조": "하향", "어조이유": "티빙 적자 지속", "근거": "p.1"}
    v = {"brokers": [kb], "공통": ["광고 바닥", "티빙 적자 축소"], "갈림": [{"쟁점": "피프스시즌", "입장": {"KB": "축소", "NH": "지속"}}]}
    put(b / "broker_views.json", v)
    probs = bv.check("X")
    assert probs == ["최근 6개월 리포트를 낸 NH({})가 빠졌다".format("2026-10-12")]
    nh = dict(kb, 증권사="NH투자증권", 날짜="2026-10-01", 어조="유지", 어조이유="")
    v["brokers"].append(nh)
    put(b / "broker_views.json", v)
    probs = bv.check("X")
    assert any("NH: 날짜" in p for p in probs) and any("빈 칸 어조이유" in p for p in probs)
    nh["날짜"] = "2026-11-16"  # 산업 리포트에 실린 더 새 의견은 날짜 검사를 통과한다
    put(b / "broker_views.json", v)
    assert not any("NH: 날짜" in p for p in bv.check("X"))
    md = bv.table("X")
    assert "-6.2%" in md and "중간값" in md and "피프스시즌" in md


def test_revisions_and_grid():
    v = {"brokers": [
        {"증권사": "KB", "날짜": "2026-10-13", "목표가": 75000, "직전목표가": 80000},
        {"증권사": "NH", "날짜": "2026-10-12", "목표가": 70000},                       # 직전 없음 → 신규
        {"증권사": "SK", "날짜": "2026-11-05", "목표가": 90000, "직전목표가": 90000},
        {"증권사": "DS", "날짜": "2026-11-10", "목표가": "없음", "직전목표가": 50000},     # 숫자 아님 → 제외
        {"증권사": "LS", "날짜": "2025-12-01", "목표가": 99000, "직전목표가": 50000}],   # 90일 밖
        "갈림": [{"쟁점": "티빙", "입장": {"KB": "2027 흑자", "NH": "2028"}}, {"쟁점": "광고", "입장": {"KB": "회복"}}]}
    assert bv.revisions(v, "2026-12-01") == {"상향": 0, "하향": 1, "유지": 1, "신규": 1}
    g = bv.issue_grid(v)
    assert g[0] == "| 증권사 | 티빙 | 광고 |" and "| NH | 2028 | 언급 없음 |" in g
    assert bv.issue_grid({"갈림": []}) == []


def test_no_coverage_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(bv, "DATA", tmp_path)
    put(tmp_path / "X" / "meta.json", {"name": "소형"})
    put(tmp_path / "X" / "tech.json", {"기준일": "2026-12-01"})
    assert bv.check("X") == []
    assert "증권사 리포트 없음" in bv.table("X")


def test_no_recent_reports_says_so_not_zero_changes(tmp_path, monkeypatch):
    """최근 3개월 리포트가 0편이면 '상향 0곳 · 하향 0곳…'(목표가가 안 바뀐 것처럼 읽힘) 대신 자료함에 없다고 쓴다(2026-12-08 덕산: 9·11월 리포트 수집 누락)."""
    monkeypatch.setattr(bv, "DATA", tmp_path)
    put(tmp_path / "X" / "tech.json", {"기준일": "2026-12-08"})
    put(tmp_path / "X" / "broker_views.json", {"brokers": [
        {"증권사": "KB", "날짜": "2026-07-01", "목표가": 75000, "직전목표가": 80000},
        {"증권사": "NH", "날짜": "2026-08-20", "목표가": 70000}]})
    md = bv.table("X")
    assert "상향 0곳" not in md
    assert "최근 3개월 자료함에 증권사 리포트 없음(가장 최근 2026-08-20)" in md

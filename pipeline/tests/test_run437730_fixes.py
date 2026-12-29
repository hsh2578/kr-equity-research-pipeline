"""삼현(437730, 2026-12-12) 실행에서 걸린 것 4건: 부문 비용표 머리글·주석, 날짜와 함께 쓴 종가, 추정 표 아래 주, W 출처 줄표."""
import json

import build_pdf as P
import citations
import facts_calc
import verify_numbers as vn
from test_irc_visuals import _base


# 1. {{table:segments_cost}}: 변동비율·주석은 그 종목 model_plan에서
def _mo():
    seg = lambda rev, v: {"rev": rev, "contrib": rev * (1 - v / 100), "fixed": 10, "da": 5, "op": rev * (1 - v / 100) - 15}  # noqa: E731
    return {"cost": {"var_pct": 72, "seg_annual": {"2027": {"segments": {"모빌리티": seg(800, 72), "로봇": seg(200, 75)},
                                                        "da_parts": {"모빌리티 기존 자산": 5, "로봇 기존 자산": 5}}}}}


def test_segments_cost_header_and_note_come_from_plan():
    plan = {"cost": {"var_pct": 72, "note": "공통 고정비는 모빌리티에 둔다"}, "segments": {"모빌리티": {}, "로봇": {"var_pct": 75}}}
    t = facts_calc.cost_tables(_mo(), plan)["segments_cost"]
    assert "변동비(72%)" not in t and "| 변동비 |" in t.splitlines()[0]      # 부문마다 다르면 머리글에 한 비율을 찍지 않는다
    assert "모빌리티 72%, 로봇 75%" in t
    assert "기존 테스트" not in t and "공통 고정비는 모빌리티에 둔다" in t     # 다른 종목 부문 이름 대신 계획 파일의 주
    assert t.splitlines()[-1].startswith("자료:")


def test_segments_cost_single_ratio_keeps_header():
    t = facts_calc.cost_tables(_mo(), {"cost": {"var_pct": 72}, "segments": {"모빌리티": {}, "로봇": {}}})["segments_cost"]
    assert "변동비(72%)" in t.splitlines()[0] and "기존 테스트" not in t


# 2. 날짜와 함께 쓴 종가는 prices.csv 그 날짜 종가와 맞으면 사실
def test_dated_close_matches_prices_csv(tmp_path, monkeypatch):
    monkeypatch.setattr(vn, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    (d / "meta.json").write_text(json.dumps({"name": "없는회사"}), encoding="utf-8")
    (d / "prices.csv").write_text("날짜,종가,거래량\n2025-11-09,11110,1\n2025-11-28,40300,1\n2026-11-09,34700,1\n2026-11-10,36150,1\n2026-11-11,43250,1\n",
                                  encoding="utf-8-sig")
    (d / "report.md").write_text("주가는 11월 9일 34,700원까지 밀렸다가 11일 43,250원으로 올랐다. 2025년 11월 28일 종가는 40,300원이었다.\n"
                                 "반면 11월 10일 99,990원은 틀린 값이다.\n"
                                 "11월 10일 36,150원 뒤 11월 9일 종가 36,150원으로 적은 문장.\n"   # 가까운 날짜(9일)의 종가가 아니다
                                 "2024년 11월 9일 34,700원은 가격 기록 밖이다.\n", encoding="utf-8")
    got = {}
    for r in vn.check("X"):
        got.setdefault(r["숫자"], r)   # 같은 숫자가 여러 번이면 첫 문장
    for n in ("34,700", "43,250", "40,300"):
        assert got[n]["판정"] == "사실" and "prices.csv" in got[n]["출처"], got[n]
    assert got["99,990"]["판정"] == "출처없음"          # 그 날짜 종가와 다르면 그대로 막는다
    rows = vn.check("X")
    assert [r["판정"] for r in rows if r["숫자"] == "36,150"] == ["사실", "출처없음"]   # 가장 가까운 날짜 하나와만 대조
    assert [r["판정"] for r in rows if r["숫자"] == "34,700"] == ["사실", "출처없음"]   # 연도를 쓰면 그 해만
    assert vn.main(["X"]) == 1


# 3. 추정 표 아래 주: estimate_plan.json의 선택 필드 forecast_note
NOTE = "추정 연도(F)의 BPS·PBR·ROE에는 전환으로 늘어난 자본 170.8억원이 반영되지 않았다."


def test_forecast_note_under_cover_and_ratios(tmp_path, monkeypatch):
    d = _base(tmp_path)
    monkeypatch.setattr(P, "DATA", tmp_path)
    N = json.loads((d / "numbers.json").read_text(encoding="utf-8"))
    cover = lambda: P.cover_html("X", {"name": "가나", "code": "000001"}, "가나 : 제목", ["하나"], "2026-12-07")  # noqa: E731
    before = cover(), facts_calc.irc_tables(d, N)
    assert "주:" not in before[0]
    (d / "estimate_plan.json").write_text(json.dumps({"forecast_note": NOTE}, ensure_ascii=False), encoding="utf-8")
    h, T = cover(), facts_calc.irc_tables(d, N)
    assert h.count(f"주: {NOTE}") == 1 and h.index("Forecast earnings") < h.index(NOTE)
    assert NOTE.rstrip(".") in T["ratios"].split("주:")[1] and T["ratios"].splitlines()[-1].startswith("자료:")
    assert {k: T[k] for k in ("is", "bs", "cf")} == {k: before[1][k] for k in ("is", "bs", "cf")}   # 다른 표는 그대로
    (d / "estimate_plan.json").write_text("{}", encoding="utf-8")                                    # 필드가 없으면 전과 같다
    assert (cover(), facts_calc.irc_tables(d, N)) == before


# 4. 출처 목록: W 노트 제목 '# W03 — 공시: …'의 줄표를 떼고 찍는다
def test_reader_list_w_source_has_no_leading_dash(tmp_path, monkeypatch):
    monkeypatch.setattr(citations, "DATA", tmp_path)
    monkeypatch.setattr(citations, "source_ids", lambda code: {})
    r = tmp_path / "X" / "research"
    r.mkdir(parents=True)
    (r / "W03.md").write_text("# W03 — 공시: 2공장 신축·전환사채 회차\n\n- x\n", encoding="utf-8")
    (r / "W11.md").write_text("# W11 - 회사 발표: 초도 양산 수주(2026-09-21)\n", encoding="utf-8")
    (r / "W12.md").write_text("# W12 Technoprobe IR — 시장 규모\n", encoding="utf-8")
    assert citations.reader_list("X", "가 [W03] 나 [W11] 다 [W12]", "가나") == [
        "공시: 2공장 신축·전환사채 회차", "회사 발표: 초도 양산 수주(2026-09-21)", "Technoprobe IR — 시장 규모"]


# 민감도 문장(증감 폭)은 추정 수준과 대조하지 않는다(2026-12-12 삼현 --finish: '영업이익이 23억원 줄어든다'를 op.2028F로 읽어 막음)
def test_body_vs_numbers_skips_deltas():
    import style_lint as S
    N = {"op.2028F": {"v": -178.8}}
    assert S.body_vs_numbers("단가가 42만원이면 2028년 영업이익이 23억원 줄어든다.", N) == []
    assert S.body_vs_numbers("2028년 영업이익은 약 8억원 감소한다.", N) == []
    assert S.body_vs_numbers("2028년 영업이익은 -150억원이다.", N)   # 수준이 틀리면 여전히 잡는다

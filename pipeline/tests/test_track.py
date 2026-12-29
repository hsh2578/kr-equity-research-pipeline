import json

import pandas as pd
import pytest

import track


def put(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def d(tmp_path, monkeypatch):
    monkeypatch.setattr(track, "DATA", tmp_path / "data")
    monkeypatch.setattr(track, "TRACK", tmp_path / "output" / "track.csv")
    b = tmp_path / "data" / "000001"
    put(b / "meta.json", {"name": "테스트"})
    put(b / "estimate_plan.json", {"years": ["2026", "2027"]})
    put(b / "estimates.json", {"기준일": "2026-12-01",
                               "시나리오": {"기본": {"매출": [100, 200], "영업이익": [10, 30]}}})
    put(b / "consensus.json", {"fiscal_year": "2026/12", "rows": {"매출액": {"now": "90.0"}, "영업이익": {"now": "12.0"}}})
    put(b / "annual.csv", "year,rev,op,ni\n2025,70,5,4\n")
    return b


def test_snapshot_idempotent(d):
    track.snapshot("000001")
    track.snapshot("000001")
    t = pd.read_csv(track.TRACK, dtype={"코드": str})
    assert len(t) == 4 and set(t["코드"]) == {"000001"} and set(t["종목"]) == {"테스트"}
    r = t[(t["연도"] == 2026) & (t["지표"] == "매출")].iloc[0]
    assert r["우리 기본"] == 100 and r["컨센서스"] == 90 and pd.isna(r["실제"])
    assert t[t["연도"] == 2027]["컨센서스"].isna().all()  # 컨센서스가 없는 해는 빈칸
    # 추정을 고쳐 같은 기준일로 다시 찍으면 덮어쓴다
    put(d / "estimates.json", {"기준일": "2026-12-01", "시나리오": {"기본": {"매출": [110, 200], "영업이익": [10, 30]}}})
    track.snapshot("000001")
    t = pd.read_csv(track.TRACK, dtype={"코드": str})
    assert len(t) == 4 and t[(t["연도"] == 2026) & (t["지표"] == "매출")]["우리 기본"].iloc[0] == 110
    # 기준일이 다르면 새 행
    put(d / "estimates.json", {"기준일": "2027-03-01", "시나리오": {"기본": {"매출": [110, 200], "영업이익": [10, 30]}}})
    track.snapshot("000001")
    assert len(pd.read_csv(track.TRACK)) == 8


def test_consensus_est_by_year(d):
    put(d / "consensus_est.json", {"revenue": {"2026/12(E)": 95.0, "2027/12(E)": 210.0},
                                   "operating_income": {"2027/12(E)": 33.0}})
    track.snapshot("000001")
    t = pd.read_csv(track.TRACK).set_index(["연도", "지표"])["컨센서스"]
    assert t[(2027, "매출")] == 210 and t[(2027, "영업이익")] == 33
    assert t[(2026, "매출")] == 95 and t[(2026, "영업이익")] == 12  # 없으면 consensus.json의 올해 값


def test_update_smape(d):
    track.snapshot("000001")
    put(d / "annual.csv", "year,rev,op,ni\n2025,70,5,4\n2026,80,10,8\n")
    t = track.update().set_index(["연도", "지표"])
    assert t.loc[(2026, "매출"), "실제"] == 80
    assert round(t.loc[(2026, "매출"), "우리 SMAPE"], 1) == 22.2       # 추정 100 · 실제 80
    assert round(t.loc[(2026, "매출"), "컨센서스 SMAPE"], 1) == 11.8   # 90 vs 80
    assert t.loc[(2026, "영업이익"), "우리 SMAPE"] == 0
    saved = pd.read_csv(track.TRACK)
    assert saved[saved["연도"] == 2026]["실제"].tolist() == [80, 10]  # 실제는 파일에도 남는다


def test_missing_actual_blank(d):
    track.snapshot("000001")
    t = track.update()
    assert t["실제"].isna().all() and t["우리 SMAPE"].isna().all() and t["컨센서스 SMAPE"].isna().all()


def test_update_without_file(d):
    assert track.update().empty

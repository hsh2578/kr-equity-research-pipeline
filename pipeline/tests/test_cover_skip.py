"""표지 Key Data에서 계획이 뺀 줄만 빠진다(2026-12-29 현대차: 우선주가 커서 보통주 시총 PBR 0.5배가 본문 0.7배와 어긋났다)."""
import json

from facts_calc import cover_skip


def test_cover_skip(tmp_path):
    assert cover_skip(tmp_path) == ()
    (tmp_path / "kpi_plan.json").write_text("{}", encoding="utf-8")
    assert cover_skip(tmp_path) == ()
    (tmp_path / "kpi_plan.json").write_text(json.dumps({"cover_skip": ["pbr@"]}), encoding="utf-8")
    assert cover_skip(tmp_path) == ("pbr@",)

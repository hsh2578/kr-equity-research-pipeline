"""핵심 주장표 관문(claims.py) — 근거 없는 주장, 검수 안 받은 주장, 고치지 않은 주장이 본문으로 넘어가지 않게."""
import json
from datetime import datetime

import pytest

import citations
import claims
import research

ROWS = """# 핵심 주장표
- C01 | 구조 | 02 | 막의 소재는 방식마다 다르다 | 근거: [W33-p42]
- C02 | 비교 | 03 | 올해 수요가 작년보다 많다 | 근거: [R03-p12-14] / 셈: 10 대 8
- C03 | 기준선 | 04 | 분기 240억원 아래면 판단을 바꾼다 | 근거: estimate_tables.md
- C04 | 원인 | 05 | 이익 감소의 가장 큰 이유는 A다 | 근거: n:op.2027F / 셈: A −120, B −40
- C05 | 비교 | 07 | 현재가는 추정보다 높은 이익을 반영한다 | 근거: n:op.2027F
"""


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(claims, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    (d / "numbers.json").write_text(json.dumps({"op.2027F": {"v": 1}}), encoding="utf-8")
    (d / "estimate_tables.md").write_text("x", encoding="utf-8")
    (d / "claims.md").write_text(ROWS, encoding="utf-8")
    (d / "research").mkdir()
    for w in ("W33", "W01"):
        (d / "research" / f"{w}.md").write_text("x", encoding="utf-8")
    (d / "tables").mkdir()
    (d / "tables" / "비용의 성격별 분류.csv").write_text("x", encoding="utf-8")
    (d / "source_ids.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(citations, "DATA", tmp_path)
    monkeypatch.setattr(claims, "source_ids", lambda code: {"R03": {"pages": 20, "label": "R03"}, "D10": {"label": "D10"}})
    return d


def test_good_table_passes_format(base):
    assert claims.check("X") == []


def test_bold_claim_id_is_not_skipped(base):
    (base / "claims.md").write_text(ROWS.replace("- C02 | 비교", "- **C02** | 느낌"), encoding="utf-8")
    assert any("종류 '느낌'" in x for x in claims.check("X"))


def test_missing_file_blocks(base):
    (base / "claims.md").unlink()
    assert "claims.md 없음" in claims.check("X")[0]


@pytest.mark.parametrize("old,new,msg", [
    ("근거: n:op.2027F / 셈: A −120, B −40", "근거: n:op.2028F", "'op.2028F' 키가 없다"),
    ("근거: estimate_tables.md", "근거: 없는표.md", "없는표.md"),
    ("근거: [W33-p42]", "근거: 업계 상식", "근거에 원문 쪽"),
    ("[R03-p12-14]", "[R99-p1]", "모르는 출처 ID [R99-p1]"),
    ("[R03-p12-14]", "[R03-p21]", "쪽 범위 밖"),
    ("- C02 | 비교", "- C02 | 느낌", "종류 '느낌'"),
    ("- C02 |", "- C01 |", "C01: 번호가 두 번"),
    ("- C05 | 비교 | 07 |", "- C05 | 비교 | 06 |", "07 Valuation 절의 주장이 하나도 없다"),
    (" | 근거: [R03-p12-14] / 셈: 10 대 8", "", "C02: 칸이 5개가 아니다"),
])
def test_format_problems(base, old, new, msg):
    assert old in ROWS
    (base / "claims.md").write_text(ROWS.replace(old, new), encoding="utf-8")
    assert any(msg in x for x in claims.check("X"))


@pytest.mark.parametrize("basis", ["tables/비용의 성격별 분류.csv, n:op.2027F", "`tables/비용의 성격별 분류.csv` / 셈: 3 대 2",
                                   "{{n:op.2027F}}", "(n:op.2027F); [W01]", "n:op.2027F."])
def test_usual_basis_forms_pass(base, basis):
    (base / "claims.md").write_text(ROWS.replace("근거: estimate_tables.md", "근거: " + basis), encoding="utf-8")
    assert claims.check("X") == []


def test_estimate_error_without_claim_must_be_handled(base):
    ok = "".join(f"- C0{i}: 맞음 — 확인\n" for i in range(1, 6))
    (base / "claims_check_b.md").write_text(ok + "- **E01:** 고침 — 다른 주주 몫이 빠졌다\n", encoding="utf-8")
    assert any("E01" in x for x in claims.check("X", ready=True))
    (base / "claims.md").write_text(ROWS + "\n## 처리\n- E01: 바로잡음 — 120억 차감\n", encoding="utf-8")
    assert claims.check("X", ready=True) == []


def test_writer_claim_after_done_section_is_checked(base):
    (base / "claims.md").write_text(ROWS + "\n## 처리\n- B01 | 원인 | 04 | 새 이유 | 근거: 업계 상식\n", encoding="utf-8")
    assert any(x.startswith("B01: 근거") for x in claims.check("X"))


def test_dropped_claim_leaves_table(base):
    (base / "claims.md").write_text(ROWS + "\n## 처리\n- C02: 버림 — 근거 없음\n", encoding="utf-8")
    (base / "claims_check_a.md").write_text("- C02: 고침 — 근거 없음\n", encoding="utf-8")
    assert any("C02: 버린 주장" in x for x in claims.check("X", ready=True))


def test_ready_needs_verdict_and_fix(base):
    assert any("주장표 검수 없음" in x for x in claims.check("X", ready=True))
    (base / "claims_check_a.md").write_text("- C01: 고침 — 한 방식에만 맞다\n- C02: 맞음 — p12 표\n- C03: 맞음 — 같은 식\n", encoding="utf-8")
    out = claims.check("X", ready=True)
    assert any("C04: 검수 판정이 없다" in x for x in out) and any("C01: 검수가 '고침'" in x for x in out)
    (base / "claims_check_b.md").write_text("- C04: 맞음 — 셈 확인\n- C05: 맞음 — 역산 표\n", encoding="utf-8")
    body = ROWS.replace("- C01 | 구조 | 02 | 막의 소재는 방식마다 다르다", "- C01 | 구조 | 02 | Mark III의 2차 막은 트리플렉스다")
    (base / "claims.md").write_text(body + "\n## 처리\n- C01: 바로잡음 — 방식을 밝혔다\n", encoding="utf-8")
    assert claims.check("X", ready=True) == []


def test_writer_added_claim_needs_basis_but_not_verdict(base):
    (base / "claims_check_a.md").write_text("".join(f"- C0{i}: 맞음 — 확인\n" for i in range(1, 6)), encoding="utf-8")
    (base / "claims.md").write_text(ROWS + "- B01 | 원인 | 04 | 쓰다가 찾은 이유 | 근거: [D10-p3]\n", encoding="utf-8")
    assert claims.check("X", ready=True) == []


def test_archive_moves_claims(tmp_path, monkeypatch):
    monkeypatch.setattr(research, "DATA", tmp_path)
    d = tmp_path / "X"
    d.mkdir()
    for n in ("claims.md", "claims_check_a.md"):
        (d / n).write_text("x", encoding="utf-8")
    assert {"claims.md", "claims_check_a.md"} <= set(research.archive_run("X", datetime(2026, 12, 19, 16, 0)))

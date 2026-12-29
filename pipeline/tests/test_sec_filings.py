import re

import pytest

from sec_filings import fetch, pick_sections

HTML = ("<p>III. 투자위험요소</p><p>IV. 인수인의 의견</p><p>II. 사업의 내용</p><p>III. 재무에 관한 사항</p>"
        "<p>III. 투자위험요소</p><p>" + "경쟁 심화 위험 " * 20 + "</p><p>IV. 인수인의 의견</p>"
        "<p>II. 사업의 내용</p><p>" + "시장 규모와 경쟁사 " * 20 + "</p><p>III. 재무에 관한 사항</p>")


def test_pick_sections_skips_toc():
    risk, biz = pick_sections(HTML)
    assert "경쟁 심화 위험" in risk and "인수인" not in risk
    assert "경쟁사" in biz and "재무에 관한" not in biz


@pytest.mark.live
def test_fetch_437730(tmp_path, monkeypatch):
    """실제 DART 호출(공시 목록) — 기본 실행에서 건너뛴다. 결과는 tmp에 쓴다(data/437730/sec를 덮어쓰지 않게)."""
    import shutil
    from pathlib import Path
    import sec_filings
    real = Path(sec_filings.__file__).resolve().parent / "data" / "437730"
    (tmp_path / "437730").mkdir()
    shutil.copy2(real / "meta.json", tmp_path / "437730" / "meta.json")
    if (real / "sec_cache").exists():
        shutil.copytree(real / "sec_cache", tmp_path / "437730" / "sec_cache")
    monkeypatch.setattr(sec_filings, "DATA", tmp_path)
    rows = fetch("437730", "2026-12-01")
    assert rows and all("채무" not in r["title"] for r in rows)
    assert any("2023-08" <= r["date"][:7] <= "2024-03" for r in rows)
    big = max(rows, key=lambda r: r["risk_len"])
    md = open(big["file"], encoding="utf-8").read()
    risk = md.split("## 투자위험요소")[1].split("## 사업의 내용")[0]
    prose = [p for p in risk.split("\n\n") if p.strip() and not p.lstrip().startswith("|")]
    assert sum(map(len, prose)) >= 5000
    assert not any(len(p) == 300 for p in prose)  # 문단이 300자에서 잘리지 않음


def test_heading_after_nbsp_cell_and_at_start():
    html = "<TD>&nbsp;II. 사업의 내용</TD>" + "내용 " * 30 + "<TD>&nbsp;III. 재무에 관한 사항</TD>"
    assert "내용 내용" in pick_sections(html)[1]
    assert pick_sections("II. 사업의 내용 " + "가 " * 30 + "<p>III. 재무에 관한 사항")[1].startswith("II.")


def test_fund_section_extracted():
    from sec_filings import FUND, _longest
    html = "<p>Ⅴ. 자금의 사용목적</p>" + "신축건물 2026년 3분기 착공 " * 10 + "<p>Ⅵ. 그 밖에 투자자보호를 위하여 필요한 사항</p>"
    assert "착공" in _longest(html, *FUND)


def test_pick_sections_variants_and_dangling_ref():
    risk, biz = pick_sections("<p>Ⅲ. 투자위험요소</p>" + "위험 " * 30 + "<p>Ⅳ. 인수인의 의견</p>"
                              "<p>2. 사업의 내용 참조</p>" + "꼬리 " * 500)
    assert "위험 위험" in risk and biz == ""  # 끝 제목 없는 참조는 버려 꼬리 전체를 먹지 않는다

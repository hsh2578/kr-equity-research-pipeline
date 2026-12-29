import issue_cards as ic
from research import MARK_AN, MARK_IND, direct_ids


def test_direct_read_split(tmp_path, monkeypatch):
    """직접 정독 표시 자료는 RA 관문(unread)에서 빠지고, 그 사람의 카드 파일에 ID가 없으면 direct_unread가 잡는다(2026-12-08 덕산네오룩스)."""
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    rt = (f"### A. 핵심\n- [R01] IR협의회 · {MARK_AN}\n- [R02] 심층 · [주제] · {MARK_AN}\n"
          f"- [R03] 산업 · 쪽 이미지 R03:1-9 · {MARK_IND}\n- [R04] 증권사\n### B. 훑기\n- [R09] x · {MARK_AN}\n")
    (tmp_path / "X" / "reading_tasks.md").write_text(rt, encoding="utf-8")
    assert direct_ids(rt) == {"R01": MARK_AN, "R02": MARK_AN, "R03": MARK_IND}
    assert ic.unread("X") == ["R04"]
    (d / "cards_analyst.md").write_text("### [K1] a\n- 사실 [R01-p2]\n", encoding="utf-8")
    assert ic.direct_unread("X", [MARK_AN]) == ["R02(cards_analyst.md)"]
    assert ic.direct_unread("X") == ["R02(cards_analyst.md)", "R03(cards_industry_R03.md)"]   # 산업은 편마다 한 파일(3차 감사)

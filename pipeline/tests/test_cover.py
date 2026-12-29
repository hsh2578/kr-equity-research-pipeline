"""4단계 Word 표지: 제목 → ■ 체크포인트 → Key Data(numbers.json) → 쪽 넘김 → 첫 절."""
import json

import build_docx as B


def test_cover(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "DATA", tmp_path)
    monkeypatch.setattr(B, "OUT", tmp_path / "out")
    d = tmp_path / "X"
    d.mkdir()
    (d / "meta.json").write_text(json.dumps({"name": "가나", "code": "000001"}), encoding="utf-8")
    (d / "numbers.json").write_text(json.dumps({"price@2026-12-01": {"v": 12345, "unit": "원"},
                                                "pbr.band_pct@2026-12-01": {"v": 30.8, "unit": "%"}}), encoding="utf-8")
    (d / "report.md").write_text("# 가나 : 제목\n\n■ 하나\n■ 둘\n■ 셋\n\n## 기업개요\n\n본문.\n", encoding="utf-8")
    f = B.build("X")
    from docx import Document
    doc = Document(f)
    txt = [p.text for p in doc.paragraphs]
    assert txt.index("■ 셋") < next(i for i, t in enumerate(txt) if t.startswith("Key Data")) < txt.index("기업개요")
    cells = [c.text for t in doc.tables for r in t.rows for c in r.cells]
    assert "12,345" in cells and "30.8" in cells
    brk = [i for i, p in enumerate(doc.paragraphs) if 'w:br w:type="page"' in p._p.xml]
    assert brk and brk[0] < txt.index("기업개요")

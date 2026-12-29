import notes_digest as nd

HTML = ("<p>3. 연결재무제표 주석</p><p>1. 일반사항 (연결)</p><p>1.2 주요 종속기업의 요약 재무정보</p>"
        "<table><tr><td>티빙</td><td>100</td></tr></table><p>2. 재고자산 (연결)</p><p>재고 설명</p>"
        "<p>3. 차입금 및 사채 (연결)</p><table><tr><td>사채</td><td>500</td></tr></table>"
        "<p>4. 사업부문별 정보 (연결)</p><p>커머스 이익</p>" + "<p>채움</p>" * 60 +
        "<p>4. 재무제표</p><p>5. 차입금</p><p>별도 내용</p><p>최대주주 및 특수관계인의 주식소유 현황</p><p>CJ 40%</p>")


def test_digest_picks_notes_and_holders(tmp_path, monkeypatch):
    monkeypatch.setattr(nd, "DATA", tmp_path)
    (tmp_path / "X" / "doc_cache").mkdir(parents=True)
    (tmp_path / "X" / "doc_cache" / "20261116000001.html").write_text(HTML, encoding="utf-8")
    f, n, _ = nd.digest("X")
    t = f.read_text(encoding="utf-8")
    assert "## 3. 차입금 및 사채 (연결)" in t and "사채 | 500" in t and "## 4. 사업부문별 정보 (연결)" in t
    assert "티빙 | 100" in t and "재고 설명" not in t and "별도 내용" not in t   # 연결 주석만, 원하는 주석만
    assert "CJ 40%" in t

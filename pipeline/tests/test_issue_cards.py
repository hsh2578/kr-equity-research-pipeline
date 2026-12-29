import issue_cards as ic


def test_merge_by_issue(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "DATA", tmp_path)
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "cards_a.md").write_text("\n".join([
        "# t", "## K1 TV광고", "### [K1] a", "- 사실: 1 [I04-p5]", "- 사실: 2", "- 의미: x",
        "### [K2] 잘못된 절", "- 사실 [R115-p9]",
        "## K2 티빙", "### [K2] b", "- 사실 [R115-p2]", "### 메모", "잡담",
        "## K10 신사업", "### [K10] z", "- 사실 [news 한경 2026-11-03]",
        "### 버린 쪽", "I01-p1, I01-p2"]), encoding="utf-8")
    (d / "cards_b.md").write_text("\n".join(["## K1 TV", "### [K1] c", "- 사실 [R112-p1]", "버린 쪽: I02-p1"]), encoding="utf-8")
    f, stats, warns = ic.merge("X")
    assert stats == {"K1": (2, 1), "K2": (2, 0), "K10": (1, 0)}
    assert len(warns) == 1 and "K2" in warns[0]
    text = f.read_text(encoding="utf-8")
    assert "I01-p1" not in text and "I02-p1" not in text and "잡담" not in text
    assert text.index("[K1] a") < text.index("[K1] c") < text.index("[K2] b") < text.index("[K10] z")


def test_unread_and_final_date_table(tmp_path, monkeypatch):
    """정독 목록 A에 있는데 카드에 ID가 없으면 잡는다('[제외: ID]'면 통과), --final은 issue_map.md 맨 위에 발간일 표를 갈아 끼운다."""
    monkeypatch.setattr(ic, "DATA", tmp_path)
    ids = {"R01": {"label": "KB증권 2026-11-01 「a」"}, "R02": {"label": "NH 2026-10-01 「b」"},
           "R03": {"label": "DS 2026-09-01 「c」"}, "I01": {"label": "IR 2026-11-10", "file": "C:/x/IR/q3.pdf"}}
    monkeypatch.setattr(ic, "source_ids", lambda code: ids)
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (tmp_path / "X" / "reading_tasks.md").write_text(
        "### A. 핵심\n- 2026-11-10 IR — C:/x/IR/q3.pdf\n- [R01] KB\n- [R02] NH\n- [R03] DS\n### B. 훑기\n- [R09] x\n", encoding="utf-8")
    (d / "cards_a.md").write_text("### [K1] a\n- 사실 [R01-p2]\n[제외: R03 다른 회사 장뿐]\n", encoding="utf-8")
    assert ic.unread("X") == ["I01", "R02"]
    (d / "issue_map.md").write_text("## 출처별 발간일 (옛)\n\n- R09 옛\n\n## K1\n- 사실 [R02-p1] [R01-p3]\n", encoding="utf-8")
    t = ic.final("X").read_text(encoding="utf-8")
    assert t.startswith("## 출처별 발간일") and "R09" not in t and t.index("R01 KB") < t.index("R02 NH") and t.count("## 출처별 발간일") == 1


def test_final_without_edits_uses_raw(tmp_path, monkeypatch):
    """편집자가 없어졌다 — edit_*.md도 issue_map.md도 없으면 --final은 issue_map_raw.md를 그대로 issue_map.md로 쓴다."""
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {"R01": {"label": "KB증권 2026-11-01 「a」"}})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "cards_a.md").write_text("## K1 a\n### [K1] a\n- 사실: 1 [R01-p2]\n", encoding="utf-8")
    raw, _, _ = ic.merge("X")
    t = ic.final("X").read_text(encoding="utf-8")
    assert t.startswith("# 쟁점별 카드 모음") and "### [K1] a" in t and t.count("## 출처별 발간일") == 1
    assert raw.exists()


def test_direct_read_sections_not_cards(tmp_path, monkeypatch):
    """card_format.md '직접 정독 카드 파일의 추가 절' — '증권사 주장 vs 회사 자료' 표·'깔때기 재료'·'용어 풀이'는 카드가 아니다:
    앞 카드에 붙지 않고, 카드 수·출처 없는 줄 수에 들어가지 않는다."""
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "cards_analyst.md").write_text("\n".join([
        "## K1 증설", "### [K1] 신공장", "- 사실: 2027 착공 [I02-p9]",
        "## 증권사 주장 vs 회사 자료", "| 주제 | 증권사 주장(출처) | 회사 자료 — 공시·IR(출처) | 판정 |", "|---|---|---|---|",
        "| 증설 | 신한 2H 가동 [R03-p4] | IR 1H 착공 [I02-p9] | 다름 |", "- 메모: 출처 없음"]), encoding="utf-8")
    (d / "cards_industry.md").write_text("\n".join([
        "## 산업 재료", "### [산업] 패널 출하", "- 시장 숫자: 9.5억장 [R03-p12]",
        "## 깔때기 재료", "### OLED 소재", "- ① 큰 시장: 9.5억장", "- 빈 재료: 라인 일정 — 고객사 IR",
        "## 쓸 그림", "- 그림: [R03-p12] 출하 막대",
        "## 용어 풀이", "- 호스트: 도펀트를 감싸 전하를 옮기는 바탕 물질"]), encoding="utf-8")
    f, stats, warns = ic.merge("X")
    assert stats == {"K1": (1, 0), "산업": (1, 0)} and not warns
    t = f.read_text(encoding="utf-8")
    assert "신한 2H 가동" not in t and "빈 재료" not in t and "호스트" not in t and "메모" not in t


def test_industry_and_driver_bundles(tmp_path, monkeypatch):
    """쟁점(K)과 별도로 '[산업]'(산업 재료)·'[동력]'(성장 동력 후보) 카드는 issue_map_raw의 따로 된 절로 모이고(K 뒤),
    --final은 edit_K*.md 뒤에 edit_산업동력.md를 붙인다."""
    monkeypatch.setattr(ic, "DATA", tmp_path)
    monkeypatch.setattr(ic, "source_ids", lambda code: {})
    d = tmp_path / "X" / "deep"
    d.mkdir(parents=True)
    (d / "cards_a.md").write_text("\n".join([
        "## K2 고객", "### [K2] a", "- 사실: 1 [R01-p2]",
        "## 산업 재료", "### [산업] 폴더블 출하", "- 시장 숫자: 2027F 4천만대 (원 출처: Omdia 2025-10) [R01-p5]", "- 시장 숫자: 출처 없음",
        "## 성장 동력 후보", "### [동력] 신규 고객", "- 증거: [고객 선정] B사 [W01]"]), encoding="utf-8")
    f, stats, warns = ic.merge("X")
    assert stats == {"K2": (1, 0), "산업": (1, 1), "동력": (1, 0)} and not warns
    t = f.read_text(encoding="utf-8")
    assert t.index("## K2") < t.index("## 산업 재료 (카드 1장)") < t.index("## 성장 동력 후보 (카드 1장)")
    (d / "edit_산업동력.md").write_text("## 산업 재료\n### [산업] x\n", encoding="utf-8")
    (d / "edit_K10.md").write_text("## K10\n", encoding="utf-8")
    (d / "edit_K2.md").write_text("## K2\n", encoding="utf-8")
    t = ic.final("X").read_text(encoding="utf-8")
    assert t.index("## K2") < t.index("## K10") < t.index("## 산업 재료")

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import thesis_check  # noqa: E402

BODY = "이 절은 최소 사십 자를 넘기기 위해 충분히 길게 쓴 본문 문장이며 숫자 100도 들어 있다. " * 2
TITLES = ["돈 버는 방식", "가치 변수", "시장 쟁점", "우리 판단", "모르는 것"]


def _thesis(skip=None, short=None, issue="4분기 이연 회수 규모에서 갈린다"):
    out = ["메모 제목", ""]
    for t in TITLES:
        if t == skip:
            continue
        body = "짧다" if t == short else (issue + " " + BODY if t == "시장 쟁점" else BODY)
        out += [f"## {t} — 요약", body, ""]
        if t == "돈 버는 방식":
            out += ["- 수요 단위: 매출 = 고객 출하량 × 대당 탑재량 × 회사 점유", "- 산업 유형: 시장 확장형 — 신시장 성장", ""]
    out += ["## 투자포인트 후보", "| 후보 | 출처 | 판정 |", "|---|---|---|",
            "| 신제품 물량 증가 | I01 | 선정 |", "| 신규 고객 진입 | D01 | 선정 |", "| 가격 인상 | R01 | 탈락 |", ""]
    for p in ("신제품 물량 증가", "신규 고객 진입"):
        out += ["## 투자포인트", "- 재평가 변수: 신제품 비중 — 피어 대비 할인의 원인", ""] if p.startswith("신제품") else []
        out += [f"### {p}", "- 유형: 수주형", "- 동력: 제품 A가 고객 B에 들어간다", "- 원리: 기존 방식 한계를 A가 푼다",
                "- 증거: [계약] 공급계약 100억원 공시 [D01]", "- 단계: 양산 공급 → 2027 2Q 반복 발주", "- 손익 연결: 2027F 매출 +10%",
                "- 확인 시점: 4분기 실적", "- 추정 반영: 반영", "- 그림: 수주 내역 표", ""]
    out += ["## 반박 반영", *[f"- 반론 {i} — 받아들임. 이유" for i in range(1, 6)], ""]
    return "\n".join(out)


def _challenge(n=3, nums=True, irs=3):
    out = ["# 반박 위원 의견", ""]
    for i in range(n):
        out += [f"### 반론 {i + 1} : 제목", "- 근거 " + ("매출 100억원이 틀렸다" if nums else "숫자 없는 주장"), ""]
    out += ["## IR 질문", ""] + [f"{i + 1}. 질문 {i + 1}은 무엇인가?" for i in range(irs)]
    return "\n".join(out)


REPORT = "# 본문\n\n내용\n\n# 부록\n\n## 확인이 필요한 질문 : IR에 물을 것\n\n1. 첫째 질문\n2. 둘째 질문\n"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(thesis_check, "DATA", tmp_path)
    d = tmp_path / "111111"
    d.mkdir()

    def put(thesis=None, challenge=None, report=None, views=None):
        for name, txt in (("thesis.md", thesis if thesis is not None else _thesis()),
                          ("challenge.md", challenge if challenge is not None else _challenge()),
                          ("report.md", report if report is not None else REPORT)):
            if txt is not False:
                (d / name).write_text(txt, encoding="utf-8")
        if views is not None:
            (d / "broker_views.json").write_text(json.dumps(views, ensure_ascii=False), encoding="utf-8")
        return thesis_check.check("111111")
    return put


def test_all_pass(setup):
    assert setup(views={"갈림": [{"쟁점": "4분기 이연 물량이 얼마나"}]}) == []


def test_missing_files(setup):
    assert len(setup(thesis=False, challenge=False, report=False)) == 3


def test_thesis_section_missing_and_short(setup):
    assert any("가치 변수" in p for p in setup(thesis=_thesis(skip="가치 변수")))
    assert setup(thesis=_thesis(short="우리 판단")) == []          # 40자 미만은 경고(2026-12-08)
    assert any("우리 판단" in p for p in thesis_check.warnings("111111"))


def test_challenge_count_and_numbers(setup):
    assert any("반론" in p for p in setup(challenge=_challenge(n=2)))
    assert any("반론" in p for p in setup(challenge=_challenge(n=6)))
    assert any("숫자" in p for p in setup(challenge=_challenge(nums=False)))
    assert setup(challenge=_challenge(n=5)) == []


def test_ir_questions_count(setup):
    assert any("IR 질문" in p for p in setup(challenge=_challenge(irs=2)))
    assert any("IR 질문" in p for p in setup(challenge=_challenge(irs=11)))
    assert setup(challenge=_challenge(irs=10)) == []


def test_appendix_questions(setup):
    assert any("확인이 필요한 질문" in p for p in setup(report="# 본문\n\n# 부록\n\n## 다른 절\n"))
    assert any("번호 목록" in p for p in setup(report="# 부록\n\n## 확인이 필요한 질문\n\n문장뿐\n"))
    # 부록 밖에 있는 질문 절은 인정하지 않는다
    assert any("확인이 필요한 질문" in p for p in setup(report="## 확인이 필요한 질문\n1. a\n\n# 부록\n"))


def test_issue_link_to_broker_views(setup):
    views = {"갈림": [{"쟁점": "배당 정책 변화 여부"}]}
    assert setup(views=views) == [] and any("갈림" in p for p in thesis_check.warnings("111111"))   # 연결은 경고(2026-12-08)
    assert setup(views={"갈림": [{"쟁점": "4분기 이연 물량"}, {"쟁점": "배당 정책"}]}) == []


def test_issue_link_skipped_when_thin(setup, tmp_path):
    assert setup() == []  # broker_views.json 없음
    assert setup(views={"갈림": []}) == []
    assert setup(views={}) == []

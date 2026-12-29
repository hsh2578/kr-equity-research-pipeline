import thesis_check as tc

GOOD = """## 투자포인트 후보
| 후보 | 출처 | 유형 | 수요 단위 항 | 12~24개월 이익 기여 | 증거 강도 | 판정 |
|---|---|---|---|---|---|---|
| Black PDL 적용 확대 | I21, R97 | 기술 채택형 | 패널당 품목 수 | 영업이익 +60억 | 회사 계획 | 선정 |
| PSPI 반도체 진입 | I21 | 옵션형 | 신규 고객 | 0(2027 이후) | 평가 중 | 선정 |
| 중저가 OLED 회복 | R97 | 믹스·마진형 | 패널 수 | +10억 | 시장 기대 | 탈락(증거 약함) |
## 투자포인트
- 재평가 변수: Black PDL 고마진 제품 비중 — 소재 피어 대비 PER 할인의 원인
### 아이폰 COE 확대에 따른 Black PDL 물량 증가
- 유형: 기술 채택형
- 동력: 편광판을 없앤 COE 패널에 Black PDL이 들어가 고객 패널 1장당 소재가 는다 [R97-p12]
- 원리: 편광판이 빛 50% 이상 차단 → COE로 편광판 제거 → 내부 반사를 막을 검은 PDL 필요
- 증거: [회사 계획] 2026년 적용 패널 약 3배 [I21-p4]
- 단계: 폴더블 양산 공급 → 2026 2H 바형 첫 적용
- 손익 연결: 매출 2027F 자체 추정 +12%, 고마진 제품 비중 상승으로 GPM +2%p
- 확인 시점: 2027년 1분기 실적(신제품 채택 물량)
- 추정 반영: 반영
- 그림: COE 구조도 + 고객 제품 로드맵 표(모델 × 연도)
### PSPI로 반도체 소재 진입
- 유형: 옵션형
- 동력: 반도체 후공정 절연막 PSPI 양산 승인 [I21-p8]
- 원리: 감광성 PI라 PR 공정 없이 패턴 — 일본 3사 90% 이상
- 증거: [평가 중] NAND향 퀄 진행 [I21-p8]
- 단계: 고객 퀄 → 2027 1H 통과 목표
- 손익 연결: 2028F 신규 매출 자체 추정 100억원(추정 미반영, 채택 시)
- 확인 시점: 2027년 하반기 고객 승인 공시
- 추정 반영: 미반영
- 그림: PSPI 공정 단계도
"""


def test_points_ok():
    assert tc.points(GOOD) == []


def test_points_missing_section():
    assert tc.points("## 돈 버는 방식\n본문")[0].startswith("thesis.md: '## 투자포인트'")


def test_points_need_fields_and_growth():
    bad = GOOD.replace("- 손익 연결: 매출 2027F 자체 추정 +12%, 고마진 제품 비중 상승으로 GPM +2%p\n", "")
    assert any("손익 연결" in p for p in tc.points(bad))
    neg = GOOD.replace("아이폰 COE 확대에 따른 Black PDL 물량 증가", "단가 인하가 가를 이익률")
    assert any("하락·제약형" in p for p in tc.points(neg))
    one = GOOD.split("### PSPI")[0]
    import style_lint
    assert any("2~3개" in p for p in style_lint.point_count(one))   # 개수는 style_lint 한 곳(2026-12-08)


def test_points_candidates_and_evidence():
    nocand = GOOD.split("## 투자포인트\n", 1)[1]
    nocand = "## 투자포인트\n" + nocand
    assert any("투자포인트 후보" in p for p in tc.points(nocand))
    weak = GOOD.replace("[회사 계획] 2026년", "[시장 기대] 2026년")
    assert any("[시장 기대]뿐" in p for p in tc.points(weak))
    notag = GOOD.replace("[회사 계획] 2026년", "2026년")
    assert any("강도 표시" in p for p in tc.points(notag))


def test_points_type_rules():
    nofig = GOOD.replace("COE 구조도 + 고객 제품 로드맵 표(모델 × 연도)", "COE 구조도")
    assert any("기술 채택형 필수 그림" in p for p in tc.points(nofig))
    opt = GOOD.replace("- 추정 반영: 미반영", "- 추정 반영: 반영")
    assert any("옵션형은 추정에 넣지 않는다" in p for p in tc.points(opt))
    cheap = GOOD.replace("- 유형: 옵션형", "- 유형: 저평가")
    assert any("저평가는 단독 포인트" in p for p in tc.points(cheap))
    noyear = GOOD.replace("매출 2027F 자체 추정 +12%, 고마진 제품 비중 상승으로 GPM +2%p", "매출 +12%")
    assert any("어느 해 어느 지표" in p for p in tc.points(noyear))
    nostage = GOOD.replace("폴더블 양산 공급 → 2026 2H 바형 첫 적용", "양산 중")
    assert any("현재 단계" in p for p in tc.points(nostage))


def test_points_shareholder_return_needs_policy():
    ret = GOOD.replace("- 유형: 옵션형", "- 유형: 주주환원형").replace("PSPI 공정 단계도", "자사주 지분율 추이").replace(
        "- 추정 반영: 미반영", "- 추정 반영: 일부")
    assert any("정책 근거" in p for p in tc.points(ret))
    ok = ret.replace("- 그림: 자사주 지분율 추이", "- 그림: 자사주 지분율 추이\n- 정책 근거: 신탁 6회 누적 450억원, 순현금 213억원, 소각기한 2027년")
    assert not any("정책 근거" in p for p in tc.points(ok))


def test_demand_unit_and_industry_kind():
    good = "## 돈 버는 방식\n- 수요 단위: 매출 = 고객 팹 투자 × 적용 공정 수 × 회사 점유\n- 산업 유형: 채택 변수형 — 독점 니치\n"
    assert tc.demand(good) == []
    out = tc.demand("## 돈 버는 방식\n부품을 판다. 고객은 셀 메이커다.\n")
    assert any("수요 단위" in p for p in out) and any("산업 유형" in p for p in out)
    assert any("산업 유형" in p for p in tc.demand(good.replace("채택 변수형", "성장형")))
    assert tc.demand(good.replace("채택 변수형", "시장 확장형(방산 소절) + 공급 제약형(소재 소절)")) == []


def test_demand_per_segment():
    seg = ("## 돈 버는 방식\n- 수요 단위(음악): 매출 = 활동 아티스트 수 × 공연 회차 × 티켓가\n"
           "- 수요 단위(커머스): 매출 = 취급고 × 수수료율\n- 산업 유형: 통계 대체형 — 협회 통계\n")
    assert tc.demand(seg) == []
    assert any("수요 단위" in p for p in tc.demand(seg.replace("취급고 × 수수료율", "취급고")))


def test_rerating_variable_or_multiple_path():
    assert any("재평가 변수" in p for p in tc.points(GOOD.replace("- 재평가 변수: Black PDL 고마진 제품 비중 — 소재 피어 대비 PER 할인의 원인\n", "")))
    mult = GOOD.replace("- 재평가 변수: Black PDL 고마진 제품 비중 — 소재 피어 대비 PER 할인의 원인\n", "").replace(
        "- 유형: 옵션형", "- 유형: 옵션형\n- 경로: 멀티플\n- 할인 폭: PBR 1.0배 vs 피어 2.2배")
    assert tc.points(mult) == []
    assert any("할인 폭" in p for p in tc.points(mult.replace("- 할인 폭: PBR 1.0배 vs 피어 2.2배\n", "")))
    assert any("멀티플 경로" in p for p in tc.points(mult.replace("- 추정 반영: 미반영", "- 추정 반영: 반영")))


def test_turnaround_for_loss_maker():
    assert tc.turnaround(GOOD, loss=False) == []
    assert any("흑자전환" in p for p in tc.turnaround(GOOD, loss=True))
    ok = GOOD.replace("영업이익 +60억", "흑자전환까지 개선 폭 120억 중 50%")
    assert tc.turnaround(ok, loss=True) == []


def test_loss_from_quarterly(tmp_path):
    assert tc._loss(tmp_path) is False
    (tmp_path / "quarterly.csv").write_text("﻿q,op,op_ttm\n2026Q2,-20,-75\n2026Q3,5,\n", encoding="utf-8")
    assert tc._loss(tmp_path) is True   # op_ttm 빈칸이면 최근 4개 분기 op 합

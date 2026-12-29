---
name: stock-research-report
description: 국내 상장사 한 종목의 한국IR협의회 수준 기업분석 리포트(PDF·Word)를 무료 공개 자료로 처음부터 끝까지 만든다. "OO 리포트 만들어줘", "OO 종목 리서치해줘", "OO 기업분석 리포트", "OO 분석 보고서 써줘", "OO 리서치 파이프라인 돌려줘", 종목명이나 6자리 코드와 함께 리포트·리서치·기업분석을 요청하면 이 스킬을 쓴다. 엑셀 밸류 모델이 중심인 요청은 stock-deep-analysis, 주간 리포트 추천은 weekly-stock-report 몫이다.
---

# 종목 리서치 리포트 (파이프라인)

목표: 어떤 종목이든 **한국IR협의회 기업분석 리포트와 같은 말투·양식**에 분석 깊이는 IR협의회 이상인 리포트를, 무료·합법 자료로, 수집 포함 약 100분에 만든다(실측 2회: 삼현 104분·SNT모티브 101분 — 구간별 실측은 collect.md 0b).
관점: 공개된 IR협의회 리포트를 양식 기준으로 삼고, 증권사 리포트를 **핵심 재료**로 더 쓸 수 있다 — 증권사가 1차 자료를 분석해 찾은 성장 동력·산업 숫자·쟁점을 흡수하고 원문으로 확인해 더 깊게 쓴다. 증권사가 이미 한 분석은 다시 하지 않는다(시간을 줄이는 지름길). 1차 자료는 확인·최신화를 맡는다. **읽은 사람이 쓴다** — 쓰는 사람은 주 애널리스트 한 명이고 핵심 원문을 직접 읽는다.
작업 폴더 `pipeline`(이하 H). 종목 데이터 `H/data/{코드}/`, 결과 `H/output/{회사}/`.

| 용어 | 뜻 |
|---|---|
| 주 애널리스트 | hg-analyst 한 실행 — 핵심 원문 직접 정독 → 논지·피치·계획·본문 전 절(산업현황 포함)을 쓰는 유일한 작성자 |
| 산업 자료 담당 | hg-industry — 산업 리포트 편마다 한 실행(병렬) 직접 정독 → deep/cards_industry_{R-ID}.md. 섹터 노트는 9단계에 따로 1명. 본문을 쓰지 않는다 |
| 조사 RA · 정독 RA | hg-researcher(1차 자료 확인) · hg-reader(직접 정독 몫 밖의 자료 카드와 훑기, 0~N명) |
| 센터장 | hg-chief(결재 — 피치 심사 → chief_pitch.md, 원고 리뷰 → chief_review.md). 반박 위원(숫자 공격)·검수(사실)와 다르다 |
| 섹터 노트 | `H/sectors/{섹터}.md` — 같은 섹터 종목이 다시 쓰는 산업 지도(reading.md 3e) |
| 검수 / 검사 / 관문 | 검수 = hg-factcheck의 사실 검증, 검사 = 코드 검사, 관문 = 통과해야 다음 단계 |
| 정독 목록 · 보충 | reading_tasks.md · 남은 빈 곳 보충(issue_map.md '## 보충') |

**이 문서의 체크리스트가 진행 순서·인원·관문의 유일한 원본이다.** 에이전트 정의(`~/.claude/agents/hg-*.md`), 참고서(`references/`), 코드가 출력하는 정독 목록이 이와 다르면 이 체크리스트를 따르고 다른 쪽을 고친다. 역할 색인은 `H/roles.md`.

## 지키는 것 (모든 종목)
- 답변·보고는 한국어. 매수·매도 의견은 쓰지 않는다. 목표주가는 자체 추정에 방법 2~3개를 적용한 비중 평균으로 첫 페이지에 싣는다(estimate.md 5절 '목표주가').
- 로그인·유료·봇 차단 우회, 새 API 키 발급 금지(`.env` + env_loader). 종목별 스크립트 금지 — 종목 입력은 `data/{코드}/*.json` 계획 파일만.
- 숫자: 우리 숫자는 `numbers.json` 하나에서(`{{n:키}}`·`{{table:이름}}`), 증권사·회사 숫자는 누구의·언제 것인지 밝힌다. 자체 추정은 확정형으로 쓰지 않는다. 표기는 앞 4절(요약·기업개요·산업현황·투자포인트)은 말투로, 실적 이하 절은 '(증권사, 날짜)'·'(자체 추정)' 꼬리표로 — 원본 writing_rules 3·6·7절.
- 출처 신뢰 순서의 원본은 `H/card_format.md` '확실성'(공시 > 회사 발표 > 증권사·IR협의회 탐방 > 기자 해석 > 익명).
- 메인 세션은 지휘만 한다. 에이전트에게 이 체크리스트에 없는 즉석 지시를 더했다면, 끝나기 전에 그 지시를 이 문서나 에이전트 정의로 옮긴다(옮기지 않으면 다음 종목에 없다).
- 파일 저장·편집은 Write/Edit 먼저, 안 되면 PowerShell(Set-Content -Encoding utf8)·Python. 셸 heredoc 금지(본문 heredoc 수정은 훅이 막는다). 줄바꿈(CRLF)·BOM 유지.
- 지원 안 함: 금융업(은행·보험·증권), 리츠·스팩·ETF, 외국 기업, 거래정지, 12월 결산이 아닌 회사(분기 이름이 어긋난다) — 시작 전에 말한다. 원하면 공시·증권사 리포트 요약 정도만 가능하다고 안내한다.
- 역할 문구는 각 hg-* 정의에 있으니 지시문에 붙이지 않는다. 넘김에는 종목·기준일·단계·입력 파일 경로만.

## 체크리스트 (복사해서 진행 표시)
기본 인원 8명: 주 애널리스트, 산업 자료 담당(산업 리포트 편마다 한 실행 — 보통 2~3), 조사 RA 2, 반박 위원, 센터장, 검수 2. 검수는 본문 전 주장표와 본문 뒤에 새로 띄운다. 필요할 때 정독 RA를 더한다. 괄호 안 시간은 추정이고 실측은 collect.md 0b에 있다(계획·본문·수정이 추정보다 길다). 시작·끝 시각은 `data/{코드}/run_log.md`에 한 줄씩.

```
[ ] 0 준비   코드·기준일 확정. 평가 세트 종목(docs/eval_set.md)이면 그 문서의 '실행 중 열지 않는 자료'와 절차 0을
             먼저 한다.
             data/{코드}/에 이전 실행 산출물(thesis.md·body/·deep/cards_*·numbers.json·research/ 등)이 있으면 먼저
             python research.py {코드} {기준일} --archive-run → data/_이전/{코드}_{YYYYMMDD_HHMM}/으로 옮긴다(종목 폴더 밖 — 수집 자료는
             남는다, numbers.json은 --numbers가 다시 만든다; 옛 검수·카드·조사가 새 관문을 풀지 않게).
             수집을 키워드 없이 먼저 백그라운드로 시작(`python -u` — 버퍼링이면 로그가 빈다; 수집 재사용이면 --tasks만 — collect.md 0b).
             업종 키워드는 주 애널리스트 ①-a의 analyst_primary.md '## 사업 구성'으로 정한다(매출 20% 넘는 부문마다 1개 이상) → 첫 수집이
             끝난 뒤 find_reports.py --kw로 산업 리포트만 다시 받고 --tasks(두 수집 동시 금지). 수집 재사용이어도 ①-a의 '## 사업 구성'이
             나온 뒤 --tasks를 한 번 더(부문 산업 리포트는 그 줄로 고른다 — 0건이면 reading_tasks.md 맨 위 경고)   참고: collect.md 1절
             매출 20% 넘는 부문의 산업 리포트가 끝내 없으면 조사 RA에게 그 부문에 맞는 H/sectors/_sources/*.json(섹터 이름은 _sectors.json)의 공용 산업 리포트로
             그 부문 수요·고객 계획을 뽑게 한다(본문 산업현황이 작은 부문 얘기로만 채워지는 것을 막는다)
[ ] 1 수집   python -u research.py {코드} {기준일}  (동시에: 회사 IR 찾기 에이전트, 사업 시계열 레시피 에이전트, 조사 RA(hg-researcher)
             — 마지막 증권사 리포트 뒤 공시·실적부터. IR 찾기 결과 ir_found.json은 --tasks가 IR/·ir_index.json에 자동으로 합친다)
             [준비] 1차 자료 준비됨 → 주 애널리스트 실행 A 시작, ①-a 회사 뼈대: biz/ 최신 분기의 '1. 사업의 개요'·'2. 주요 제품'·
             '4. 매출' 매출실적 표만(전체를 읽지 않는다 — hg-analyst 정의)·notes_digest → analyst_primary.md 짧게('섹터:'·'## 사업 구성'의
             '- 부문: 이름 | 매출 비중 n% | 키워드: …' 줄(코드가 이 줄로 부문 산업 리포트를 고른다)·수요 단위·산업 유형·필요한 1차 자료).
             H/sectors/{섹터}.md가 있으면 애널리스트·산업 자료 담당이 먼저 읽는다(메인이 경로 전달). 없으면 섹터 이름이 나오는 즉시
             python sector_notes.py collect "{섹터}" → hg-industry 1명에게 H/sectors/_작성법.md 절차로 새 노트를 맡긴다(수집·정독과 동시 —
             이번 산업현황의 지도로 쓰려는 것이니 outline 전에 나오면 경로를 넘기고, 늦으면 기다리지 않는다. 평가 시험이면 만들지 않는다)
             조사 RA는 2단계 읽기가 시작될 때 1명을 더 띄워 '회사·공시'와 '산업·고객'으로 나눈다(W 번호도 나눔: W01~ / W21~) — 한 명이면 빈 재료 요청이 쌓여 논지까지 결과가 안 나온다.
             수집이 끝나면 커버리지를 조사 RA에게 알린다(최근 6개월 증권사 리포트 3편 이상 = 좁게·기본, 2편 이하 = 넓게)
             관문: reading_tasks.md '실패한 단계' 0 · [쪽 이미지] 완료 · 로고 육안 확인(모회사 로고 금지)
[ ] 2 읽기   (--tasks 직후 동시에, 약 15분 추정 — 애널리스트 직접 정독이 가장 긴 고리) 메인: --tasks가 끝나면 issues.md(K0~K9, K8 = 회사가
             밝힌 계획 고정 — 재료 recent_titles.md는 --tasks가 만든다)를 먼저 쓰고, 그다음 정독 RA·산업 자료 담당을 띄운다(카드 꼬리표가
             이 번호를 쓴다 — 늦으면 임시 번호를 다시 붙여야 한다; 애널리스트 직접 정독은 기다리지 않는다). 쟁점은 '증권사 시각·리스크'
             재료일 뿐 투자포인트의 출발점이 아니다
             · 주 애널리스트 직접 정독(hg-analyst 정의 '읽는 순서', 실행 A 계속): ①-b 최신 회사 IR 1건(②의 `[애널리스트 직접 정독]` 줄 — 코드가
               표시) + 사업보고서(제품·매출·생산능력·수주 부분만 — 종속회사 산업 서술은 읽지 않는다) → ② 증권사 심층·주제·탐방 전 쪽(가장
               길게 — ④ 전부 + ⑥의 `[탐방]`·`[④ 보충]` 표시 편(④가 2편 미만이면 코드가 ⑥에서 긴 편부터 합쳐 2편이 되게 표시) — 표시된
               편은 RA 묶음·빠진 쪽 검사에서 빠진다)
               → ③ IR협의회 구조·논리 대조 → ④ 조사 RA 결과로 확인 → deep/cards_analyst.md(## 회사 뼈대 · ## 새로 들어가는 것 ·
               ## 증권사 주장 vs 회사 자료 · [동력]·[산업]·그림 · ## IR협의회 대조)·cards_dart.md + thesis.md '## 투자포인트 후보' 초안
               (→ 조사 RA에게 1·2순위 숫자 확인. analyst_primary.md에 두지 않는다 — 센터장 독립 Top 3의 입력이라)
             · 산업 자료 담당(hg-industry — `[산업 자료 담당 직접 정독]` 편마다 한 실행, 병렬): 메인이 편마다 hg-industry를 띄우고 넘김에
               "산업 편 {R-ID}"를 적는다 → 그 편 전 쪽 → deep/cards_industry_{R-ID}.md(깔때기 재료·그림 쪽·용어 풀이·원 출처, 빈 재료 →
               조사 RA). ⑤ 앞 2편은 업종 키워드를 정해 다시 만든 --tasks 직후(목록 맨 위 키워드가 [확인 필요]면 아직 아니다 — 키워드를 고치면 앞 2편이 바뀐다), 부문 편(`[부문 … 산업]`)은 ①-a '## 사업 구성' 뒤 2차 --tasks가 그 줄을 만든 뒤에
               띄운다. --tasks 끝 '== 띄울 담당 목록'(편 → 역할)을 지난 목록과 비교해 새로 생긴 편도 배정한다. ⑤ 앞 2편 중 첫째 편 실행이 ③ IR협의회 산업 절과 research/W*.md(나오는 대로)도 함께 본다. ④의 산업 장은 애널리스트가
               전 쪽 읽고 [산업] 카드로 남기므로 산업 자료 담당 몫에서 뺀다. 편을 RA에게 나누지 않는다
             · 직접 정독 원칙(애널리스트·산업 자료 담당 공통 — 글은 전 쪽, 이미지는 읽은 사람이 고른 쪽만, 쓸 게 없던 쪽만 '## 버린 쪽')은
               각 정의와 reading.md 3절
             · 정독 RA(hg-reader, 직접 정독 몫 밖 자료가 있을 때 약 40쪽당 1명 — 표가 빽빽하면 30쪽): ⑥ 증권사 리포트·② IR 분기 묶음·
               ⑤ 셋째 편 → deep/cards_{묶음}.md(K6 증권사별 카드 + [산업]·[동력]·그림 쪽, [핵심]은 RA가 붙인다)
               + 훑기 몫 정독 RA 1명은 늘 띄운다(B 목록이 비어도 — 넘김에 '훑기') → deep/skim_{n}.md: '## 사라진 논리'(4단계
               thesis_check가 막는다)·목표가 이력·skim_1의 '## 핵심 변수 후보'
             카드 형식 card_format.md   참고: reading.md 3절
             관문(RA 몫): page_images.coverage() 빠진 쪽 0 · RA 몫 자료마다 카드 또는 '안 쓴 자료'(직접 정독 자료는 4단계 thesis_check가 본다
             — 카드에 ID, 인용 쪽 + 버린 쪽이 전 쪽을 덮는지는 경고)
[ ] 3 모으기 (1분 추정, 코드 — 편집자 없음) python issue_cards.py {코드} → deep/issue_map_raw.md(cards_dart.md가 생긴 뒤에) →
             python issue_cards.py {코드} --final → deep/issue_map.md(편집본이 없으면 raw를 그대로 쓰고 맨 위 발간일 표를 붙인다.
             raw가 없으면 [중단] — 첫 명령부터)
             + deep/issue_map_ra.md(RA 카드만 — 애널리스트는 issue_map에서 이것만 열고 자기 카드·cards_industry_*는 원본 파일로)
             — 조사 RA·검사가 issue_map.md를 읽는다. 카드 파일(cards_analyst.md·cards_industry_*.md·RA 카드)이 issue_map_raw.md보다
             늦게 나오거나 고쳐지면(`[핵심]`을 `[제외: 사유]`로 바꾼 것 포함) 4단계 논지 전에 issue_cards {코드} 다음 --final, 두 명령을
             함께(--final만으로는 새 카드가 안 모인다 — thesis_check --plan이 issue_map_raw.md 시각으로 막는다. --final은 '## 보충'·
             '## 확정한 숫자'를 옮긴다).
             숫자 확정은 애널리스트가 쓰는 숫자만, 빈 곳은 조사 RA가 analyst_primary '필요한 1차 자료'·cards_industry '빈 재료'로 맡는다.
             issue_map_raw.md가 나오면 메인이 조사 RA에게 경로를 넘긴다 → 확정 실적·사실이 출처마다 다른 줄을 sources_check*.md '## 출처끼리 다름'에
[ ] 4 논지   (3분 추정) 관문: 직접 정독 카드 + issue_map.md(3단계 두 명령을 직접 정독 카드 뒤에 다시 돌린 것). 주 애널리스트:
             broker_views.json(python broker_views.py) → thesis.md (python thesis_check.py {코드} --plan — 직접 정독 ID가
             cards_analyst.md·cards_industry_*.md에 없으면 막는다(⑤는 앞 2편만, 부문 편은 --finish에서), issue_map_raw.md가 카드
             파일보다 오래되면 막는다 — 3단계 두 명령을 함께 다시)★. 형식은 reading.md 3c-1·3c-2:
             '## 돈 버는 방식'의 '- 수요 단위:'·'- 산업 유형:', '## 투자포인트 후보' 표('새로 들어가는 것' 목록과 회사 계획(K8)에서
             출발, 3개 이상, 이익 경로를 수요 단위 항으로 못 쓰면 탈락), '## 투자포인트' 2~3개 + '- 재평가 변수:'
             동시에: 조사 RA에게 투자포인트 1·2순위 핵심 숫자 중 원문 미확인인 것 + 남은 빈 곳(빠른 3개·정밀 5~6개) → issue_map.md 끝 '## 보충'
             → python issue_cards.py {코드} --final 한 번 더(애널리스트가 여는 issue_map_ra.md에 보충이 들어간다)
[ ] 5 피치·반박 (6분 추정, 반려 시 +5분) 논지 검사 통과 → 애널리스트 pitch.md(약 2분, 형식 reading.md 3c-3)
             → 동시에 ⓐ 센터장 피치 심사 → chief_pitch.md(결재 기준 6개, 판정 줄 `판정: 통과`·`판정: 통과(조건부)`·`판정: 반려` + 구체 지시;
             반려면 애널리스트가 pitch·thesis를 고쳐 재심 1회, 재심도 반려면 `### 본문에서 고칠 것`을 본문 필수 수정으로 넘기고 진행 —
             --numbers가 막지 않는다) ⓑ 반박 위원 → challenge.md(### 반론 3~5, ## IR 질문 3~10개 — 논지 메모만 보고, 피치를 기다리지 않는다)
             반려로 thesis '## 투자포인트'가 바뀌면 반박 위원을 바뀐 포인트에 한해 한 번 더 → challenge.md 끝 `## 재반박`(### 반론 n 번호는
             이어서 — 반론 반영 줄이 새 번호도 받는다)
             피치의 산업 계획에 빈 재료가 있으면 메인이 그 부문 편을 읽은 산업 자료 담당 실행에(SendMessage, 끊겼으면 새 hg-industry
             1명 — 그 편의 cards_industry_{R-ID}.md에 더한다) thesis.md·pitch.md 경로와 함께 보충을 넘긴다. 이 보충이나 피치 반려 보충으로
             카드 파일이 바뀌면 3단계 두 명령을 다시
             기다리는 동안 애널리스트는 기업개요(회사 소개·제조 원리·연혁·주주) 초안을 data/{코드}/draft/에(body/ 아님).
             보충이 끝나면 반박 위원에게도 전달 — 반박이 먼저 끝났으면 애널리스트에게만, 보충이 반론의 숫자 근거를 뒤집을 때만 '## 반론 반영' 수정
[ ] 6 계획   (피치 판정 뒤) thesis.md '## 반론 반영'에 '- 반론 n: 받아들임|반박|일부 — 이유'(받아들인 반론이 회사 설명과
             어긋나면 이유에 '회사 설명과 다름 — 근거', 본문에도 회사 설명과 우리 판단을 나란히) →
             python plan_draft.py {코드}(과거 값을 채운 초안 — '채우기' 칸만 쓴다) → kpi_plan.json(kpi_check --plan) →
             calc_plan.json(총액형 목표주가·역산·민감도 — 형식 facts_calc.py 머리) → estimate_plan.json → model_plan.json(one_offs, bs.da_q·da_hist; '추정 반영: 반영'인 포인트만 why에) →
             python research.py {코드} {기준일} --numbers → chart_plan.json(투자포인트 '그림' 줄 + 산업 유형 필수 그림 — estimate.md 6절)
             --numbers 출력에 '[경고] 부문 편 산업 자료 담당 카드가 아직 없다'가 있으면 주장표를 쓰기 전에 그 편의 hg-industry가 끝나기를
             기다려 issue_cards {코드} 다음 --final을 다시 돌리고 --numbers 한 번 더
             적자 바이오·지주는 kpi_plan valuation.method runway/nav   참고: estimate.md 5절(모든 종목)·4절 7항(바이오·지주)
             → 추정 검수: 실행 A가 --numbers 통과를 알리고 멈추면 바로 새 hg-factcheck 1명("추정 검수") → claims_check_b.md에 E 번호. 그동안 실행 A(SendMessage "계속")는 도표 계획과
             outline을 쓰고, '고침'을 처리해 --numbers를 다시 돌린 뒤에 주장표를 쓴다(추정이 나중에 바뀌면 주장표를 통째로 다시 쓴다)
             → 실행 A의 마지막 일: outline.md 근거 지도(원문을 읽은 사람이 쓴다) — 절마다 쓸 카드 ID·다시 열 원문 쪽·쓸 숫자 키
             (numbers.json·estimate_tables.md)·도표·주장·소제목 후보, 절 파일 목록(00 표지·01 요약·02 기업개요·03 산업현황·04 투자포인트…),
             coverage.py 필수 항목 위치, 산업 소절 ↔ 투자포인트 짝, 투자포인트 대응 줄 '- 포인트 n: 본문 제목 ↔ thesis 제목'
             → claims.md 핵심 주장표(본문의 해석 — 원인·비교·기준선·구조·확정도 — 을 근거와 함께 한 줄씩, 형식은 claims.py 머리)
             → python claims.py {코드} 통과
             → 주장표 검수 2명 동시(새 hg-factcheck "주장표 검수 a — 01~04절" / 추정 검수를 한 실행에 SendMessage "주장표 검수 b — 05절부터") →
             claims_check_a.md·claims_check_b.md → 실행 A(SendMessage)가 '고침'(E 번호 = 추정 오류 포함)을 바로잡거나 버리고, 추정이
             바뀌면 --numbers와 outline도 맞춘다 → python claims.py {코드} --ready 통과. 본문 뒤에 잡으면 그 해석을 쓴 절을 모두 다시 쓰게 되므로 여기서 거른다
             주장표 검수로 thesis 투자포인트 수가 바뀌면(실행 A 보고의 '포인트 수 변경') 센터장 짧은 확인 1회 — 피치 승인 뒤 이야기가
             바뀌었으니. chief_pitch.md 끝 '## 포인트 변경 확인'에 `판정: 통과`·`판정: 통과(조건부)`만(반려 없음), 고칠 것은 `### 본문에서
             고칠 것`. 7단계와 동시 — 메인이 확인 결과를 실행 B에 SendMessage로 넘긴다
             ── 넘김: 주 애널리스트 실행 A는 여기서 끝. 본문은 새 hg-analyst 실행 B ──
[ ] 7 본문   (약 12분 추정 — 산업현황까지 애널리스트, 실행 B) 띄우기 전 관문: claims.py {코드} --ready 통과.
             메인이 새 hg-analyst를 "실행 B — 종목·기준일"로 띄운다. 실행 B는 먼저
             outline.md·claims.md(통과한 주장)·thesis.md·pitch.md·chief_pitch.md(### 본문에서 고칠 것)·challenge.md·deep/analyst_primary.md·cards_analyst.md·
             cards_dart.md·cards_industry_*.md·issue_map_ra.md(RA 카드만)·skim_*.md·numbers.json·estimate_tables.md·kpi_plan.json·chart_plan.json·
             broker_views.md·research/sources_check*.md·draft/·H/ir_style_examples.md를 읽고, 쓰기 직전에 사업이 가까운
             IR협의회 리포트 2편을 이어 읽는다(고르는 법은 hg-analyst 정의). pitch.md는 반론 반영 전에 쓴 것이라 추정
             숫자가 낡았을 수 있다 — 숫자는 thesis.md·numbers.json에서 가져온다. outline.md는 고쳐 쓰기만 하고 새로 짜지 않는다
             (실행 A가 원문을 읽고 짠 지도다). 절마다 outline에 적은 카드와 원문 쪽을 다시 연다.
             투자포인트 ### = thesis '## 투자포인트' 순서 그대로 — 제목을 다듬으면 outline.md 대응 줄로 짝을 적는다(대응 줄이 없는
             자리는 핵심 낱말이 겹쳐야 한다, 수가 다르거나 짝이 틀리면 style_lint가 막는다).
             실행 B가 투자포인트 자체를 바꿔야 하면(본문 검수 factcheck_r1a가 시작되기 전에만): thesis.md를 먼저 고치고(바뀐 주장은 claims.md에 B 번호로) thesis_check --plan, 숫자·계획이
             바뀌면 --numbers 다시
             → body/NN_절.md 절 순서대로(표지는 마지막에 body/00_표지.md) — 절마다
             H/irc_section_guide.md의 그 절을 열고, outline에 적은 카드·원문 쪽만 다시 열고, 앞 절과 용어·숫자를 맞춘다
             (산업현황 재료 = cards_industry_*.md + 섹터 노트) → python style_lint.py {코드} 통과 → 이어서 --finish가 막는 나머지
             검사 thesis_check·kpi_check·citations·verify_numbers·audits·coverage.py {코드}도 [실패] 없이(style_lint가 report.md를 다시 합친 뒤 —
             style_lint만 보면 --finish에서 처음 걸려 수정이 한 번 더 오간다)   참고: writing.md 7절
[ ] 8 검수   hg-factcheck 2명(1명이면 전 절 factcheck_r1.md) — 실행 B가 통독과 검사를 마치고 멈춘 뒤:
             a 앞 절(표지·요약·기업개요·산업현황·투자포인트) → factcheck_r1a.md / b 뒤 절(실적·증권사 시각·Valuation·리스크·
             체크포인트·부록) → factcheck_r1b.md. 번호는 파일 전체에서 이어 매긴다.
             검수·센터장 리뷰 파일 첫머리에 `python thesis_check.py {코드} --hash` 출력 줄('투자포인트 해시: …')을 적는다.
             cite_check.md는 검수자가 style_lint.py → citations.py로 만든다
             + 검수와 동시에 센터장 원고 리뷰 → chief_review.md(결재 기준 + 같은 종목 IR협의회와 항목별 대조,
             ## 심각·## 중간·## 경미 — 원고 리뷰가 없거나 thesis.md보다 옛것이면 결과물이 _초안, pitch.md 없는 옛 종목만 경고)
             → 애널리스트가 고치고 data/{코드}/fixes.md에 심각·중간·표지 지적마다 한 줄(형식 원본 hg-analyst.md — 갈리면 메인이 판정해
             줄 끝 '(메인 판정: 결론)') → 동시에: 센터장 마감 통독(chief_review.md 끝 '## 마감 통독') + 심각이 있었거나, 결론의 조건을 지웠거나, 새 설명 문단을 보탰으면
             2라운드 검수 1명(고친 문장과 새 문단만) → factcheck_r2.md → 애널리스트가 한 번에 반영
             본문 검수가 시작된 뒤 투자포인트(thesis 유형·동력 줄)를 바꾸는 길은 이것뿐 — 원고 리뷰로 투자포인트를 바꿀 때: 애널리스트가 thesis.md '## 투자포인트'와 본문 투자포인트
             ###·표지·요약을 함께 고친다 → 검수 1명이 바뀐 절만 → factcheck_rp.md(2라운드 factcheck_r2와 다른 이름) → 센터장 재리뷰 1회
             → chief_review.md 끝 `## 재리뷰`(번호 이어서, 새 해시 줄) → fixes.md에 새 번호. 이 둘이 살아 있어야(thesis.md보다 나중이거나
             해시가 지금 thesis와 같음) 옛 검수·리뷰가 산다(없으면 '검수 무효' → _초안)
[ ] 9 마무리 python research.py {코드} {기준일} --finish  → 문체·필수 항목·논지/반론 반영·검수 반영(센터장 원고 리뷰 포함) 관문 → Word + PDF
             관문을 못 넘으면 결과물 이름에 '_초안'. PDF는 열어서 표지·본문·부록 쪽을 본다(이전 결과물은 _이전으로 보관됨)
             동시에 메인이 섹터 노트 담당 hg-industry 1명을 따로 띄운다(넘김 "섹터 노트 갱신 — 종목·기준일") → 모든 cards_industry_*.md·
             cards_analyst.md '## 새로 들어가는 것'·research/W*.md로 H/sectors/{섹터}.md 갱신(날짜 지난 숫자는 '갱신 필요' — reading.md 3e).
             끝나면 python sector_notes.py index(목록 갱신). 평가 시험 실행이면 띄우지 않는다(eval_set 절차 0)
[ ] 10 비교  (기본, 약 10분 — --finish와 동시에) 같은 종목 IR협의회 리포트(A③)가 있으면 python panel.py {코드}
             → 두 리포트의 요약·기업개요·산업현황·투자포인트 4개 절만 출처·회사명·발행처를 지워 data/{코드}/panel/가.md·나.md(순서 무작위)
             → hg-reader-panel 'IR협의회 대비 채점'(절마다 5기준 각 10점, 순서 바꿔 2번) → panel_irc.md.
             메인이 이름을 밝히고 우리가 2점 이상 낮은 항목을 panel_irc.md 끝 '## 스킬 개선 목록'(종목 공통 규칙으로)과 보고에(스킬을 고치는 재료다 — 이번 본문은 그대로 둔다).
             A③가 없으면 같은 업종 IR협의회 1편을 python panel.py {코드} --pdf 경로 --name 그_회사 로 떼어 똑같이 채점한다(회사가 달라 점수는
             참고만 — 막힌 문단과 문체 차이를 본다). 참고: writing.md 9절
             IR협의회 리포트는 늘 입력으로 읽는다(A③) — 수집에서 빼는 --exclude는 사용자가 따로 요청한 비교 시험에만
             스킬을 바꾼 뒤에는 평가 세트 H/docs/eval_set.md(3종목)로 회귀 확인
```

## 본문 양식 (IR협의회 — 검사가 막는 것은 ★, 경고만 내고 센터장이 보는 것은 ☆)
글 쓰는 방식·절별 재료·그림·IR협의회 좋은 예는 `H/irc_section_guide.md`(원본), 문장·소제목·측주·숫자 자리표시·출처 표기는 `H/writing_rules.md`(원본). 여기는 검사가 막는 것과 모든 절에 걸리는 원칙만 둔다.
- 절 순서★: 표지(■ 체크포인트 정확히 3줄) → 요약(소제목 3단락 + `{{table:forecast}}`, 판정 문장과 확인 시점★) → 기업개요(원리·구조 그림 1장 이상★) → 산업현황(투자포인트의 이유를 미리 설명 — irc_section_guide, 산업 유형별 필수 재료☆) → 투자포인트(### 2~3개, thesis와 같은 수·순서★ — 제목은 핵심 낱말이 겹치거나 outline.md 대응 줄 '- 포인트 n: 본문 제목 ↔ thesis 제목'이 맞아야★, 하락·제약형 소제목 금지★) → 실적 추이 및 전망 → 증권사 시각 → Valuation(판정어·현재 배수가 numbers.json과 일치★) → 리스크 → 향후 이벤트·체크포인트 → 부록(`{{table:financials}}`·IR협의회 재무 4표 `{{table:is}}`·`{{table:bs}}`·`{{table:cf}}`·`{{table:ratios}}`·'확인이 필요한 질문').
- 소제목 명사구(콜론·'~다'·'?' 금지★, 절마다 결론형·주제형 구분은 writing_rules 4절), 투자포인트·실적·Valuation의 ### 소절마다 `> 측주:` 1~4줄★, 그림·표마다 바로 아래 `자료:` 줄★, '우리'·'당사' 문장은 Valuation·결론에서만 본문 전체 3개 이하★, 회사 발표가 있는 주제를 '공시되지 않았다'로 쓰지 않는다★, [핵심] 카드 숫자는 본문·부록에☆(K8 회사 계획·매출 20% 넘는 부문의 매출 금액 [핵심] 중 공시·회사 발표 출처 줄★ — 증권사 추정·K6은☆; 안 쓸 줄은 카드 파일에서 `[제외: 사유]`로 바꾸고 3단계 두 명령을 다시), 요약에 판정 문장·확인 시점★, 어려운 말은 첫 등장에 괄호 풀이☆.
- 기준은 하나다: 이 리포트만 읽고 회사·산업·투자포인트·주가를 자기 말로 설명할 수 있는가. 쓰는 방식과 설명 장치 4개는 irc_section_guide 맨 앞이 원본이고, 문단 순서·투자포인트를 여는 방식·산업 소절 수는 종목에 맞춘다. 분석 깊이는 IR협의회 이상 — IR협의회가 약한 편(기술력 단독·자산 매각·'가능성'만)은 따르지 않는다.
- 투자포인트 = 이익이 늘어날 동력. 하락·제약·할인 요인은 리스크·Valuation으로, 저평가 단독·쟁점 목록 직역 금지.
- 증권사 숫자: 원문을 확인한 숫자는 원 출처로, 확인하지 못한 숫자는 증권사 숫자로 밝혀 쓴다(sources_check*.md 판정 — 앞 4절과 실적 이하 절의 표기는 원본 writing_rules 3절).

## 참고서 (필요할 때 그 파일만 연다)
| 파일 | 내용 |
|---|---|
| `references/collect.md` | 시간 예산, 수집 명령·키워드 고르는 법, 실패 단계 처리, 공시 신호, 사업 시계열 레시피 |
| `references/reading.md` | 정독 목록 A/B/C 규칙, 회사 IR 찾기, 카드 모으기, 넘김 절차, 세션이 끊겼을 때, 증권사 통합, 논지·피치·결재 기준, 섹터 노트 (맨 위 목차) |
| `references/estimate.md` | 변수 선정표(kpi_plan), 데이터 확보 원칙, 자체 추정·추정 모델·가치평가(runway·nav), 도표 계획·캡처 |
| `references/writing.md` | 본문 쓰는 방법, 검사 목록, 검수·원고 리뷰, IR협의회 대비 채점·블라인드 비교 |
| `H/irc_section_guide.md` · `H/writing_rules.md` · `H/ir_style_examples.md` | 절별 쓰기 안내 · 작성 규칙 · IR협의회 문체 예시(관용 표현·말투) |
| `H/card_format.md` · `H/reading_rules.md` · `H/biz_models.md` | 카드 형식·확실성 · 정독 규칙 · 사업 모델 틀 |
| `H/roles.md` · `H/docs/rule_history.md` | 역할 색인 · 규칙이 생긴 사고 기록 |
| `H/sectors/{섹터}.md` · `H/docs/eval_set.md` · `H/docs/speed_plan.md` | 섹터 노트 · 스킬 회귀 평가 세트 · 구간별 실측과 속도 개선 후보 |

## 보고 (사용자에게, 한국어)
결과 파일 경로(PDF·Word — 휴대폰으로도 전송), 구간별 실제 시간·토큰(run_log.md), 우리 결론과 그 가정, 관문 결과(남은 경고), 센터장 판정(피치 통과·반려 횟수, 원고 리뷰 심각·중간 건수와 처리), 검수에서 고친 것·보류한 것, 자료 상태(IR 없음·증권사 0편 등 무엇으로 대신했는지), 1차 자료 조사 결과(sources_check 판정별 건수 — 원문 확인·못 찾음·낡음), IR협의회 대비 채점(panel_irc.md 절·기준별 점수와 스킬 개선 목록), 이번 실행에서 스킬에 옮긴 즉석 지시가 있으면 그 목록.

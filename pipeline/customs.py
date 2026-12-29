"""관세청 품목별 수출입실적(공공데이터포털, /1220000/nitemtrade/getNitemtradeList)에서 HS 코드별 월 수출을 받는다.

    hs_exports("8504", "2026-01", "2026-06")            → 월(YYYY-MM) 인덱스, 수출_달러·수출_중량(kg) (국가·세부 품목 합계)
    hs_exports("8504", "2026-01", "2026-06", by="국가")  → 월 × 국가별
키는 DATA_GO_KR_API_KEY. 서비스 활용신청이 필요하다(미신청이면 403 SERVICE_KEY_IS_NOT_REGISTERED_ERROR → RuntimeError).
2026-12-02 실응답 확인: 옛 주소(Itemtrade/getItemtradeList)는 403, 현행 주소(nitemtrade/getNitemtradeList)는 정상.
응답은 '월 × 국가(statCdCntnKor1) × HS10(hsCd)' 행과 '총계' 행으로 온다 → 월(국가)별로 합산, 총계 행은 버린다.
"""
import os
import sys
import xml.etree.ElementTree as ET

import pandas as pd

from env_loader import load_env  # noqa: E402

load_env()
URL = "https://apis.data.go.kr/1220000/nitemtrade/getNitemtradeList"


def parse(xml):
    root = ET.fromstring(xml)
    err = " ".join(x for x in (root.findtext(".//errMsg"), root.findtext(".//returnAuthMsg")) if x)
    if err or root.findtext(".//resultCode") not in (None, "00"):
        err = err or root.findtext(".//resultMsg") or ""
        if "NOT_REGISTERED" in err:
            err += " — 공공데이터포털에서 관세청 품목별 수출입실적 서비스 활용신청 필요"
        raise RuntimeError(f"관세청 API 오류: {err}")
    rows = []
    for it in root.iter("item"):
        y = (it.findtext("year") or "").strip()
        if len(y) == 7 and y[4] == ".":  # '총계' 행은 버린다
            rows.append({"월": y.replace(".", "-"), "국가": (it.findtext("statCdCntnKor1") or "").strip(),
                         "hs": (it.findtext("hsCd") or "").strip(),
                         "수출_달러": float(it.findtext("expDlr") or 0), "수출_중량": float(it.findtext("expWgt") or 0)})
    return pd.DataFrame(rows, columns=["월", "국가", "hs", "수출_달러", "수출_중량"])


def hs_exports(hs, start, end, by=None):
    """by=None: 월별 합계. by="국가": 월 × 국가. 응답 행이 페이지로 나뉘면 끝까지 받는다(같은 행이 반복되면 멈춤)."""
    import requests
    frames, seen = [], set()
    for page in range(1, 51):
        p = {"serviceKey": os.environ["DATA_GO_KR_API_KEY"], "strtYymm": start.replace("-", ""),
             "endYymm": end.replace("-", ""), "hsSgn": hs, "numOfRows": 10000, "pageNo": page}
        try:
            r = requests.get(URL, params=p, timeout=60)
        except requests.RequestException as e:  # 예외 문구에 URL(serviceKey)이 들어가므로 종류만 남긴다
            raise RuntimeError(f"관세청 요청 실패: {type(e).__name__}") from None
        try:
            df = parse(r.text)
        except ET.ParseError:
            raise RuntimeError(f"관세청 HTTP {r.status_code}") from None
        key = tuple(map(tuple, df.values.tolist()))
        if df.empty or key in seen:  # 빈 페이지이거나 페이지 기능 없이 같은 행이 다시 오면 끝
            break
        seen.add(key)
        frames.append(df)
    raw = pd.concat(frames) if frames else parse("<response><body/></response>")
    group = ["월"] + ([by] if by else [])
    out = raw.groupby(group)[["수출_달러", "수출_중량"]].sum()
    want = len(pd.period_range(start, end, freq="M"))
    got = raw["월"].nunique()
    if got != want:
        raise RuntimeError(f"관세청 응답 {got}개월, 요청 {want}개월(미공표 월일 수 있음)")
    return out

import pytest

import customs

XML = """<response><header><resultCode>00</resultCode></header><body><items>
<item><year>2026.01</year><hsCode>8501</hsCode><expWgt>100</expWgt><expDlr>1000</expDlr></item>
<item><year>2026.02</year><hsCode>8501</hsCode><expWgt>200</expWgt><expDlr>2000</expDlr></item>
<item><year>총계</year><hsCode>-</hsCode><expWgt>300</expWgt><expDlr>3000</expDlr></item>
</items></body></response>"""


def test_parse_drops_total_row():
    df = customs.parse(XML)  # 행 단위(월·국가·HS)로 돌려주고, 총계 행은 버린다
    assert list(df["월"]) == ["2026-01", "2026-02"] and list(df["수출_달러"]) == [1000, 2000]


def test_hs_exports_sums_rows_by_month(monkeypatch):
    xml = ("<response><header><resultCode>00</resultCode></header><body><items>"
           "<item><year>총계</year><expDlr>9</expDlr><expWgt>9</expWgt></item>"
           "<item><year>2026.01</year><statCdCntnKor1>미국</statCdCntnKor1><hsCd>850434</hsCd><expDlr>100</expDlr><expWgt>1</expWgt></item>"
           "<item><year>2026.01</year><statCdCntnKor1>스페인</statCdCntnKor1><hsCd>850434</hsCd><expDlr>50</expDlr><expWgt>1</expWgt></item>"
           "</items></body></response>")
    _fake(monkeypatch, xml)
    d = customs.hs_exports("8504", "2026-01", "2026-01")
    assert d.loc["2026-01", "수출_달러"] == 150
    c = customs.hs_exports("8504", "2026-01", "2026-01", by="국가")
    assert c.loc[("2026-01", "미국"), "수출_달러"] == 100


def test_error_body_raises():
    with pytest.raises(RuntimeError, match="활용신청 필요"):
        customs.parse("<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE ERROR</errMsg><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg></cmmMsgHeader></OpenAPI_ServiceResponse>")


def _fake(monkeypatch, text, status=200):
    import requests
    monkeypatch.setenv("DATA_GO_KR_API_KEY", "SECRETKEY123")
    monkeypatch.setattr(requests, "get", lambda *a, **k: type("R", (), {"text": text, "status_code": status})())


def test_http_error_hides_key(monkeypatch):
    _fake(monkeypatch, "<html>Server Error", 500)
    with pytest.raises(RuntimeError) as e:
        customs.hs_exports("8501", "2026-01", "2026-02")
    assert "SECRETKEY123" not in str(e.value) and "500" in str(e.value)


def test_request_exception_hides_key(monkeypatch):
    import requests
    monkeypatch.setenv("DATA_GO_KR_API_KEY", "SECRETKEY123")

    def boom(*a, **k):
        raise requests.ConnectionError("HTTPSConnectionPool url=...serviceKey=SECRETKEY123")
    monkeypatch.setattr(requests, "get", boom)
    with pytest.raises(RuntimeError) as e:
        customs.hs_exports("8501", "2026-01", "2026-02")
    assert "SECRETKEY123" not in str(e.value) and e.value.__cause__ is None


def test_month_count_checked(monkeypatch):
    _fake(monkeypatch, XML)
    assert len(customs.hs_exports("8501", "2026-01", "2026-02")) == 2
    with pytest.raises(RuntimeError, match="개월"):
        customs.hs_exports("8501", "2026-01", "2026-06")


@pytest.mark.live
def test_live_six_rows():  # 실제 API(현행 nitemtrade 주소) — 2026-12-02 정상 확인
    assert len(customs.hs_exports("8501", "2026-01", "2026-06")) == 6

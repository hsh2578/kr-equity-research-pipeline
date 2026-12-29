"""고유번호 찾기: 이름·코드 모두 되고, 비상장 동명 회사는 고르지 않는다."""
import xml.etree.ElementTree as ET

import pytest

from dart_api import find

XML = """<result><list><corp_code>001</corp_code><corp_name>가나</corp_name><stock_code> </stock_code></list>
<list><corp_code>002</corp_code><corp_name>가나</corp_name><stock_code>123456</stock_code></list></result>"""


def test_find():
    root = ET.fromstring(XML)
    assert find(root, "가나") == find(root, "123456") == ("002", "123456")
    with pytest.raises(SystemExit):
        find(root, "없는회사")

"""종목코드·회사 이름 → OpenDART 고유번호(corp_code). 공식 corpCode.xml을 한 번 받아 저장해 두고 쓴다."""
import io
import os
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import requests

CACHE = Path(__file__).resolve().parent / "data" / "corpCode.xml"


def get_corp_code(q):
    if not CACHE.exists():
        r = requests.get("https://opendart.fss.or.kr/api/corpCode.xml", params={"crtfc_key": os.environ["DART_API_KEY"]}, timeout=60)
        r.raise_for_status()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_bytes(zipfile.ZipFile(io.BytesIO(r.content)).read("CORPCODE.xml"))
    return find(ET.parse(CACHE).getroot(), str(q))


def find(root, q):
    """(고유번호, 종목코드). 상장사만 본다(비상장 동명 회사가 많다)."""
    for e in root.iter("list"):
        stock = (e.findtext("stock_code") or "").strip()
        if stock and q in (stock, (e.findtext("corp_name") or "").strip()):
            return e.findtext("corp_code"), stock
    raise SystemExit(f"[중단] 상장사에서 못 찾았다: {q}")

"""이 폴더나 저장소 루트의 .env를 환경변수로 읽는다. 이미 있는 환경변수는 덮지 않고, 값은 출력하지 않는다."""
import os
from pathlib import Path


def load_env():
    here = Path(__file__).resolve().parent
    for f in (here / ".env", here.parent / ".env"):
        if f.is_file():
            for line in f.read_text(encoding="utf-8-sig").splitlines():
                k, sep, v = line.strip().partition("=")
                if sep and not k.startswith("#"):
                    os.environ.setdefault(k.strip(), v.strip().strip("\"'"))

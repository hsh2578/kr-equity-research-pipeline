import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def pytest_configure(config):
    config.addinivalue_line("markers", "live: 실제 외부 API 호출(기본 실행에서 건너뜀, 돌리려면 -m live)")


def pytest_collection_modifyitems(config, items):
    import pytest
    if "live" in (config.getoption("-m") or ""):
        return
    skip = pytest.mark.skip(reason="외부 API 호출 — -m live 로 실행")
    for it in items:
        if "live" in it.keywords:
            it.add_marker(skip)


import pytest


@pytest.fixture(autouse=True)
def _offline_listed(monkeypatch):
    """상장사 확인(네이버 자동완성)은 시험에서 끈다 — 확인 못 함(None)으로 두면 옛 규칙(언급 쪽 비율)으로 판단한다."""
    import sources
    monkeypatch.setattr(sources, "listed", lambda q: None)

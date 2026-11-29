from __future__ import annotations

import pytest

from app import accounts


@pytest.fixture(autouse=True)
def _isolated_auth_dir(tmp_path_factory, monkeypatch):
    """Keep tests from writing data/auth in the working directory."""
    monkeypatch.setenv("AUTH_DIR", str(tmp_path_factory.mktemp("auth")))
    accounts.install_store(None)
    yield
    accounts.install_store(None)

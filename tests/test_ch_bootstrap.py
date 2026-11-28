"""Unit tests for ClickHouse Cloud bootstrap security hardening (#42)."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Any

import pytest

from scripts import ch_bootstrap


class _FakeResponse:
    def __init__(self, status_code: int = 200, payload: dict[str, Any] | None = None) -> None:
        self.status_code = status_code
        self._payload = payload or {}

    def json(self) -> dict[str, Any]:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _FakeClient:
    def __init__(self) -> None:
        self.patch_calls: list[tuple[str, dict[str, Any]]] = []

    def patch(self, url: str, json: dict[str, Any]) -> _FakeResponse:
        self.patch_calls.append((url, json))
        updated_list = json.get("ipAccessList", [])
        return _FakeResponse(
            200,
            {"result": {"id": "svc-1", "ipAccessList": updated_list}},
        )


def test_ensure_ip_access_skips_when_no_allow_ip() -> None:
    client = _FakeClient()
    service = {"id": "svc-1", "ipAccessList": [{"source": "198.51.100.1/32", "description": "office"}]}

    result = ch_bootstrap.ensure_ip_access(client, "org-1", service, allow_ip=None)  # type: ignore[arg-type]

    assert client.patch_calls == []
    assert result["ipAccessList"] == [{"source": "198.51.100.1/32", "description": "office"}]


def test_ensure_ip_access_adds_explicit_cidr(capsys: pytest.CaptureFixture[str]) -> None:
    client = _FakeClient()
    service = {"id": "svc-1", "ipAccessList": []}

    result = ch_bootstrap.ensure_ip_access(
        client, "org-1", service, allow_ip="203.0.113.10/32"  # type: ignore[arg-type]
    )

    assert len(client.patch_calls) == 1
    _url, body = client.patch_calls[0]
    assert body == {"ipAccessList": [{"source": "203.0.113.10/32", "description": "BBH2026"}]}
    assert result["ipAccessList"] == [{"source": "203.0.113.10/32", "description": "BBH2026"}]
    assert "WARNING" not in capsys.readouterr().err


def test_ensure_ip_access_warns_on_open_cidr(capsys: pytest.CaptureFixture[str]) -> None:
    client = _FakeClient()
    service = {"id": "svc-1", "ipAccessList": []}

    ch_bootstrap.ensure_ip_access(client, "org-1", service, allow_ip="0.0.0.0/0")  # type: ignore[arg-type]

    err = capsys.readouterr().err
    assert "WARNING" in err
    assert "0.0.0.0/0" in err
    assert len(client.patch_calls) == 1
    assert client.patch_calls[0][1]["ipAccessList"][0]["source"] == "0.0.0.0/0"


def test_upsert_env_keys_atomic_0600(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("# comment\nKEEP_ME=1\nCLICKHOUSE_HOST=old.example\n", encoding="utf-8")

    ch_bootstrap.upsert_env_keys(
        env_path,
        {"CLICKHOUSE_HOST": "new.example", "CLICKHOUSE_SECURE": "true"},
    )

    if os.name != "nt":
        mode = stat.S_IMODE(env_path.stat().st_mode)
        assert mode == 0o600
    text = env_path.read_text(encoding="utf-8")
    assert "# comment" in text
    assert "KEEP_ME=1" in text
    assert "CLICKHOUSE_HOST=new.example" in text
    assert "CLICKHOUSE_SECURE=true" in text
    assert list(tmp_path.glob(".*.tmp")) == []


def test_parse_args_allow_ip() -> None:
    assert ch_bootstrap.parse_args([]).allow_ip is None
    assert ch_bootstrap.parse_args(["--allow-ip", "198.51.100.4/32"]).allow_ip == "198.51.100.4/32"

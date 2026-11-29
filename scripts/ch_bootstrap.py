"""ClickHouse Cloud OpenAPI v1 bootstrapper for Site Visit Copilot.

Reads CLICKHOUSE_API_KEY_ID and CLICKHOUSE_API_KEY_SECRET from
``site-visit-copilot/.env`` (falling back to ``../local.env``), ensures a
running ClickHouse Cloud service in ``eu-central-1`` (updating the IP access
list only when ``--allow-ip <cidr>`` is explicitly passed), provisions or
preserves SQL credentials in gitignored ``.env``, and runs an HTTPS port-8443
``SELECT 1`` warmup query to wake idle services.

Secrets are never printed to stdout or stderr.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import ipaddress
import os
import secrets
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx

API_BASE = "https://api.clickhouse.cloud/v1"
REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = REPO_ROOT / ".env"
PARENT_LOCAL_ENV_PATH = REPO_ROOT.parent / "local.env"

POLL_INTERVAL_SECONDS = 5.0
MAX_POLL_SECONDS = 240.0
WARMUP_TIMEOUT_SECONDS = 45.0
WARMUP_RETRIES = 2


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE or KEY: VALUE lines from an env file."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()

        sep_idx = -1
        for sep in ("=", ":"):
            idx = line.find(sep)
            if idx != -1 and (sep_idx == -1 or idx < sep_idx):
                sep_idx = idx
        if sep_idx <= 0:
            continue

        key = line[:sep_idx].strip()
        val = line[sep_idx + 1 :].strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def load_merged_env() -> dict[str, str]:
    """Load credentials preferring process env > site-visit-copilot/.env > ../local.env."""
    merged: dict[str, str] = {}
    merged.update(parse_env_file(PARENT_LOCAL_ENV_PATH))
    merged.update(parse_env_file(ENV_PATH))
    for key in (
        "CLICKHOUSE_API_KEY_ID",
        "CLICKHOUSE_API_KEY_SECRET",
        "CLICKHOUSE_ORG_ID",
        "CLICKHOUSE_SERVICE_ID",
        "CLICKHOUSE_HOST",
        "CLICKHOUSE_HTTP_PORT",
        "CLICKHOUSE_USER",
        "CLICKHOUSE_PASSWORD",
        "CLICKHOUSE_SECURE",
    ):
        env_val = os.environ.get(key)
        if env_val:
            merged[key] = env_val
    return merged


def upsert_env_keys(path: Path, updates: dict[str, str]) -> None:
    """Update or append specified keys in ``.env`` while preserving all other lines."""
    lines: list[str] = []
    if path.is_file():
        lines = path.read_text(encoding="utf-8").splitlines()

    remaining = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                new_lines.append(f"{key}={remaining.pop(key)}")
                continue
        new_lines.append(line)

    for key, val in remaining.items():
        new_lines.append(f"{key}={val}")

    content = "\n".join(new_lines) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _extract_result(payload: Any) -> Any:
    if isinstance(payload, dict) and "result" in payload:
        return payload["result"]
    return payload


def _extract_https_host(service: dict[str, Any]) -> str | None:
    endpoints = service.get("endpoints") or []
    for ep in endpoints:
        if not isinstance(ep, dict):
            continue
        proto = str(ep.get("protocol", "")).lower()
        port = ep.get("port")
        host = ep.get("host")
        if host and (proto == "https" or port == 8443):
            return str(host)
    for ep in endpoints:
        if isinstance(ep, dict) and ep.get("host"):
            return str(ep["host"])
    return None


def _compute_password_hashes(raw_secret: str) -> tuple[str, str]:
    """Return (base64_sha256, double_sha1_hex) for ClickHouse Cloud password PATCH."""
    raw_bytes = raw_secret.encode("utf-8")
    sha256_b64 = base64.b64encode(hashlib.sha256(raw_bytes).digest()).decode("ascii")
    # ClickHouse MySQL-compat double SHA-1 (required only by ClickHouse Cloud API schema).
    first_sha1 = hashlib.sha1(raw_bytes, usedforsecurity=False).digest()
    double_sha1_hex = hashlib.sha1(first_sha1, usedforsecurity=False).hexdigest()
    return sha256_b64, double_sha1_hex


def _poll_service_ready(
    client: httpx.Client,
    org_id: str,
    service_id: str,
) -> dict[str, Any]:
    """Poll service detail until state is running or idle."""
    deadline = time.monotonic() + MAX_POLL_SECONDS
    last_state = "unknown"
    while time.monotonic() < deadline:
        resp = client.get(f"{API_BASE}/organizations/{org_id}/services/{service_id}")
        resp.raise_for_status()
        service = _extract_result(resp.json())
        state = str(service.get("state", "")).lower()
        if state != last_state:
            print(f"[ch_bootstrap] Service {service_id} state: {state}")
            last_state = state
        if state in {"running", "idle"}:
            return service
        if state in {"failed", "terminating", "terminated"}:
            msg = f"ClickHouse service entered terminal state: {state}"
            raise RuntimeError(msg)
        time.sleep(POLL_INTERVAL_SECONDS)
    msg = f"Timed out waiting for service {service_id} to become ready (last state={last_state})"
    raise TimeoutError(msg)


def _normalize_allow_ip(allow_ip: str, *, warn: bool = True) -> str:
    """Validate and canonicalize an explicit CIDR; warn if 0.0.0.0/0 or ::/0."""
    cidr = str(ipaddress.ip_network(allow_ip.strip(), strict=False))
    if warn and cidr in {"0.0.0.0/0", "::/0"}:
        print(
            f"[ch_bootstrap] WARNING: Allowing {cidr} exposes the ClickHouse service to the entire internet.",
            file=sys.stderr,
        )
    return cidr


def ensure_ip_access(
    client: httpx.Client,
    org_id: str,
    service: dict[str, Any],
    *,
    allow_ip: str | None = None,
    warn_open: bool = True,
) -> dict[str, Any]:
    """Add an explicit CIDR to the service ipAccessList; never add 0.0.0.0/0 by default."""
    if not allow_ip or not allow_ip.strip():
        print("[ch_bootstrap] No --allow-ip CIDR provided; leaving service ipAccessList unchanged.")
        return service

    cidr = _normalize_allow_ip(allow_ip, warn=warn_open)
    service_id = str(service["id"])
    current_list = service.get("ipAccessList") or []
    has_cidr = any(
        isinstance(item, dict) and str(item.get("source", "")).strip() == cidr
        for item in current_list
    )
    if has_cidr:
        print(f"[ch_bootstrap] IP access list already permits {cidr}.")
        return service

    updated_list = [
        {"source": str(item["source"]), "description": str(item.get("description", ""))}
        for item in current_list
        if isinstance(item, dict) and item.get("source")
    ]
    updated_list.append({"source": cidr, "description": "BBH2026"})

    # ClickHouse Cloud OpenAPI v1 accepts either add/remove or direct ipAccessList depending on version.
    patch_body: dict[str, Any] = {"ipAccessList": updated_list}
    resp = client.patch(
        f"{API_BASE}/organizations/{org_id}/services/{service_id}",
        json=patch_body,
    )
    if resp.status_code >= 400:
        resp = client.patch(
            f"{API_BASE}/organizations/{org_id}/services/{service_id}",
            json={"ipAccessList": {"add": [{"source": cidr, "description": "BBH2026"}]}},
        )
    resp.raise_for_status()
    print(f"[ch_bootstrap] Added {cidr} (BBH2026) to service ipAccessList.")
    return _extract_result(resp.json()) or service


def rotate_or_mint_password(
    client: httpx.Client,
    org_id: str,
    service_id: str,
) -> str:
    """Request a generated password via PATCH .../password {} or fallback to hashed rotation."""
    url = f"{API_BASE}/organizations/{org_id}/services/{service_id}/password"
    resp = client.patch(url, json={})
    if resp.status_code < 400:
        payload = resp.json()
        result = _extract_result(payload)
        if isinstance(result, dict):
            generated = result.get("password")
            if isinstance(generated, str) and generated:
                print("[ch_bootstrap] Rotated ClickHouse SQL password (server-generated).")
                return generated
        if isinstance(payload, dict) and isinstance(payload.get("password"), str) and payload["password"]:
            print("[ch_bootstrap] Rotated ClickHouse SQL password (server-generated).")
            return str(payload["password"])

    # Fallback: generate a high-entropy secret locally and submit SHA-256 + double-SHA-1 hashes.
    candidate = f"Bbh26!{secrets.token_urlsafe(18)}"
    sha256_b64, double_sha1_hex = _compute_password_hashes(candidate)
    resp2 = client.patch(
        url,
        json={
            "newPasswordHash": sha256_b64,
            "newDoubleSha1Hash": double_sha1_hex,
        },
    )
    resp2.raise_for_status()
    print("[ch_bootstrap] Rotated ClickHouse SQL password (hashed rotation).")
    return candidate


def warmup_select_one(host: str, port: int, user: str, secret: str) -> float:
    """Run HTTPS port-8443 SELECT 1 warmup with retries to wake an idle service."""
    url = f"https://{host}:{port}/"
    last_exc: Exception | None = None
    for attempt in range(1, WARMUP_RETRIES + 2):
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=WARMUP_TIMEOUT_SECONDS) as sql_client:
                resp = sql_client.post(
                    url,
                    content="SELECT 1",
                    auth=(user, secret),
                    headers={"Content-Type": "text/plain"},
                )
                resp.raise_for_status()
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                if resp.text.strip() == "1":
                    print(f"[ch_bootstrap] SELECT 1 warmup succeeded in {elapsed_ms:.1f} ms (attempt {attempt}).")
                    return elapsed_ms
                msg = f"Unexpected SELECT 1 response body (len={len(resp.text)})"
                raise RuntimeError(msg)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            print(f"[ch_bootstrap] Warmup attempt {attempt} failed: {type(exc).__name__}")
            if attempt <= WARMUP_RETRIES:
                time.sleep(3.0)
    raise RuntimeError(f"ClickHouse SELECT 1 warmup failed after retries: {last_exc}") from last_exc


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI flags for ClickHouse Cloud bootstrap."""
    parser = argparse.ArgumentParser(description="ClickHouse Cloud OpenAPI v1 bootstrapper.")
    parser.add_argument(
        "--allow-ip",
        dest="allow_ip",
        default=None,
        help="Explicit CIDR (e.g. 203.0.113.10/32) to add to ipAccessList (required to modify access list).",
    )
    return parser.parse_args(argv)


def bootstrap(allow_ip: str | None = None) -> int:
    """Execute end-to-end ClickHouse Cloud bootstrap."""
    normalized_allow_ip = (
        _normalize_allow_ip(allow_ip, warn=True) if allow_ip and allow_ip.strip() else None
    )
    env = load_merged_env()
    key_id = env.get("CLICKHOUSE_API_KEY_ID", "").strip()
    key_secret = env.get("CLICKHOUSE_API_KEY_SECRET", "").strip()

    if not key_id or not key_secret:
        print(
            "[ch_bootstrap] Missing CLICKHOUSE_API_KEY_ID or CLICKHOUSE_API_KEY_SECRET "
            "in .env / ../local.env.",
            file=sys.stderr,
        )
        return 1

    created_secret: str | None = None
    with httpx.Client(auth=(key_id, key_secret), timeout=30.0) as client:
        org_resp = client.get(f"{API_BASE}/organizations")
        org_resp.raise_for_status()
        orgs = _extract_result(org_resp.json()) or []
        if not orgs:
            print("[ch_bootstrap] No ClickHouse Cloud organizations accessible with this API key.", file=sys.stderr)
            return 1

        preferred_org = env.get("CLICKHOUSE_ORG_ID", "").strip()
        org = next((o for o in orgs if o.get("id") == preferred_org), orgs[0])
        org_id = str(org["id"])
        print(f"[ch_bootstrap] Using ClickHouse Cloud organization: {org.get('name', org_id)} ({org_id})")

        svc_resp = client.get(f"{API_BASE}/organizations/{org_id}/services")
        svc_resp.raise_for_status()
        services = _extract_result(svc_resp.json()) or []

        service: dict[str, Any]
        if not services:
            print("[ch_bootstrap] No existing service found; creating AWS eu-central-1 service...")
            ip_access_list = (
                [{"source": normalized_allow_ip, "description": "BBH2026"}]
                if normalized_allow_ip
                else []
            )
            create_payload = {
                "name": "site-visit-copilot",
                "provider": "aws",
                "region": "eu-central-1",
                "ipAccessList": ip_access_list,
            }
            create_resp = client.post(
                f"{API_BASE}/organizations/{org_id}/services",
                json=create_payload,
            )
            create_resp.raise_for_status()
            create_data = create_resp.json()
            result = _extract_result(create_data)
            if isinstance(result, dict) and isinstance(result.get("service"), dict):
                service = result["service"]
                if isinstance(result.get("password"), str) and result["password"]:
                    created_secret = result["password"]
            elif isinstance(result, dict):
                service = result
                if isinstance(result.get("password"), str) and result["password"]:
                    created_secret = result["password"]
            else:
                msg = "Unexpected service creation response from ClickHouse Cloud API"
                raise RuntimeError(msg)
            print(f"[ch_bootstrap] Created service id={service.get('id')} name={service.get('name')}")
        else:
            preferred_svc = env.get("CLICKHOUSE_SERVICE_ID", "").strip()
            service = next((s for s in services if s.get("id") == preferred_svc), services[0])
            print(
                f"[ch_bootstrap] Found existing service id={service.get('id')} "
                f"name={service.get('name')} state={service.get('state')}"
            )

        service_id = str(service["id"])
        state = str(service.get("state", "")).lower()

        if state in {"stopped", "stopping"}:
            print(f"[ch_bootstrap] Starting service {service_id}...")
            start_resp = client.patch(
                f"{API_BASE}/organizations/{org_id}/services/{service_id}/state",
                json={"command": "start"},
            )
            start_resp.raise_for_status()

        service = _poll_service_ready(client, org_id, service_id)
        service = ensure_ip_access(
            client,
            org_id,
            service,
            allow_ip=normalized_allow_ip,
            warn_open=False,
        )

        host = _extract_https_host(service)
        if not host:
            # Refresh service detail once to ensure endpoints are populated.
            detail_resp = client.get(f"{API_BASE}/organizations/{org_id}/services/{service_id}")
            detail_resp.raise_for_status()
            service = _extract_result(detail_resp.json())
            host = _extract_https_host(service)
        if not host:
            msg = f"Could not determine HTTPS endpoint host for service {service_id}"
            raise RuntimeError(msg)

        sql_secret = created_secret or env.get("CLICKHOUSE_PASSWORD", "").strip()
        if not sql_secret:
            sql_secret = rotate_or_mint_password(client, org_id, service_id)

    env_updates = {
        "CLICKHOUSE_HOST": host,
        "CLICKHOUSE_HTTP_PORT": "8443",
        "CLICKHOUSE_USER": "default",
        "CLICKHOUSE_PASSWORD": sql_secret,
        "CLICKHOUSE_SECURE": "true",
    }
    # Preserve Control Plane keys if they only existed in ../local.env.
    existing_env = parse_env_file(ENV_PATH)
    if "CLICKHOUSE_API_KEY_ID" not in existing_env and key_id:
        env_updates["CLICKHOUSE_API_KEY_ID"] = key_id
    if "CLICKHOUSE_API_KEY_SECRET" not in existing_env and key_secret:
        env_updates["CLICKHOUSE_API_KEY_SECRET"] = key_secret

    upsert_env_keys(ENV_PATH, env_updates)
    print(f"[ch_bootstrap] Updated {ENV_PATH.name} with CLICKHOUSE_HOST={host} (port=8443, secure=true).")

    warmup_select_one(host=host, port=8443, user="default", secret=sql_secret)
    print("[ch_bootstrap] ClickHouse Cloud bootstrap complete.")
    return 0


if __name__ == "__main__":
    cli_args = parse_args()
    raise SystemExit(bootstrap(allow_ip=cli_args.allow_ip))

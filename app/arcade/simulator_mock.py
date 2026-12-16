# app/arcade/simulator_mock.py
"""MOCK game reader for demos: no hardware involved.

A real reader on a game machine signs each Device API request with its own HMAC
secret. For the demo, the server plays that reader: it decrypts the linked device's
secret, signs a v2 request exactly as firmware would, and sends it through the real
Device API in-process. The charge therefore passes the same signature, replay and
ledger checks as hardware traffic, and the device secret never reaches a browser.

Only active when ``ARCADE_SIMULATOR_ENABLED=true``; production refuses to start with it.
"""

import json
import secrets
import time
from typing import Any

from fastapi import FastAPI
import httpx

from app.core.config import settings
from app.core.domain_errors import ServiceUnavailableError
from app.core.security import build_device_signature_v2, decrypt_device_secret
from app.models.device.device import Device

MOCK_READER_BASE_URL = "http://mock-reader.arcade.internal"


def mock_signed_headers(device: Device, *, method: str, path: str, body: bytes) -> dict[str, str]:
    """Build the HMAC v2 headers a physical reader would send."""
    if device.hmac_secret_encrypted is None:
        raise ServiceUnavailableError("Game reader has no credentials; rotate them first")
    secret = decrypt_device_secret(device.hmac_secret_encrypted)
    timestamp = str(int(time.time()))
    nonce = secrets.token_hex(16)
    signature = build_device_signature_v2(
        secret=secret,
        method=method,
        path=path,
        device_id=str(device.id),
        timestamp=timestamp,
        nonce=nonce,
        body=body,
    )
    return {
        "Content-Type": "application/json",
        "X-Device-Id": str(device.id),
        "X-Device-Timestamp": timestamp,
        "X-Device-Nonce": nonce,
        "X-Device-Signature": signature,
        "X-Device-Signature-Version": "2",
    }


async def mock_reader_charge(
    app: FastAPI, device: Device, payload: dict[str, Any]
) -> httpx.Response:
    """Send a signed ``POST /payment/charge`` as the given mock reader."""
    if not settings.arcade_simulator_enabled:
        raise ServiceUnavailableError("Arcade simulator is disabled (ARCADE_SIMULATOR_ENABLED)")
    path = f"{settings.device_api_prefix}/payment/charge"
    body = json.dumps(payload, separators=(",", ":")).encode()
    headers = mock_signed_headers(device, method="POST", path=path, body=body)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=MOCK_READER_BASE_URL) as client:
        return await client.post(path, content=body, headers=headers)

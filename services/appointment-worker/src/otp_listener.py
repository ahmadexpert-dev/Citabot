import hashlib
import hmac
import re
from typing import Annotated

import redis.asyncio as redis
from fastapi import FastAPI, Header, HTTPException, Request

from .config import settings

app = FastAPI(title="citabot-otp-listener")
_redis = redis.from_url(settings.redis_url, decode_responses=True)

OTP_TTL_SECONDS = 600


def _otp_key(phone: str) -> str:
    return f"otp:{phone.strip()}"


def _verify_signature(raw_body: bytes, signature: str | None, token: str | None) -> bool:
    # Forwarder apps vary: some can compute an HMAC over the raw body, others
    # can only attach a static shared-secret header/token. Accept either.
    if signature:
        expected = hmac.new(settings.otp_webhook_secret.encode(), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)
    if token:
        return hmac.compare_digest(token, settings.otp_webhook_secret)
    return False


@app.post("/webhooks/sms")
async def receive_sms(
    request: Request,
    x_webhook_signature: Annotated[str | None, Header()] = None,
    x_webhook_token: Annotated[str | None, Header()] = None,
):
    raw_body = await request.body()
    if not _verify_signature(raw_body, x_webhook_signature, x_webhook_token):
        raise HTTPException(status_code=401, detail="invalid webhook signature")

    payload = await request.json()
    to_number = payload.get("to")
    body = payload.get("body", "")
    if not to_number or not body:
        raise HTTPException(status_code=400, detail="missing 'to' or 'body'")

    match = re.search(settings.otp_extraction_regex, body)
    if not match:
        return {"stored": False, "reason": "no OTP pattern matched"}

    otp_code = match.group(1)
    await _redis.set(_otp_key(to_number), otp_code, ex=OTP_TTL_SECONDS)
    return {"stored": True}


async def wait_for_otp(phone: str, timeout_seconds: float) -> str | None:
    import asyncio

    key = _otp_key(phone)
    elapsed = 0.0
    poll_interval = 1.0
    while elapsed < timeout_seconds:
        value = await _redis.get(key)
        if value:
            await _redis.delete(key)
            return value
        await asyncio.sleep(poll_interval)
        elapsed += poll_interval
    return None

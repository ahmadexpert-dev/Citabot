import asyncio
import base64

import httpx

IN_URL = "https://2captcha.com/in.php"
RES_URL = "https://2captcha.com/res.php"


class CaptchaSolveError(RuntimeError):
    pass


class TwoCaptchaImageSolver:
    """Solves simple image/text CAPTCHAs via the 2Captcha API."""

    def __init__(self, api_key: str, poll_interval_seconds: float = 5.0, timeout_seconds: float = 120.0):
        self._api_key = api_key
        self._poll_interval = poll_interval_seconds
        self._timeout = timeout_seconds

    async def solve(self, image_bytes: bytes) -> str:
        async with httpx.AsyncClient(timeout=30.0) as client:
            captcha_id = await self._submit(client, image_bytes)
            return await self._poll(client, captcha_id)

    async def _submit(self, client: httpx.AsyncClient, image_bytes: bytes) -> str:
        body = base64.b64encode(image_bytes).decode("ascii")
        resp = await client.post(
            IN_URL,
            data={"key": self._api_key, "method": "base64", "body": body, "json": 1},
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") != 1:
            raise CaptchaSolveError(f"2Captcha submission failed: {payload.get('request')}")
        return payload["request"]

    async def _poll(self, client: httpx.AsyncClient, captcha_id: str) -> str:
        elapsed = 0.0
        while elapsed < self._timeout:
            await asyncio.sleep(self._poll_interval)
            elapsed += self._poll_interval
            resp = await client.get(
                RES_URL,
                params={"key": self._api_key, "action": "get", "id": captcha_id, "json": 1},
            )
            resp.raise_for_status()
            payload = resp.json()
            if payload.get("status") == 1:
                return payload["request"]
            if payload.get("request") != "CAPCHA_NOT_READY":
                raise CaptchaSolveError(f"2Captcha solve failed: {payload.get('request')}")
        raise CaptchaSolveError("Timed out waiting for 2Captcha solution")

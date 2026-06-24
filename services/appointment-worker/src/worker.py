import asyncio
import itertools
from typing import Any, Callable

import httpx
from playwright.async_api import async_playwright
from playwright_stealth import stealth_async

from .captcha_solver import TwoCaptchaImageSolver
from .config import settings
from .portal_adapter import PortalAdapter, load_config


class ProxyPool:
    """Round-robins proxy URLs fetched from PROXY_POOL_URL (expects a JSON list of proxy URL strings)."""

    def __init__(self, proxy_pool_url: str | None):
        self._proxy_pool_url = proxy_pool_url
        self._cycle: itertools.cycle | None = None

    async def _load(self) -> None:
        if not self._proxy_pool_url or self._cycle is not None:
            return
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(self._proxy_pool_url)
            resp.raise_for_status()
            proxies = resp.json()
        if not proxies:
            raise RuntimeError("Proxy pool returned no proxies")
        self._cycle = itertools.cycle(proxies)

    async def next(self) -> str | None:
        if not self._proxy_pool_url:
            return None
        await self._load()
        assert self._cycle is not None
        return next(self._cycle)


_proxy_pool = ProxyPool(settings.proxy_pool_url)
_concurrency_limit = asyncio.Semaphore(settings.bot_concurrent_sessions)


async def run_booking(
    applicant: dict[str, Any], on_log: Callable[[str], None] | None = None
) -> dict[str, Any]:
    log = on_log or (lambda _: None)
    async with _concurrency_limit:
        config = load_config(settings.target_site_config_path)
        captcha_solver = TwoCaptchaImageSolver(
            api_key=settings.captcha_api_key,
            poll_interval_seconds=settings.captcha_poll_interval_seconds,
            timeout_seconds=settings.captcha_timeout_seconds,
        )
        adapter = PortalAdapter(config, captcha_solver, settings.auto_consent)

        proxy_url = await _proxy_pool.next()
        proxy_kwargs = {"server": proxy_url} if proxy_url else None
        if proxy_url:
            log(f"Using proxy {proxy_url}")

        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=settings.headless, proxy=proxy_kwargs)
            try:
                page = await browser.new_page()
                if settings.stealth_enabled:
                    await stealth_async(page)
                await adapter.run(page, applicant, settings.otp_wait_timeout_seconds, on_log=log)
                log("Booking flow finished")
                return {"status": "completed", "final_url": page.url}
            finally:
                await browser.close()

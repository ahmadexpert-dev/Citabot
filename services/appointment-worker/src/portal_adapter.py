import json
from pathlib import Path
from typing import Any, Callable, Literal

from playwright.async_api import Page
from pydantic import BaseModel

from .captcha_solver import TwoCaptchaImageSolver
from .otp_listener import wait_for_otp


class Step(BaseModel):
    type: Literal[
        "navigate",
        "fill",
        "select_option",
        "click",
        "check",
        "wait_for_selector",
        "solve_image_captcha",
        "enter_otp",
    ]
    selector: str | None = None
    value_from: str | None = None
    image_selector: str | None = None
    input_selector: str | None = None
    submit_selector: str | None = None
    phone_from: str | None = None
    requires_consent: bool = False


class TargetSiteConfig(BaseModel):
    target_url: str
    steps: list[Step]


def load_config(path: Path) -> TargetSiteConfig:
    data = json.loads(path.read_text())
    return TargetSiteConfig.model_validate(data)


def _resolve(applicant: dict[str, Any], dotted_path: str) -> Any:
    value: Any = applicant
    for part in dotted_path.split("."):
        value = value[part]
    return value


def _describe(step: Step) -> str:
    if step.type == "fill":
        return f"Filling '{step.selector}' from applicant.{step.value_from}"
    if step.type == "select_option":
        return f"Selecting '{step.selector}' from applicant.{step.value_from}"
    if step.type == "solve_image_captcha":
        return "Solving image CAPTCHA via 2Captcha"
    if step.type == "enter_otp":
        return f"Waiting for OTP on applicant.{step.phone_from}"
    if step.type == "click":
        return f"Clicking '{step.selector}'"
    if step.type == "check":
        return f"Checking '{step.selector}'"
    if step.type == "wait_for_selector":
        return f"Waiting for '{step.selector}'"
    if step.type == "navigate":
        return f"Navigating to '{step.selector}'"
    return f"Running step: {step.type}"


class PortalAdapter:
    def __init__(self, config: TargetSiteConfig, captcha_solver: TwoCaptchaImageSolver, auto_consent: bool):
        self._config = config
        self._captcha_solver = captcha_solver
        self._auto_consent = auto_consent

    async def run(
        self,
        page: Page,
        applicant: dict[str, Any],
        otp_wait_timeout_seconds: float,
        on_log: Callable[[str], None] | None = None,
    ) -> None:
        log = on_log or (lambda _: None)
        log(f"Navigating to {self._config.target_url}")
        await page.goto(self._config.target_url)
        for step in self._config.steps:
            log(_describe(step))
            await self._run_step(page, step, applicant, otp_wait_timeout_seconds)

    async def _run_step(
        self, page: Page, step: Step, applicant: dict[str, Any], otp_wait_timeout_seconds: float
    ) -> None:
        if step.type == "navigate":
            assert step.selector is not None
            await page.goto(step.selector)

        elif step.type == "fill":
            assert step.selector and step.value_from
            value = _resolve(applicant, step.value_from)
            await page.fill(step.selector, str(value))

        elif step.type == "select_option":
            assert step.selector and step.value_from
            value = _resolve(applicant, step.value_from)
            await page.select_option(step.selector, str(value))

        elif step.type == "click":
            assert step.selector is not None
            await page.click(step.selector)

        elif step.type == "check":
            if step.requires_consent and not self._auto_consent:
                raise RuntimeError(
                    f"Step requires AUTO_CONSENT=true to check '{step.selector}' automatically"
                )
            assert step.selector is not None
            await page.check(step.selector)

        elif step.type == "wait_for_selector":
            assert step.selector is not None
            await page.wait_for_selector(step.selector)

        elif step.type == "solve_image_captcha":
            assert step.image_selector and step.input_selector and step.submit_selector
            image_element = await page.wait_for_selector(step.image_selector)
            image_bytes = await image_element.screenshot()
            answer = await self._captcha_solver.solve(image_bytes)
            await page.fill(step.input_selector, answer)
            await page.click(step.submit_selector)

        elif step.type == "enter_otp":
            assert step.phone_from and step.input_selector and step.submit_selector
            phone = _resolve(applicant, step.phone_from)
            otp_code = await wait_for_otp(str(phone), otp_wait_timeout_seconds)
            if otp_code is None:
                raise RuntimeError(f"Timed out waiting for OTP on {phone}")
            await page.fill(step.input_selector, otp_code)
            await page.click(step.submit_selector)

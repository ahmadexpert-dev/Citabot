import httpx
import pytest
import respx

from src.captcha_solver import CaptchaSolveError, TwoCaptchaImageSolver


@pytest.mark.asyncio
@respx.mock
async def test_solve_returns_answer_after_polling():
    respx.post("https://2captcha.com/in.php").mock(
        return_value=httpx.Response(200, json={"status": 1, "request": "CAPTCHA123"})
    )
    respx.get("https://2captcha.com/res.php").mock(
        side_effect=[
            httpx.Response(200, json={"status": 0, "request": "CAPCHA_NOT_READY"}),
            httpx.Response(200, json={"status": 1, "request": "ab12cd"}),
        ]
    )

    solver = TwoCaptchaImageSolver(api_key="test-key", poll_interval_seconds=0.01, timeout_seconds=5.0)
    answer = await solver.solve(b"fake-image-bytes")

    assert answer == "ab12cd"


@pytest.mark.asyncio
@respx.mock
async def test_solve_raises_on_submission_error():
    respx.post("https://2captcha.com/in.php").mock(
        return_value=httpx.Response(200, json={"status": 0, "request": "ERROR_ZERO_BALANCE"})
    )

    solver = TwoCaptchaImageSolver(api_key="test-key")
    with pytest.raises(CaptchaSolveError, match="ERROR_ZERO_BALANCE"):
        await solver.solve(b"fake-image-bytes")


@pytest.mark.asyncio
@respx.mock
async def test_solve_times_out():
    respx.post("https://2captcha.com/in.php").mock(
        return_value=httpx.Response(200, json={"status": 1, "request": "CAPTCHA123"})
    )
    respx.get("https://2captcha.com/res.php").mock(
        return_value=httpx.Response(200, json={"status": 0, "request": "CAPCHA_NOT_READY"})
    )

    solver = TwoCaptchaImageSolver(api_key="test-key", poll_interval_seconds=0.01, timeout_seconds=0.03)
    with pytest.raises(CaptchaSolveError, match="Timed out"):
        await solver.solve(b"fake-image-bytes")

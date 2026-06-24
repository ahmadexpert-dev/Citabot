import hashlib
import hmac

from src.config import settings
from src.otp_listener import _verify_signature


def test_verify_signature_accepts_valid_hmac():
    body = b'{"to": "+15551234567", "body": "Your code is 482913"}'
    signature = hmac.new(settings.otp_webhook_secret.encode(), body, hashlib.sha256).hexdigest()

    assert _verify_signature(body, signature, None) is True


def test_verify_signature_rejects_invalid_hmac():
    body = b'{"to": "+15551234567", "body": "Your code is 482913"}'

    assert _verify_signature(body, "deadbeef", None) is False


def test_verify_signature_accepts_valid_static_token():
    body = b'{"to": "+15551234567", "body": "Your code is 482913"}'

    assert _verify_signature(body, None, settings.otp_webhook_secret) is True


def test_verify_signature_rejects_missing_credentials():
    body = b'{"to": "+15551234567", "body": "Your code is 482913"}'

    assert _verify_signature(body, None, None) is False

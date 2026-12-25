"""SMS sender parsing of the SIM7600 (app/services/gsm_service.py)."""

import pytest

from app.services.gsm_service import _normalize_sms_number, is_phone_number


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Alphanumeric senders come as concatenated decimal character codes
        ("7779847386", "MOTIV"),
        ("84456697110107", "T-Bank"),
        ("6510810297456697110107", "Alfa-Bank"),
        # UCS2 hex (AT+CSCS="UCS2")
        ("004D004F0054004900560020", "MOTIV"),
        ("002B00370039003000340035003400360030003300340036", "+79045460346"),
        # Phone numbers
        ("+79045460346", "+79045460346"),
        ("79045460346", "+79045460346"),
        ("89045460346", "+79045460346"),
        # Short service numbers stay as they are (not UCS2, not "+")
        ("0500", "0500"),
        ("900", "900"),
        ("", "unknown"),
    ],
)
def test_normalize_sms_number(raw: str, expected: str) -> None:
    assert _normalize_sms_number(raw) == expected


def test_alphanumeric_sender_is_not_a_phone() -> None:
    # An auto-reply to "+7779847386" would reach a stranger instead of MOTIV
    assert not is_phone_number(_normalize_sms_number("7779847386"))
    assert is_phone_number(_normalize_sms_number("79045460346"))

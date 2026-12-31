"""Check credential identity and lifecycle without services or real secrets."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import pytest

from week4.auth import InvalidTokenError, TOKEN_PATTERN, TokenRecord, generate_token, hash_token, verify_token

# Public dummy inputs, never credentials for an account or running application.
DUMMY_TOKEN = "A" * 43
OTHER_TOKEN = "B" * 43
NOW = datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc)


@pytest.fixture
def record():
    return TokenRecord(
        user_id="linh", token_hash=sha256(DUMMY_TOKEN.encode("ascii")).hexdigest(),
        expires_at=NOW + timedelta(hours=1),
    )


def test_generated_token_has_our_format_and_hash_is_not_the_credential():
    token = generate_token()
    assert TOKEN_PATTERN.fullmatch(token) is not None
    digest = hash_token(token)
    assert digest == sha256(token.encode("ascii")).hexdigest()
    with pytest.raises(InvalidTokenError):
        hash_token(digest)


def test_valid_token_returns_trusted_user_id(record):
    assert verify_token(DUMMY_TOKEN, record, NOW) == "linh"


@pytest.mark.parametrize("stored", [False, True])
def test_unknown_or_wrong_token_is_rejected(record, stored):
    with pytest.raises(InvalidTokenError, match="^Invalid or inactive token\\.$"):
        verify_token(OTHER_TOKEN, record if stored else None, NOW)


@pytest.mark.parametrize("token", [None, "", "short", "A" * 42, "A" * 44,
                                  "!" * 43, "é" * 43, "A" * 42 + "\n"])
def test_malformed_token_is_rejected_without_echoing_input(record, token):
    with pytest.raises(InvalidTokenError) as caught:
        verify_token(token, record, NOW)
    assert str(caught.value) == "Invalid or inactive token."


@pytest.mark.parametrize("offset", [timedelta(0), timedelta(microseconds=1)])
def test_token_is_invalid_at_and_after_expiry(record, offset):
    with pytest.raises(InvalidTokenError):
        verify_token(DUMMY_TOKEN, record, record.expires_at + offset)


def test_token_is_valid_just_before_expiry(record):
    assert verify_token(DUMMY_TOKEN, record, record.expires_at - timedelta(microseconds=1)) == "linh"


def test_expiry_compares_instants_across_timezones(record):
    bangkok = timezone(timedelta(hours=7))
    with pytest.raises(InvalidTokenError):
        verify_token(DUMMY_TOKEN, record, record.expires_at.astimezone(bangkok))


def test_revocation_denies_a_previously_valid_token(record):
    assert verify_token(DUMMY_TOKEN, record, NOW) == "linh"
    revoked = replace(record, revoked_at=NOW)
    with pytest.raises(InvalidTokenError):
        verify_token(DUMMY_TOKEN, revoked, NOW)


def test_verification_rejects_time_without_timezone(record):
    with pytest.raises(ValueError, match="timezone"):
        verify_token(DUMMY_TOKEN, record, NOW.replace(tzinfo=None))


@pytest.mark.parametrize("changes", [
    {"user_id": " "}, {"token_hash": "not-a-digest"},
    {"expires_at": NOW.replace(tzinfo=None)},
])
def test_invalid_stored_record_fails_instead_of_authenticating(record, changes):
    with pytest.raises(ValueError, match="Stored token record"):
        verify_token(DUMMY_TOKEN, replace(record, **changes), NOW)

from __future__ import annotations

CUSTOMER_AUTH_SECRET_MIN_LENGTH = 16

_FORBIDDEN_PLACEHOLDER_VALUES = {
    "dev-change-me",
}

_WEAK_CUSTOMER_VALUES = {
    "123456",
    "12345678",
    "change-me",
    "changeme",
    "customer-secret",
    "demo-secret",
    "letmein",
    "my-secret-key",
    "password",
    "qwerty",
    "replace-with-a-real-secret",
    "secret",
    "temp-secret",
    "temporary-secret",
    "test-secret",
    "your-secret-here",
}


def get_forbidden_auth_secret_error(secret: str) -> str | None:
    normalized = (secret or "").strip()
    if not normalized:
        return None
    if normalized.lower() in _FORBIDDEN_PLACEHOLDER_VALUES:
        return "AUTH_SECRET_KEY must not use the insecure placeholder value 'dev-change-me'."
    return None


def get_customer_auth_secret_error(secret: str) -> str | None:
    normalized = (secret or "").strip()
    if not normalized:
        return "AUTH_SECRET_KEY is required for customer_local. Demo-only temporary secrets are not allowed."

    placeholder_error = get_forbidden_auth_secret_error(normalized)
    if placeholder_error:
        return placeholder_error

    lowered = normalized.lower()
    if lowered in _WEAK_CUSTOMER_VALUES:
        return "AUTH_SECRET_KEY must not use a placeholder or guessable value for customer_local."
    if len(normalized) < CUSTOMER_AUTH_SECRET_MIN_LENGTH:
        return (
            f"AUTH_SECRET_KEY must be at least {CUSTOMER_AUTH_SECRET_MIN_LENGTH} characters "
            "for customer_local."
        )
    if normalized.isdigit():
        return "AUTH_SECRET_KEY must not be numeric-only for customer_local."
    if len(set(normalized)) < 4:
        return "AUTH_SECRET_KEY must contain enough variation to avoid trivial guessing for customer_local."

    return None

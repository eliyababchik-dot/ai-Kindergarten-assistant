"""Domain-specific exception hierarchy and provider error translation.

This module isolates callers from vendor-specific SDK, HTTP, and transport
exceptions (such as OpenAI, Ollama, httpx, or Pydantic validation errors) by
translating them into stable application-level exceptions with clear Hebrew
error messages.
"""

import json
import socket
from typing import Any, Optional, Tuple, Type

from pydantic import ValidationError

try:
    import openai as _openai
except ImportError:  # pragma: no cover
    _openai = None  # type: ignore

try:
    import httpx as _httpx
except ImportError:  # pragma: no cover
    _httpx = None  # type: ignore


class DialogueServiceError(Exception):
    """Base domain exception for all smart dialogue service failures."""


class DialogueConnectionError(DialogueServiceError):
    """Raised when the LLM server is unreachable, offline, or times out."""


class DialogueAuthenticationError(DialogueServiceError):
    """Raised when API credentials are missing, expired, or invalid (e.g., HTTP 401)."""


class DialogueRateLimitError(DialogueServiceError):
    """Raised when the LLM provider quota or rate limit is exceeded (e.g., HTTP 429)."""


class DialogueResponseError(DialogueServiceError):
    """Raised when the LLM returns empty, malformed, or schema-invalid output."""


def _collect_types(*candidates: Optional[Any]) -> Tuple[Type[BaseException], ...]:
    """Filter out unavailable optional exception types into a tuple for isinstance."""
    valid = []
    for item in candidates:
        if isinstance(item, type) and issubclass(item, BaseException):
            valid.append(item)
    return tuple(valid)


_AUTH_ERROR_TYPES = _collect_types(
    getattr(_openai, "AuthenticationError", None) if _openai else None,
    getattr(_openai, "PermissionDeniedError", None) if _openai else None,
)

_RATE_LIMIT_ERROR_TYPES = _collect_types(
    getattr(_openai, "RateLimitError", None) if _openai else None,
)

_CONNECTION_ERROR_TYPES = _collect_types(
    ConnectionError,
    TimeoutError,
    socket.timeout,
    getattr(_openai, "APIConnectionError", None) if _openai else None,
    getattr(_openai, "APITimeoutError", None) if _openai else None,
    getattr(_httpx, "ConnectError", None) if _httpx else None,
    getattr(_httpx, "TimeoutException", None) if _httpx else None,
    getattr(_httpx, "NetworkError", None) if _httpx else None,
    getattr(_httpx, "RemoteProtocolError", None) if _httpx else None,
)

_RESPONSE_ERROR_TYPES = _collect_types(
    ValidationError,
    json.JSONDecodeError,
    ValueError,
    getattr(_openai, "APIResponseValidationError", None) if _openai else None,
    getattr(_openai, "LengthFinishReasonError", None) if _openai else None,
    getattr(_openai, "ContentFilterFinishReasonError", None) if _openai else None,
)


def _extract_status_code(exc: Exception) -> Optional[int]:
    """Safely extract an HTTP status code from an exception or its response object."""
    status = getattr(exc, "status_code", None)
    if status is None:
        response = getattr(exc, "response", None)
        if response is not None:
            status = getattr(response, "status_code", None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def translate_provider_error(exc: Exception) -> DialogueServiceError:
    """Translate any provider, SDK, or transport exception into a DialogueServiceError.

    If ``exc`` is already an instance of ``DialogueServiceError``, it is returned
    unchanged. Otherwise, inspects the exception type, HTTP status code, and
    message to return the closest domain exception with a clear Hebrew message.
    """
    if isinstance(exc, DialogueServiceError):
        return exc

    status_code = _extract_status_code(exc)
    exc_name = type(exc).__name__.lower()
    exc_msg = str(exc).lower()
    combined = f"{exc_name} {exc_msg}"

    # 1. Authentication / authorization errors
    if (
        isinstance(exc, _AUTH_ERROR_TYPES)
        or status_code in (401, 403)
        or any(
            kw in combined
            for kw in (
                "authentication",
                "unauthorized",
                "invalid_api_key",
                "invalid api key",
                "incorrect api key",
                "api key",
                "permission denied",
                "permissiondenied",
                "401",
                "403",
            )
        )
    ):
        return DialogueAuthenticationError(
            "שגיאת אימות מול שירות הבינה המלאכותית: פרטי ההתחברות חסרים או שגויים."
        )

    # 2. Quota / rate-limit errors
    if (
        isinstance(exc, _RATE_LIMIT_ERROR_TYPES)
        or status_code == 429
        or any(
            kw in combined
            for kw in (
                "ratelimit",
                "rate limit",
                "rate_limit",
                "too many requests",
                "quota",
                "429",
            )
        )
    ):
        return DialogueRateLimitError(
            "חריגה ממכסת הבקשות של שירות הבינה המלאכותית (Rate Limit). יש לנסות שוב מאוחר יותר."
        )

    # 3. Network / connection / timeout errors
    if (
        isinstance(exc, _CONNECTION_ERROR_TYPES)
        or status_code in (408, 502, 503, 504)
        or any(
            kw in combined
            for kw in (
                "connection",
                "connecterror",
                "timeout",
                "timed out",
                "unreachable",
                "offline",
                "network",
                "refused",
                "dns",
                "502",
                "503",
                "504",
            )
        )
    ):
        return DialogueConnectionError(
            "לא ניתן להתחבר לשרת הבינה המלאכותית או שהחיבור פג תוקף. אנא ודא שהשרת זמין ונסה שנית."
        )

    # 4. Empty, malformed, or schema-invalid LLM response errors
    if (
        isinstance(exc, _RESPONSE_ERROR_TYPES)
        or status_code == 422
        or any(
            kw in combined
            for kw in (
                "validation",
                "json",
                "schema",
                "malformed",
                "empty response",
                "invalid response",
                "parse",
            )
        )
    ):
        return DialogueResponseError(
            "התקבלה תשובה ריקה, פגומה או שאינה תואמת למבנה הנתונים הנדרש משירות הבינה המלאכותית."
        )

    # 5. Generic fallback
    return DialogueServiceError(
        "אירעה שגיאה כללית בשירות השיח החכם. אנא נסה שנית מאוחר יותר."
    )


__all__ = [
    "DialogueServiceError",
    "DialogueConnectionError",
    "DialogueAuthenticationError",
    "DialogueRateLimitError",
    "DialogueResponseError",
    "translate_provider_error",
]

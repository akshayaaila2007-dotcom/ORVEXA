"""One shared HTTP helper so every integration handles timeouts / errors the same way."""
from __future__ import annotations

import time
from typing import Any

import requests

from config import get_settings

BACKOFF_SECONDS = 0.8


class ServiceError(Exception):
    """Raised for any external-service problem with a user-friendly message."""

    def __init__(self, message: str, provider: str = "", status: int | None = None):
        super().__init__(message)
        self.provider = provider
        self.status = status


class NotConfiguredError(ServiceError):
    """Raised when an optional API key is missing."""


def request_json(method: str, url: str, provider: str, *, params: dict | None = None,
                 json_body: Any = None, data: Any = None, headers: dict | None = None,
                 timeout: float | None = None, retries: int = 1) -> Any:
    settings = get_settings()
    timeout = timeout or settings.request_timeout
    hdrs = {"User-Agent": settings.user_agent, **(headers or {})}
    last: ServiceError | None = None
    for attempt in range(retries + 1):
        try:
            resp = requests.request(method, url, params=params, json=json_body, data=data,
                                    headers=hdrs, timeout=timeout)
        except requests.Timeout:
            last = ServiceError(f"{provider}: request timed out after {timeout:g}s.", provider)
        except requests.ConnectionError:
            last = ServiceError(f"{provider}: network error - check your internet connection.", provider)
        except requests.RequestException as exc:  # pragma: no cover - unusual failures
            last = ServiceError(f"{provider}: request failed ({exc.__class__.__name__}).", provider)
        else:
            code = resp.status_code
            if code in (401, 403):
                raise ServiceError(f"{provider}: authentication failed (HTTP {code}). Check your API key.", provider, code)
            if code == 429 or code >= 500:
                last = ServiceError(f"{provider}: service busy or rate-limited (HTTP {code}).", provider, code)
            elif code >= 400:
                snippet = (resp.text or "")[:160].replace("\n", " ")
                raise ServiceError(f"{provider}: HTTP {code} - {snippet}", provider, code)
            else:
                try:
                    return resp.json()
                except ValueError:
                    raise ServiceError(f"{provider}: returned invalid JSON.", provider, code) from None
        if attempt < retries:
            time.sleep(BACKOFF_SECONDS * (attempt + 1))
    assert last is not None
    raise last

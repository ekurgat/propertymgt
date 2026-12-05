"""Safaricom Daraja HTTP calls: OAuth token and C2B URL registration.

Tests replace `client()` with an httpx.MockTransport client, so nothing here hits the network.
Credentials and access tokens are never logged or returned to callers.
"""

import httpx

from app.errors import DomainError

BASE_URLS = {
    "sandbox": "https://sandbox.safaricom.co.ke",
    "production": "https://api.safaricom.co.ke",
}
TIMEOUT = httpx.Timeout(20.0, connect=10.0)


def client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT)


def _message(r: httpx.Response) -> str:
    """Daraja's own error text (no secrets in it), for the admin; at most 300 characters."""
    try:
        body = r.json()
    except ValueError:
        return f"HTTP {r.status_code}"
    if isinstance(body, dict):
        for k in ("errorMessage", "ResponseDescription", "error_description", "error"):
            if isinstance(body.get(k), str) and body[k].strip():
                return body[k].strip()[:300]
    return f"HTTP {r.status_code}"


def register_urls(*, environment: str, consumer_key: str, consumer_secret: str,
                  shortcode: str, confirmation_url: str, validation_url: str) -> str:
    """OAuth (client credentials) then POST /mpesa/c2b/v1/registerurl. Returns Daraja's
    ResponseDescription. 502 mpesa_unreachable (network/timeout), mpesa_auth_failed (OAuth
    refused), mpesa_register_failed (registration refused; `message` carries Daraja's text)."""
    base = BASE_URLS[environment]
    with client() as http:
        try:
            r = http.get(f"{base}/oauth/v1/generate",
                         params={"grant_type": "client_credentials"},
                         auth=(consumer_key, consumer_secret))
        except httpx.HTTPError as e:
            raise DomainError(502, "mpesa_unreachable") from e
        token = None
        if r.status_code == 200:
            try:
                token = r.json().get("access_token")
            except (ValueError, AttributeError):
                token = None
        if not token:
            raise DomainError(502, "mpesa_auth_failed", message=_message(r))
        try:
            r = http.post(f"{base}/mpesa/c2b/v1/registerurl",
                          headers={"Authorization": f"Bearer {token}"},
                          json={"ShortCode": shortcode, "ResponseType": "Completed",
                                "ConfirmationURL": confirmation_url,
                                "ValidationURL": validation_url})
        except httpx.HTTPError as e:
            raise DomainError(502, "mpesa_unreachable") from e
        if r.status_code != 200:
            raise DomainError(502, "mpesa_register_failed", message=_message(r))
        return _message(r) if r.content else "Success"

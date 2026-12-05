"""Shared helpers for the local dev scripts (smoke_e2e.py, seed_demo.py).

A thin httpx client that behaves like the frontend's `api()` (frontend/src/api/client.ts):
cookies kept per client, the `tenms_csrf` cookie echoed in `X-CSRF-Token` on unsafe methods.
Credentials come from the environment or backend/.env and are never printed.
"""

import json
import os
import re
import time
from pathlib import Path
from typing import Any

import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"
OUTBOX = BACKEND_DIR / "storage" / "dev_outbox.jsonl"  # app.emailer._dev_outbox (ENV=dev)
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class ApiFailure(Exception):
    def __init__(self, method: str, path: str, status: int, body: str) -> None:
        super().__init__(f"{method} {path} -> {status}: {body[:300]}")
        self.status = status
        self.body = body


class Api:
    def __init__(self, base_url: str) -> None:
        self.http = httpx.Client(base_url=base_url.rstrip("/"), timeout=60)

    def close(self) -> None:
        self.http.close()

    def _csrf(self) -> str | None:
        for c in self.http.cookies.jar:
            if c.name == "tenms_csrf":
                return c.value
        return None

    def request(self, method: str, path: str, *, json_body: Any = None, files=None,
                expect: int | tuple[int, ...] = (200, 201, 204)) -> httpx.Response:
        headers = {}
        if method.upper() in UNSAFE and (token := self._csrf()):
            headers["X-CSRF-Token"] = token
        res = self.http.request(method, f"/api{path}", json=json_body, files=files,
                                headers=headers)
        ok = (expect,) if isinstance(expect, int) else expect
        if res.status_code not in ok:
            raise ApiFailure(method, path, res.status_code, res.text)
        return res

    def get(self, path: str, **kw) -> Any:
        res = self.request("GET", path, **kw)
        return res.json() if res.content else None

    def post(self, path: str, body: Any = None, **kw) -> Any:
        res = self.request("POST", path, json_body=body, **kw)
        return res.json() if res.content else None

    def put(self, path: str, body: Any = None, **kw) -> Any:
        res = self.request("PUT", path, json_body=body, **kw)
        return res.json() if res.content else None

    def patch(self, path: str, body: Any = None, **kw) -> Any:
        res = self.request("PATCH", path, json_body=body, **kw)
        return res.json() if res.content else None

    def login(self, email: str, password: str) -> dict:
        return self.post("/auth/login", {"email": email, "password": password})


# ------------------------------------------------------------------ .env

def read_env() -> dict[str, str]:
    """KEY=VALUE pairs of backend/.env. Commented `# KEY=VALUE` lines are included too (the
    dev walkthrough accounts are kept as comments there); real lines win."""
    out: dict[str, str] = {}
    commented: dict[str, str] = {}
    if not ENV_FILE.exists():
        return out
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*(#\s*)?([A-Z][A-Z0-9_]*)\s*=\s*(.*?)\s*$", line)
        if not m:
            continue
        (commented if m.group(1) else out)[m.group(2)] = m.group(3)
    return {**commented, **out}


def platform_admin() -> tuple[str, str]:
    """Platform admin credentials: TENMS_PLATFORM_ADMIN_EMAIL / _PASSWORD from the
    environment, else backend/.env `DEV_PLATFORM_ADMIN=<email> / <password>`."""
    email = os.environ.get("TENMS_PLATFORM_ADMIN_EMAIL")
    password = os.environ.get("TENMS_PLATFORM_ADMIN_PASSWORD")
    if email and password:
        return email, password
    raw = read_env().get("DEV_PLATFORM_ADMIN", "")
    if " / " in raw:
        email, password = (p.strip() for p in raw.split(" / ", 1))
        if email and password:
            return email, password
    raise SystemExit("Platform admin credentials not found: set TENMS_PLATFORM_ADMIN_EMAIL and "
                     "TENMS_PLATFORM_ADMIN_PASSWORD, or DEV_PLATFORM_ADMIN in backend/.env.")


def set_env_values(values: dict[str, str]) -> None:
    """Write KEY=VALUE lines into backend/.env, replacing existing (uncommented) keys."""
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    kept = [ln for ln in lines
            if not any(re.match(rf"^\s*{k}\s*=", ln) for k in values)]
    if kept and kept[-1].strip():
        kept.append("")
    kept += [f"{k}={v}" for k, v in values.items()]
    ENV_FILE.write_text("\n".join(kept) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ dev outbox

def outbox_mark() -> int:
    """Current size of the dev outbox; pass to `invitation_token` to only see newer mail."""
    return OUTBOX.stat().st_size if OUTBOX.exists() else 0


def invitation_token(email: str, since: int, timeout: float = 10.0) -> str:
    """The token of the newest invitation link emailed to `email` after `since` (the dev
    outbox is written by the API process after the response, so poll briefly)."""
    deadline = time.monotonic() + timeout
    while True:
        if OUTBOX.exists():
            with OUTBOX.open("rb") as f:
                f.seek(since)
                tail = f.read().decode("utf-8")
            tokens = [m.group(1) for line in tail.splitlines() if line.strip()
                      for msg in [json.loads(line)] if msg["to"] == email
                      for m in [re.search(r"/invite/([A-Za-z0-9_\-]+)", msg["body"])] if m]
            if tokens:
                return tokens[-1]
        if time.monotonic() > deadline:
            raise SystemExit(f"No invitation email found in {OUTBOX} (is the server running "
                             "with ENV=dev and EMAIL_BACKEND=console?)")
        time.sleep(0.2)

"""Transactional email outbox: emails are queued in the request transaction and delivered
after commit, with retries (1, 5, 15, 60, 240 min) and a final 'failed' after 6 attempts."""

import logging
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.crypto import decrypt
from app.db import platform_engine
from app.emailer import ConsoleEmailSender, get_email_sender
from app.errors import DomainError
from app.jobs import email_outbox
from app.main import app
from app.staff import router as staff_router
from tests.factories import add_membership, login, make_company, make_user

SCHEDULE_MIN = [1, 5, 15, 60, 240]


class FailingSender(ConsoleEmailSender):
    def send(self, to, subject, body):
        raise ConnectionRefusedError("smtp down")


@pytest.fixture
def use_sender():
    """Override the request's email backend; returns a setter."""
    def set_(s):
        app.dependency_overrides[get_email_sender] = lambda: s
        return s
    yield set_
    app.dependency_overrides.pop(get_email_sender, None)


@pytest.fixture
def admin(owner_engine, client):
    with owner_engine.begin() as c:
        cid = make_company(c, "Acme")
        uid = make_user(c, "admin@acme.co.ke")
        add_membership(c, cid, uid, "company_admin")
    login(client, "admin@acme.co.ke")
    return cid


def _invite(client, email="tom@acme.co.ke"):
    return client.post("/api/staff/invitations",
                       json={"email": email, "full_name": "Tom", "role": "company_staff"})


def _rows(owner_engine):
    with owner_engine.connect() as c:
        return c.execute(text(
            "select id, company_id, to_addr, subject, body_enc, status, attempts, last_error, "
            "next_attempt_at - now() as wait, sent_at from email_outbox order by id")).all()


def _make_due(owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("update email_outbox set next_attempt_at = now() - interval '1 second' "
                       "where status = 'pending'"))


def _drain(monkeypatch, sender):
    monkeypatch.setattr(email_outbox, "get_email_sender", lambda: sender)
    return email_outbox.drain_outbox(None)


def _about(wait: timedelta, minutes: int) -> bool:
    return abs(wait - timedelta(minutes=minutes)) < timedelta(seconds=30)


def test_queued_email_sent_after_commit(client, admin, owner_engine, use_sender):
    s = use_sender(ConsoleEmailSender())
    assert _invite(client).status_code == 201
    [row] = _rows(owner_engine)
    assert (row.company_id, row.to_addr, row.subject, row.status, row.attempts) == (
        admin, "tom@acme.co.ke", "You have been invited to TenMS", "sent", 0)
    assert row.body_enc is None and row.sent_at is not None
    assert [(e.to, e.subject) for e in s.sent] == [("tom@acme.co.ke",
                                                    "You have been invited to TenMS")]
    assert "/invite/" in s.sent[0].body


def test_rolled_back_request_sends_nothing(client, admin, owner_engine, use_sender,
                                           monkeypatch):
    s = use_sender(ConsoleEmailSender())
    real = staff_router.create_invitation

    def queue_then_fail(*a, **kw):
        real(*a, **kw)
        raise DomainError(409, "boom")

    monkeypatch.setattr(staff_router, "create_invitation", queue_then_fail)
    assert _invite(client).status_code == 409
    assert _rows(owner_engine) == []
    assert _drain(monkeypatch, s) == (0, 0)
    assert s.sent == []


def test_failed_send_retries_with_backoff(client, admin, owner_engine, use_sender,
                                          monkeypatch):
    use_sender(FailingSender())
    assert _invite(client).status_code == 201  # the request itself succeeds
    [row] = _rows(owner_engine)
    assert (row.status, row.attempts) == ("pending", 1)
    assert row.last_error == "ConnectionRefusedError: smtp down"
    assert _about(row.wait, 1) and row.body_enc is not None

    ok = ConsoleEmailSender()
    assert _drain(monkeypatch, ok) == (0, 0)  # not due yet
    assert ok.sent == []
    _make_due(owner_engine)
    assert _drain(monkeypatch, ok) == (1, 0)
    [row] = _rows(owner_engine)
    assert (row.status, row.attempts, row.body_enc) == ("sent", 1, None)
    assert [e.to for e in ok.sent] == ["tom@acme.co.ke"]


def test_gives_up_after_six_attempts(client, admin, owner_engine, use_sender, monkeypatch,
                                     caplog):
    use_sender(FailingSender())
    assert _invite(client).status_code == 201
    waits = [_rows(owner_engine)[0].wait]
    with caplog.at_level(logging.INFO, logger="app.jobs"):
        for _ in range(5):
            _make_due(owner_engine)
            assert _drain(monkeypatch, FailingSender()) == (0, 1)
            waits.append(_rows(owner_engine)[0].wait)
    assert all(_about(w, m) for w, m in zip(waits[:5], SCHEDULE_MIN, strict=True))
    [row] = _rows(owner_engine)
    assert (row.status, row.attempts, row.body_enc) == ("failed", 6, None)
    assert row.sent_at is None
    gave_up = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(gave_up) == 1 and gave_up[0].name.startswith("app.jobs")
    assert "Hello Tom" not in caplog.text  # never logs the body
    _make_due(owner_engine)
    ok = ConsoleEmailSender()
    assert _drain(monkeypatch, ok) == (0, 0) and ok.sent == []


def test_outbox_claim_skips_locked(client, admin, owner_engine, use_sender, monkeypatch):
    use_sender(FailingSender())
    assert _invite(client).status_code == 201
    _make_due(owner_engine)
    ok = ConsoleEmailSender()
    with platform_engine.connect() as holder:
        holder.exec_driver_sql("select id from email_outbox for update")
        try:
            assert _drain(monkeypatch, ok) == (0, 0)
        finally:
            holder.rollback()
    assert ok.sent == []
    assert _rows(owner_engine)[0].attempts == 1
    assert _drain(monkeypatch, ok) == (1, 0)
    assert len(ok.sent) == 1


def test_password_reset_email_queued_without_company(client, owner_engine, use_sender):
    with owner_engine.begin() as c:
        make_user(c, "tom@acme.co.ke")
    s = use_sender(ConsoleEmailSender())
    r = client.post("/api/auth/password-reset/request", json={"email": "tom@acme.co.ke"})
    assert r.status_code == 204
    [row] = _rows(owner_engine)
    assert (row.company_id, row.status, row.body_enc) == (None, "sent", None)
    assert [e.subject for e in s.sent] == ["Reset your TenMS password"]


def test_body_encrypted_at_rest(client, admin, owner_engine, use_sender):
    use_sender(FailingSender())
    assert _invite(client).status_code == 201
    [row] = _rows(owner_engine)
    assert "Hello Tom" not in row.body_enc and "/invite/" not in row.body_enc
    plain = decrypt(row.body_enc)
    assert plain.startswith("Hello Tom") and "/invite/" in plain


def test_immediate_deliver_only_claims_fresh_rows(client, admin, owner_engine, use_sender):
    use_sender(FailingSender())
    assert _invite(client).status_code == 201  # the after-commit attempt failed: attempts = 1
    [row] = _rows(owner_engine)
    assert row.attempts == 1
    ok = ConsoleEmailSender()
    assert email_outbox.deliver(row.id, ok) is False  # the drain owns retries now
    assert ok.sent == [] and _rows(owner_engine)[0].attempts == 1


def test_drain_deletes_old_sent_and_failed_rows(client, admin, owner_engine, use_sender,
                                                monkeypatch):
    use_sender(ConsoleEmailSender())
    for i in range(4):
        assert _invite(client, f"u{i}@acme.co.ke").status_code == 201
    ids = [r.id for r in _rows(owner_engine)]
    with owner_engine.begin() as c:
        # 0: sent 91 days ago, 1: failed 91 days ago, 2: sent 89 days ago, 3: pending 91 days
        for i, (status, age) in enumerate([("sent", 91), ("failed", 91), ("sent", 89),
                                           ("pending", 91)]):
            c.execute(text("update email_outbox set status = :s, next_attempt_at = "
                           "now() + interval '1 day', created_at = now() - make_interval(days => :d) "
                           "where id = :i"), {"s": status, "d": age, "i": ids[i]})
    _drain(monkeypatch, ConsoleEmailSender())
    assert [r.id for r in _rows(owner_engine)] == ids[2:]

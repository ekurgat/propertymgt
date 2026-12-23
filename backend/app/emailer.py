import json
import logging
import smtplib
from collections.abc import Sequence
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Annotated, Protocol

from fastapi import BackgroundTasks, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.crypto import encrypt
from app.db import app_session

log = logging.getLogger(__name__)


Attachment = tuple[str, bytes]  # (filename, PDF bytes)


class EmailSender(Protocol):
    def send(self, to: str, subject: str, body: str,
             attachments: Sequence[Attachment] = ()) -> None: ...


@dataclass
class SentEmail:
    to: str
    subject: str
    body: str
    attachments: Sequence[Attachment] = ()


@dataclass
class ConsoleEmailSender:
    sent: list[SentEmail] = field(default_factory=list)

    def send(self, to: str, subject: str, body: str,
             attachments: Sequence[Attachment] = ()) -> None:
        names = ", ".join(f"{name} ({len(data):,} bytes)" for name, data in attachments)
        log.info("email to=%s subject=%s\n%s", to, subject, body)
        print(  # dev-visible: uvicorn root logger hides log.info
            "\n===== EMAIL (console backend) ====="
            f"\nTo: {to}\nSubject: {subject}\n"
            + (f"Attached: {names}\n" if names else "")
            + f"\n{body}\n"
            "===================================",
            flush=True,
        )
        self.sent.append(SentEmail(to, subject, body, tuple(attachments)))
        _dev_outbox(to, subject, body)


DEV_OUTBOX = "dev_outbox.jsonl"


def _dev_outbox(to: str, subject: str, body: str) -> None:
    """Dev only: append the email to storage/dev_outbox.jsonl so local scripts
    (scripts/smoke_e2e.py, scripts/seed_demo.py) can follow invitation links. Never in
    test or prod."""
    s = get_settings()
    if s.env != "dev":
        return
    path = s.storage_dir / DEV_OUTBOX
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"to": to, "subject": subject, "body": body}) + "\n")


class SmtpEmailSender:
    def __init__(self, host: str, port: int, user: str | None, password: str | None,
                 sender: str) -> None:
        self.host, self.port, self.user, self.password, self.sender = (
            host, port, user, password, sender)

    def message(self, to: str, subject: str, body: str,
                attachments: Sequence[Attachment] = ()) -> EmailMessage:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        for name, data in attachments:
            msg.add_attachment(data, maintype="application", subtype="pdf", filename=name)
        return msg

    def send(self, to: str, subject: str, body: str,
             attachments: Sequence[Attachment] = ()) -> None:
        msg = self.message(to, subject, body, attachments)
        with smtplib.SMTP(self.host, self.port, timeout=15) as smtp:
            if self.port == 587:
                smtp.starttls()
            if self.user and self.password:
                smtp.login(self.user, self.password)
            smtp.send_message(msg)


_console = ConsoleEmailSender()


def get_email_sender() -> EmailSender:
    s = get_settings()
    if s.email_backend == "smtp":
        return SmtpEmailSender(s.smtp_host or "localhost", s.smtp_port or 25, s.smtp_user,
                               s.smtp_password, s.smtp_from or "no-reply@tenms.local")
    return _console


class OutboxSender:
    """Queues each email in the transactional outbox (migration 0016) instead of sending it.

    `send` inserts a row in `db`, the caller's own transaction: a rolled-back request never
    sends. The body is stored encrypted. `company_id` is the session's RLS company context
    (NULL outside a company, e.g. password reset). A FastAPI background task then delivers it
    after the response, i.e. after the request transaction has committed (the DB session
    dependency is function-scoped); a failed delivery is retried by the email job."""

    def __init__(self, db: Session, sender: EmailSender, tasks: BackgroundTasks) -> None:
        self.db, self.sender, self.tasks = db, sender, tasks

    def using(self, db: Session) -> "OutboxSender":
        """The same outbox, queuing in another session (for code that commits its own)."""
        return OutboxSender(db, self.sender, self.tasks)

    def send(self, to: str, subject: str, body: str, *,
             payroll_line_id: int | None = None, p9_employee_id: int | None = None,
             p9_year: int | None = None, deliver_now: bool = True) -> None:
        """`payroll_line_id`: attach that payslip (rendered when the email is delivered);
        `p9_employee_id` with `p9_year`: attach that employee's P9 the same way.
        `deliver_now=False` only queues it: the email job sends it (bulk sends, so one request
        does not try to deliver hundreds of emails after its response)."""
        # the app role may only INSERT (no RETURNING): take the id from the sequence first
        outbox_id, company_id = self.db.execute(text(
            "select nextval(pg_get_serial_sequence('email_outbox', 'id')), "
            "nullif(current_setting('app.company_id', true), '')::bigint")).one()
        self.db.execute(
            text("insert into email_outbox (id, company_id, to_addr, subject, body_enc, "
                 "payroll_line_id, p9_employee_id, p9_year) "
                 "values (:id, :c, :to, :s, :b, :l, :pe, :py)"),
            {"id": outbox_id, "c": company_id, "to": to, "s": subject, "b": encrypt(body),
             "l": payroll_line_id, "pe": p9_employee_id, "py": p9_year})
        if deliver_now:
            self.tasks.add_task(_deliver_after_commit, outbox_id, self.sender)


def _deliver_after_commit(outbox_id: int, sender: EmailSender) -> None:
    from app.jobs.email_outbox import deliver  # the job module imports this one

    try:
        deliver(outbox_id, sender)
    except Exception:  # e.g. the database is unreachable: the email job retries the row
        log.exception("email_outbox %s: delivery after commit failed", outbox_id)


def bind_session(sender: EmailSender, db: Session) -> EmailSender:
    """For code that queues emails in a session of its own (not the request's): an
    OutboxSender queues in `db` instead, so the email commits (or not) with that session."""
    return sender.using(db) if isinstance(sender, OutboxSender) else sender


RequestDb = Annotated[Session, Depends(app_session, scope="function")]  # = auth.deps.DbDep


def get_after_commit_sender(
    tasks: BackgroundTasks, sender: Annotated[EmailSender, Depends(get_email_sender)],
    db: RequestDb,
) -> EmailSender:
    return OutboxSender(db, sender, tasks)

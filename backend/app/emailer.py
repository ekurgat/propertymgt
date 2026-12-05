import logging
import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Annotated, Protocol

from fastapi import BackgroundTasks, Depends

from app.config import get_settings

log = logging.getLogger(__name__)


class EmailSender(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


@dataclass
class SentEmail:
    to: str
    subject: str
    body: str


@dataclass
class ConsoleEmailSender:
    sent: list[SentEmail] = field(default_factory=list)

    def send(self, to: str, subject: str, body: str) -> None:
        log.info("email to=%s subject=%s\n%s", to, subject, body)
        print(  # dev-visible: uvicorn root logger hides log.info
            "\n===== EMAIL (console backend) ====="
            f"\nTo: {to}\nSubject: {subject}\n\n{body}\n"
            "===================================",
            flush=True,
        )
        self.sent.append(SentEmail(to, subject, body))


class SmtpEmailSender:
    def __init__(self, host: str, port: int, user: str | None, password: str | None,
                 sender: str) -> None:
        self.host, self.port, self.user, self.password, self.sender = (
            host, port, user, password, sender)

    def send(self, to: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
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


class AfterResponseSender:
    """Queues each email as a FastAPI background task. Background tasks run after the response
    is sent, i.e. after the request transaction has committed (the DB session dependency is
    function-scoped), so a rolled-back request never sends its emails."""

    def __init__(self, sender: EmailSender, tasks: BackgroundTasks) -> None:
        self.sender, self.tasks = sender, tasks

    def send(self, to: str, subject: str, body: str) -> None:
        self.tasks.add_task(self.sender.send, to, subject, body)


def get_after_commit_sender(
    tasks: BackgroundTasks, sender: Annotated[EmailSender, Depends(get_email_sender)]
) -> EmailSender:
    return AfterResponseSender(sender, tasks)

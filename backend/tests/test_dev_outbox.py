"""The console email backend's dev outbox (scripts/smoke_e2e.py and seed_demo.py read it)."""

import json
from types import SimpleNamespace

from app import emailer


def _sender(monkeypatch, tmp_path, env):
    monkeypatch.setattr(emailer, "get_settings",
                        lambda: SimpleNamespace(env=env, storage_dir=tmp_path))
    return emailer.ConsoleEmailSender()


def test_dev_outbox_written_in_dev(monkeypatch, tmp_path):
    _sender(monkeypatch, tmp_path, "dev").send("a@x.test", "Hi", "link /invite/abc")
    lines = (tmp_path / emailer.DEV_OUTBOX).read_text(encoding="utf-8").splitlines()
    assert [json.loads(x) for x in lines] == [
        {"to": "a@x.test", "subject": "Hi", "body": "link /invite/abc"}]


def test_dev_outbox_not_written_outside_dev(monkeypatch, tmp_path):
    for env in ("test", "prod"):
        _sender(monkeypatch, tmp_path, env).send("a@x.test", "Hi", "body")
    assert not (tmp_path / emailer.DEV_OUTBOX).exists()

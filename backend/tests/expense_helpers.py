"""Shared helpers for expense tests."""


def expense_body(**kw) -> dict:
    body = {"expense_date": "2026-11-10", "category": "repairs", "description": "Fix gate",
            "amount": "1500"}
    body.update(kw)
    return body


def make_expense(client, **kw) -> dict:
    r = client.post("/api/expenses", json=expense_body(**kw))
    assert r.status_code == 201, r.text
    return r.json()

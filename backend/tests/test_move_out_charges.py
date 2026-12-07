"""Move-out charges: a pending list on an active tenancy, billed on the final invoice at End."""

import pytest
from sqlalchemy import text

from app import clock
from tests.factories import add_membership, login, make_user
from tests.test_tenants import TODAY, _enrol, _lines, _pay, _setup


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def _add(client, tid, category="damages", description="Broken window", amount="3000"):
    return client.post(f"/api/tenancies/{tid}/move-out-charges",
                       json={"category": category, "description": description,
                             "amount": amount})


def _audits(owner_engine, co, prefix):
    with owner_engine.begin() as c:
        return [tuple(r) for r in c.execute(text(
            "select action, entity_id from audit_log where company_id = :c and action like :p "
            "order by id"), {"c": co, "p": f"{prefix}%"})]


def test_crud_and_audit(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    assert client.get(f"/api/tenancies/{tid}/move-out-charges").json() == []

    r = _add(client, tid, description="  Broken window  ")
    assert r.status_code == 201, r.text
    a = r.json()
    assert (a["tenancy_id"], a["category"], a["description"], a["amount"],
            a["invoice_id"]) == (tid, "damages", "Broken window", "3000.00", None)
    b = _add(client, tid, category="other", description="Cleaning", amount="500.5").json()
    assert b["amount"] == "500.50"

    r = client.patch(f"/api/move-out-charges/{a['id']}",
                     json={"description": "Broken window pane", "amount": "3200"})
    assert r.status_code == 200, r.text
    assert (r.json()["description"], r.json()["amount"], r.json()["category"]) == (
        "Broken window pane", "3200.00", "damages")
    r = client.patch(f"/api/move-out-charges/{b['id']}", json={"category": "damages"})
    assert r.json()["category"] == "damages"

    listed = client.get(f"/api/tenancies/{tid}/move-out-charges").json()
    assert [(x["id"], x["amount"]) for x in listed] == [(a["id"], "3200.00"),
                                                        (b["id"], "500.50")]

    r = client.delete(f"/api/move-out-charges/{b['id']}")
    assert r.status_code == 204, r.text
    assert [x["id"] for x in client.get(f"/api/tenancies/{tid}/move-out-charges").json()] == [
        a["id"]]
    assert client.delete(f"/api/move-out-charges/{b['id']}").status_code == 404
    assert client.patch(f"/api/move-out-charges/{b['id']}",
                        json={"amount": "1"}).status_code == 404

    assert _audits(owner_engine, co, "move_out_charge.") == [
        ("move_out_charge.created", a["id"]), ("move_out_charge.created", b["id"]),
        ("move_out_charge.updated", a["id"]), ("move_out_charge.updated", b["id"]),
        ("move_out_charge.deleted", b["id"])]
    with owner_engine.begin() as c:
        data = c.execute(text(
            "select data from audit_log where action = 'move_out_charge.updated' order by id"
        )).scalars().first()
    assert data["amount"] == {"from": "3000.00", "to": "3200.00"}


@pytest.mark.parametrize("body", [
    {"category": "rent", "description": "x", "amount": "1"},
    {"category": "damages", "description": "   ", "amount": "1"},
    {"category": "damages", "description": "x" * 201, "amount": "1"},
    {"category": "damages", "description": "x", "amount": "0"},
    {"category": "damages", "description": "x", "amount": "-5"},
    {"category": "damages", "description": "x", "amount": "10000000.01"},
    {"category": "damages", "description": "x", "amount": "1.005"},
    {"category": "damages", "description": "x"},
])
def test_validation(client, owner_engine, body):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    assert client.post(f"/api/tenancies/{tid}/move-out-charges",
                       json=body).status_code == 422


def test_bounds_and_patch_validation(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    r = _add(client, tid, description="x" * 200, amount="10000000")
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    for body in ({"amount": "0"}, {"amount": None}, {"description": ""},
                 {"category": "water"}, {"category": None}):
        assert client.patch(f"/api/move-out-charges/{cid}", json=body).status_code == 422


def test_ended_tenancy_is_409(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    assert client.post(f"/api/tenancies/{tid}/end",
                       json={"end_date": "2026-11-30"}).status_code == 200
    r = _add(client, tid)
    assert (r.status_code, r.json()) == (409, {"detail": "tenancy_ended"})
    assert client.get(f"/api/tenancies/{tid}/move-out-charges").json() == []


def test_end_deduct_from_deposit_bills_charges_before_the_deposit_line(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid, opening_reading="100").json()["tenancy_id"]
    _pay(owner_engine, co, tid, 28500)  # all paid: balance 0, deposit held 19000
    a = _add(client, tid, amount="3000").json()
    b = _add(client, tid, category="other", description="Cleaning", amount="500").json()

    r = client.post(f"/api/tenancies/{tid}/end",
                    json={"end_date": "2026-11-30", "final_reading": "110",
                          "apply_deposit": True})
    assert r.status_code == 200, r.text
    end = r.json()
    inv_id = end["final_invoice_id"]
    assert [(c, a, d if c != "water" else "") for c, a, d in _lines(owner_engine, inv_id)] == [
        ("water", "1800.00", ""),
        ("damages", "3000.00", "Broken window"),
        ("other", "500.00", "Cleaning"),
        ("deposit", "-19000.00", "Deposit applied"),
    ]
    # 1800 + 3500 − 19000: a credit of 13700 for /refund
    assert (end["tenancy"]["balance"], end["tenancy"]["deposit_held"],
            end["deposit_applied"]) == ("-13700.00", "0.00", "19000.00")
    inv = client.get(f"/api/invoices/{inv_id}").json()
    assert (inv["status"], inv["charges"]) == ("open", "-13700.00")
    listed = client.get(f"/api/tenancies/{tid}/move-out-charges").json()
    assert {x["id"]: x["invoice_id"] for x in listed} == {a["id"]: inv_id, b["id"]: inv_id}
    with owner_engine.begin() as c:
        data = c.execute(text(
            "select data from audit_log where action = 'tenancy.ended'")).scalar_one()
    assert (data["move_out_charges"], data["move_out_charges_total"]) == (
        [a["id"], b["id"]], "3500.00")

    # billed charges are frozen
    for resp in (client.patch(f"/api/move-out-charges/{a['id']}", json={"amount": "1"}),
                 client.delete(f"/api/move-out-charges/{a['id']}")):
        assert (resp.status_code, resp.json()) == (409, {"detail": "charge_billed"})


def test_end_deduct_when_charges_exceed_the_deposit(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    _pay(owner_engine, co, tid, 28500)  # balance 0, deposit held 19000
    _add(client, tid, amount="25000")
    r = client.post(f"/api/tenancies/{tid}/end",
                    json={"end_date": "2026-11-30", "apply_deposit": True})
    assert r.status_code == 200, r.text
    end = r.json()
    assert _lines(owner_engine, end["final_invoice_id"]) == [
        ("damages", "25000.00", "Broken window"), ("deposit", "-19000.00", "Deposit applied")]
    inv = client.get(f"/api/invoices/{end['final_invoice_id']}").json()
    assert (inv["status"], inv["charges"], inv["total"]) == ("open", "6000.00", "6000.00")
    # the tenant owes the 6000 left after the whole deposit
    assert (end["tenancy"]["balance"], end["tenancy"]["deposit_held"],
            end["deposit_applied"]) == ("6000.00", "0.00", "19000.00")


def test_end_tenant_pays_keeps_deposit_held(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    _pay(owner_engine, co, tid, 28500)
    _add(client, tid, amount="3000")
    r = client.post(f"/api/tenancies/{tid}/end",
                    json={"end_date": "2026-11-30", "apply_deposit": False})
    assert r.status_code == 200, r.text
    end = r.json()
    # charges alone make a final invoice
    assert end["final_invoice_id"] is not None
    assert _lines(owner_engine, end["final_invoice_id"]) == [
        ("damages", "3000.00", "Broken window")]
    assert (end["tenancy"]["balance"], end["tenancy"]["deposit_held"],
            end["deposit_applied"]) == ("3000.00", "19000.00", "0.00")
    # the tenant pays, then the deposit is applied and refunded with the existing actions
    _pay(owner_engine, co, tid, 3000)
    assert client.post(f"/api/tenancies/{tid}/apply-deposit", json={}).json()["balance"] == (
        "-19000.00")
    r = client.post(f"/api/tenancies/{tid}/refund",
                    json={"amount": "19000", "reason": "Deposit returned"})
    assert r.json()["balance"] == "0.00"


def test_double_end_bills_charges_once(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    _add(client, tid, amount="3000")
    first = client.post(f"/api/tenancies/{tid}/end", json={"end_date": "2026-11-30"})
    assert first.status_code == 200
    again = client.post(f"/api/tenancies/{tid}/end", json={"end_date": "2026-11-30"})
    assert (again.status_code, again.json()) == (409, {"detail": "tenancy_ended"})
    with owner_engine.begin() as c:
        n = c.execute(text("select count(*) from invoice_lines where category = 'damages'"
                           )).scalar_one()
    assert n == 1
    assert [i["kind"] for i in client.get(f"/api/tenancies/{tid}/invoices").json()].count(
        "final") == 1


def test_charges_of_other_tenancies_are_not_billed(client, owner_engine):
    _, pid, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    uid2 = client.post(f"/api/properties/{pid}/units", json={
        "label": "509", "unit_type": "two_bedroom", "default_rent": "19000"}).json()["id"]
    tid2 = _enrol(client, uid2, email="other@x.com").json()["tenancy_id"]
    other = _add(client, tid2, description="Other tenant's door").json()
    r = client.post(f"/api/tenancies/{tid}/end", json={"end_date": "2026-11-30"})
    assert r.json()["final_invoice_id"] is None
    assert client.get(f"/api/tenancies/{tid2}/move-out-charges").json()[0]["id"] == other["id"]
    assert client.get(f"/api/tenancies/{tid2}/move-out-charges").json()[0]["invoice_id"] is None


def test_company_staff_can_manage_charges(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    with owner_engine.begin() as c:
        add_membership(c, co, make_user(c, "staff@acme.co.ke"), "company_staff")
    client.cookies.clear()
    login(client, "staff@acme.co.ke")
    r = _add(client, tid)
    assert r.status_code == 201, r.text
    assert client.delete(f"/api/move-out-charges/{r.json()['id']}").status_code == 204


def test_other_company_ids_are_404(client, owner_engine):
    _, _, uid_a = _setup(owner_engine, client)
    tid = _enrol(client, uid_a).json()["tenancy_id"]
    cid = _add(client, tid).json()["id"]
    client.cookies.clear()
    _setup(owner_engine, client, name="Beta", email="b@beta.co.ke")
    assert client.get(f"/api/tenancies/{tid}/move-out-charges").status_code == 404
    assert _add(client, tid).status_code == 404
    assert client.patch(f"/api/move-out-charges/{cid}", json={"amount": "1"}).status_code == 404
    assert client.delete(f"/api/move-out-charges/{cid}").status_code == 404
    with owner_engine.begin() as c:
        assert c.execute(text("select amount::text from move_out_charges where id = :i"),
                         {"i": cid}).scalar_one() == "3000.00"

"""Complaints and maintenance requests: staff API, report, dashboard count, tenant portal."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app import clock
from app.reports import pdf
from tests.factories import add_membership, login, make_company, make_user
from tests.test_portal import _client, _portal_user

TODAY = datetime.now(clock.TZ).date()  # created_at is the database's now()


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def _enrol(client, uid, name, email):
    r = client.post("/api/tenants/enrol", json={
        "full_name": name, "email": email, "unit_id": uid,
        "start_date": (TODAY - timedelta(days=40)).isoformat(), "deposit_amount": "0"})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def estate(owner_engine, client):
    """Palasy: Elim Springs (508 Steve, 509 Jane, 510 vacant) and Amani Court (A1)."""
    with owner_engine.begin() as c:
        cid = make_company(c, "Palasy Ltd")
        user = make_user(c, "a@palasy.co.ke", full_name="Alice Admin")
        add_membership(c, cid, user, "company_admin")
    login(client, "a@palasy.co.ke")
    pid = client.post("/api/properties", json={"name": "Elim Springs"}).json()["id"]
    units = [client.post(f"/api/properties/{pid}/units", json={
        "label": label, "unit_type": "studio", "default_rent": "9000"}).json()["id"]
        for label in ("508", "509", "510")]
    other = client.post("/api/properties", json={"name": "Amani Court"}).json()["id"]
    other_unit = client.post(f"/api/properties/{other}/units", json={
        "label": "A1", "unit_type": "studio", "default_rent": "8000"}).json()["id"]
    steve = _enrol(client, units[0], "Steve Otieno", "steve@x.com")
    jane = _enrol(client, units[1], "Jane Wanjiku", "jane@x.com")
    _portal_user(owner_engine, cid, steve["tenant_id"], "steve@x.com")
    _portal_user(owner_engine, cid, jane["tenant_id"], "jane@x.com")
    return {"company": cid, "user": user, "property": pid, "units": units, "other": other,
            "other_unit": other_unit, "steve": steve, "jane": jane}


def _new(client, estate, **kw):
    body = {"property_id": estate["property"], "unit_id": estate["units"][0],
            "kind": "maintenance", "category": "plumbing", "priority": "high",
            "title": "Leaking tap", "description": "Kitchen tap drips", **kw}
    return client.post("/api/maintenance", json=body)


def _set_created(owner_engine, rid, days_ago, resolved_days_ago=None):
    with owner_engine.begin() as c:
        c.execute(text("update maintenance_requests set created_at = now() - make_interval("
                       "days => :d), resolved_at = case when cast(:r as int) is null then null "
                       "else now() - make_interval(days => cast(:r as int)) end where id = :i"),
                  {"d": days_ago, "r": resolved_days_ago, "i": rid})


def _audit(owner_engine, action):
    with owner_engine.connect() as c:
        return [tuple(r) for r in c.execute(text(
            "select entity_type, entity_id, actor_user_id, data from audit_log "
            "where action = :a order by id"), {"a": action})]


# ------------------------------------------------------------------ staff

def test_create_request(client, estate, owner_engine):
    r = _new(client, estate)
    assert r.status_code == 201, r.text
    m = r.json()
    assert set(m) == {
        "id", "property_id", "property_name", "unit_id", "unit_label", "tenancy_id",
        "tenant_name", "kind", "category", "priority", "title", "description", "status",
        "assigned_to", "resolution_note", "reported_via", "reported_by_user_id", "created_at",
        "updated_at", "resolved_at", "age_days", "assigned_email", "assignee_notified_at",
        "unseen_update"}
    assert {k: m[k] for k in ("property_name", "unit_label", "tenancy_id", "tenant_name",
                              "status", "priority", "reported_via", "reported_by_user_id",
                              "resolved_at", "age_days", "assigned_to")} == {
        "property_name": "Elim Springs", "unit_label": "508",
        "tenancy_id": estate["steve"]["tenancy_id"], "tenant_name": "Steve Otieno",
        "status": "open", "priority": "high", "reported_via": "staff",
        "reported_by_user_id": estate["user"], "resolved_at": None, "age_days": 0,
        "assigned_to": None}
    # vacant unit and common area: no tenancy
    vacant = _new(client, estate, unit_id=estate["units"][2]).json()
    assert (vacant["tenancy_id"], vacant["tenant_name"], vacant["unit_label"]) == (
        None, None, "510")
    common = _new(client, estate, unit_id=None, kind="complaint", category="noise",
                  title="  Loud music at night  ", description="")
    assert common.status_code == 201, common.text
    c = common.json()
    assert (c["unit_id"], c["unit_label"], c["tenancy_id"], c["title"], c["priority"]) == (
        None, None, None, "Loud music at night", "high")
    assert _new(client, estate, priority=None).status_code == 422
    default = client.post("/api/maintenance", json={
        "property_id": estate["property"], "kind": "complaint", "category": "other",
        "title": "x"}).json()
    assert (default["priority"], default["description"]) == ("normal", "")
    created = _audit(owner_engine, "maintenance.created")
    assert len(created) == 4
    assert created[0][:3] == ("maintenance_request", m["id"], estate["user"])
    assert created[0][3]["reported_via"] == "staff"


def test_create_validation(client, estate):
    r = _new(client, estate, unit_id=estate["other_unit"])
    assert (r.status_code, r.json()) == (422, {"detail": "unit_not_in_property"})
    r = _new(client, estate, property_id=999999)
    assert (r.status_code, r.json()) == (404, {"detail": "property_not_found"})
    r = _new(client, estate, unit_id=999999)
    assert (r.status_code, r.json()) == (404, {"detail": "unit_not_found"})
    for bad in ({"title": ""}, {"title": "x" * 121}, {"description": "x" * 4001},
                {"kind": "request"}, {"category": "roof"}, {"priority": "critical"}):
        assert _new(client, estate, **bad).status_code == 422, bad
    assert _new(client, estate, title="x" * 120, description="y" * 4000).status_code == 201


def test_list_filters_newest_first(client, estate, owner_engine):
    a = _new(client, estate, title="A").json()["id"]
    b = _new(client, estate, title="B", kind="complaint", category="noise").json()["id"]
    c = _new(client, estate, title="C", property_id=estate["other"],
             unit_id=estate["other_unit"]).json()["id"]
    _set_created(owner_engine, a, 10)
    _set_created(owner_engine, b, 5)
    rows = client.get("/api/maintenance").json()
    assert [r["id"] for r in rows] == [c, b, a]
    assert [r["age_days"] for r in rows] == [0, 5, 10]
    assert [r["id"] for r in client.get("/api/maintenance?kind=complaint").json()] == [b]
    assert [r["id"] for r in client.get(
        f"/api/maintenance?property_id={estate['other']}").json()] == [c]
    client.patch(f"/api/maintenance/{a}", json={"status": "in_progress"})
    assert [r["id"] for r in client.get("/api/maintenance?status=in_progress").json()] == [a]
    assert client.get("/api/maintenance?status=done").status_code == 422


def test_update_status_and_resolved_at(client, estate, owner_engine):
    m = _new(client, estate).json()
    url = f"/api/maintenance/{m['id']}"
    r = client.patch(url, json={"assigned_to": "Juma Plumbing", "priority": "urgent"})
    assert r.status_code == 200, r.text
    assert (r.json()["assigned_to"], r.json()["priority"], r.json()["status"]) == (
        "Juma Plumbing", "urgent", "open")
    assert r.json()["updated_at"] >= m["updated_at"]

    resolved = client.patch(url, json={"status": "resolved",
                                       "resolution_note": "Washer replaced"}).json()
    assert resolved["status"] == "resolved" and resolved["resolved_at"] is not None
    assert resolved["resolution_note"] == "Washer replaced"
    closed = client.patch(url, json={"status": "closed"}).json()
    assert closed["resolved_at"] == resolved["resolved_at"]  # kept resolved -> closed
    reopened = client.patch(url, json={"status": "open", "assigned_to": None}).json()
    assert (reopened["status"], reopened["resolved_at"], reopened["assigned_to"]) == (
        "open", None, None)
    assert reopened["resolution_note"] == "Washer replaced"  # not sent: unchanged

    for bad in ({"status": None}, {"priority": None}, {"status": "done"},
                {"assigned_to": "x" * 201}):
        assert client.patch(url, json=bad).status_code == 422, bad
    assert client.patch("/api/maintenance/999999", json={"status": "closed"}).status_code == 404

    updates = _audit(owner_engine, "maintenance.updated")
    assert len(updates) == 4
    assert updates[0][3] == {"assigned_to": [None, "Juma Plumbing"],
                             "priority": ["high", "urgent"]}
    assert updates[2][3] == {"status": ["resolved", "closed"]}
    # a PATCH that changes nothing is not audited
    client.patch(url, json={"status": "open"})
    assert len(_audit(owner_engine, "maintenance.updated")) == 4


def test_dashboard_open_maintenance(client, estate):
    assert client.get("/api/dashboard").json()["open_maintenance"] == 0
    a = _new(client, estate).json()["id"]
    b = _new(client, estate).json()["id"]
    c = _new(client, estate).json()["id"]
    client.patch(f"/api/maintenance/{b}", json={"status": "in_progress"})
    client.patch(f"/api/maintenance/{c}", json={"status": "closed"})
    assert client.get("/api/dashboard").json()["open_maintenance"] == 2
    assert a


# ------------------------------------------------------------------ report

def test_maintenance_report(client, estate, owner_engine, monkeypatch):
    old = _new(client, estate, title="Old").json()["id"]          # 120 days ago: outside
    fixed = _new(client, estate, title="Fixed").json()["id"]      # 20 days, resolved in 6
    pending = _new(client, estate, title="Pending", kind="complaint",
                   category="noise").json()["id"]                 # 8 days, still open
    _set_created(owner_engine, old, 120)
    _set_created(owner_engine, fixed, 20, resolved_days_ago=14)
    with owner_engine.begin() as c:
        c.execute(text("update maintenance_requests set status = 'resolved' where id = :i"),
                  {"i": fixed})
    _set_created(owner_engine, pending, 8)

    rows = client.get("/api/reports/maintenance").json()
    assert [(r["id"], r["days_open"]) for r in rows] == [(pending, 8), (fixed, 6)]
    assert rows[0]["age_days"] == 8 and "description" in rows[0]
    assert [r["id"] for r in client.get(
        "/api/reports/maintenance?status=resolved").json()] == [fixed]
    first = (TODAY - timedelta(days=130)).isoformat()
    last = (TODAY - timedelta(days=100)).isoformat()
    assert [r["id"] for r in client.get(
        f"/api/reports/maintenance?from={first}&to={last}").json()] == [old]
    r = client.get(f"/api/reports/maintenance?from={last}&to={first}")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_date_range"})

    table = client.get("/api/reports/maintenance?format=csv")
    assert table.headers["content-type"].startswith("text/csv")
    assert table.text.splitlines()[0].endswith(",age_days,days_open")

    seen = []
    real = pdf.render
    monkeypatch.setattr(pdf, "render", lambda rep, **kw: seen.append(rep) or real(rep, **kw))
    r = client.get("/api/reports/maintenance?format=pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"] == (
        f'inline; filename="maintenance-{TODAY.isoformat()}.pdf"')
    sub = seen[-1].subtitle
    assert sub[1] == "By status: Open 1 · In progress 0 · Resolved 1 · Closed 0"
    assert sub[2] == ("By kind: Complaints 1 · Maintenance 1 · Average time to resolve: "
                      "6.0 days (1 resolved)")
    assert len(seen[-1].blocks[0].rows) == 2


# ------------------------------------------------------------------ tenant portal

def test_portal_report_and_list(client, estate, owner_engine):
    staff_on_steve = _new(client, estate, title="Staff noticed damp").json()["id"]
    _new(client, estate, unit_id=estate["units"][1], title="Jane's sink")
    _new(client, estate, unit_id=None, title="Gate broken")  # common area: staff only

    tc = _client("steve@x.com")
    r = tc.post("/api/portal/maintenance", json={
        "kind": "complaint", "category": "water", "title": "No water since morning",
        "description": "Taps dry", "priority": "urgent", "property_id": estate["other"]})
    assert r.status_code == 201, r.text
    m = r.json()
    assert {k: m[k] for k in ("property_id", "unit_id", "tenancy_id", "tenant_name",
                              "priority", "reported_via", "status", "kind")} == {
        "property_id": estate["property"], "unit_id": estate["units"][0],
        "tenancy_id": estate["steve"]["tenancy_id"], "tenant_name": "Steve Otieno",
        "priority": "normal", "reported_via": "portal", "status": "open", "kind": "complaint"}
    mine = tc.get("/api/portal/maintenance").json()
    assert [x["id"] for x in mine] == [m["id"], staff_on_steve]
    created = _audit(owner_engine, "maintenance.created")
    assert created[-1][1:3] == (m["id"], m["reported_by_user_id"])
    assert created[-1][3]["reported_via"] == "portal"
    # staff see it
    assert m["id"] in {x["id"] for x in client.get("/api/maintenance").json()}

    jane = _client("jane@x.com").get("/api/portal/maintenance").json()
    assert [x["title"] for x in jane] == ["Jane's sink"]

    assert tc.post("/api/portal/maintenance", json={
        "kind": "complaint", "category": "water", "title": ""}).status_code == 422
    # tenants cannot use the staff API, staff cannot use the portal
    assert tc.get("/api/maintenance").status_code == 403
    assert tc.patch(f"/api/maintenance/{m['id']}", json={"status": "closed"}).status_code == 403
    assert client.get("/api/portal/maintenance").status_code == 403


def test_portal_requires_active_tenancy(client, estate, owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("update tenancies set status = 'ended', end_date = :d where id = :t"),
                  {"d": TODAY, "t": estate["jane"]["tenancy_id"]})
    tc = _client("jane@x.com")
    r = tc.post("/api/portal/maintenance", json={
        "kind": "maintenance", "category": "electrical", "title": "Socket sparks"})
    assert (r.status_code, r.json()) == (409, {"detail": "no_active_tenancy"})
    assert tc.get("/api/portal/maintenance").json() == []


def test_portal_statement(client, estate, owner_engine):
    tc = _client("steve@x.com")
    rows = tc.get("/api/portal/statement").json()
    staff = client.get(f"/api/tenancies/{estate['steve']['tenancy_id']}/statement").json()
    assert rows == staff
    ledger = client.get(f"/api/tenancies/{estate['steve']['tenancy_id']}/ledger").json()
    assert rows[0]["entry_type"] == "balance_bf" and rows[1:] == ledger
    r = tc.get("/api/portal/statement?format=pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith('inline; filename="statement-')
    with owner_engine.begin() as c:
        u = make_user(c, "nobody@x.com")
        add_membership(c, estate["company"], u, "tenant")
        tid = c.execute(text("insert into tenants (company_id, full_name, user_id) values "
                             "(:c, 'No Tenancy', :u) returning id"),
                        {"c": estate["company"], "u": u}).scalar_one()
    assert tid
    r = _client("nobody@x.com").get("/api/portal/statement")
    assert (r.status_code, r.json()) == (409, {"detail": "no_tenancy"})


# ------------------------------------------------------------------ isolation

def test_other_company_never_sees_requests(client, estate, owner_engine):
    mine = _new(client, estate, title="Alpha secret").json()["id"]
    with owner_engine.begin() as c:
        cid = make_company(c, "Bravo Ltd")
        u = make_user(c, "b@bravo.co.ke")
        add_membership(c, cid, u, "company_admin")
    tb = _client("b@bravo.co.ke")
    assert tb.get("/api/maintenance").json() == []
    assert tb.get("/api/reports/maintenance").json() == []
    assert tb.get("/api/dashboard").json()["open_maintenance"] == 0
    assert tb.patch(f"/api/maintenance/{mine}", json={"status": "closed"}).status_code == 404
    r = tb.post("/api/maintenance", json={
        "property_id": estate["property"], "kind": "complaint", "category": "noise",
        "title": "x"})
    assert (r.status_code, r.json()) == (404, {"detail": "property_not_found"})
    assert client.get("/api/maintenance").json()[0]["status"] == "open"


# ------------------------------------------------------------------ internet, email, unseen

@pytest.fixture
def sender():
    from app.emailer import ConsoleEmailSender, get_email_sender
    from app.main import app

    s = ConsoleEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: s
    yield s
    app.dependency_overrides.pop(get_email_sender, None)


def test_internet_is_a_category_for_staff_and_tenants(client, estate):
    r = _new(client, estate, category="internet", title="Wi-Fi down")
    assert (r.status_code, r.json()["category"]) == (201, "internet")
    r = _client("steve@x.com").post("/api/portal/maintenance", json={
        "kind": "complaint", "category": "internet", "title": "Slow internet"})
    assert (r.status_code, r.json()["category"]) == (201, "internet")
    assert _new(client, estate, category="wifi").status_code == 422


def test_email_the_responsible_person(client, estate, owner_engine, sender):
    with owner_engine.begin() as c:
        c.execute(text("update companies set phone = '0722 111 222' where id = :c"),
                  {"c": estate["company"]})
    rid = _new(client, estate, title="Leaking tap", description="Kitchen tap drips").json()["id"]
    url = f"/api/maintenance/{rid}"

    # no address yet: nothing is sent and nothing is saved
    r = client.patch(url, json={"assigned_to": "Juma", "notify_assignee": True})
    assert (r.status_code, r.json()) == (422, {"detail": "assignee_email_required"})
    assert client.get("/api/maintenance").json()[0]["assigned_to"] is None
    assert client.patch(url, json={"assigned_email": "not-an-email"}).status_code == 422
    assert sender.sent == []

    # saving an address alone does not send
    r = client.patch(url, json={"assigned_to": "Juma Fundi", "assigned_email": "Juma@Fundi.co.ke"})
    assert r.status_code == 200, r.text
    assert (r.json()["assigned_email"], r.json()["assignee_notified_at"]) == ("juma@fundi.co.ke", None)
    assert sender.sent == []

    r = client.patch(url, json={"status": "in_progress", "notify_assignee": True})
    assert r.status_code == 200, r.text
    assert r.json()["assignee_notified_at"] is not None
    (mail,) = sender.sent
    assert (mail.to, mail.subject) == ("juma@fundi.co.ke", "Palasy Ltd: Leaking tap (Elim Springs, unit 508)")
    for words in ("Hello Juma Fundi,", "Request: Leaking tap", "Where: Elim Springs, unit 508",
                  "Category: Plumbing", "Priority: High", "Status: In progress",
                  "Tenant: Steve Otieno", "Kitchen tap drips", "Contact Palasy Ltd on 0722 111 222"):
        assert words in mail.body, words
    assert "steve@x.com" not in mail.body  # the tenant's own contact details are not sent
    assert _audit(owner_engine, "maintenance.assignee_notified")[-1][1:] == (
        rid, estate["user"], {"to": "juma@fundi.co.ke"})

    # sending again, with nothing else changed, sends again
    assert client.patch(url, json={"notify_assignee": True}).status_code == 200
    assert len(sender.sent) == 2
    # the tenant never sees the responsible person's address
    mine = _client("steve@x.com").get("/api/portal/maintenance").json()
    assert (mine[0]["assigned_to"], mine[0]["assigned_email"], mine[0]["assignee_notified_at"]) == (
        "Juma Fundi", None, None)


def test_tenant_sees_unseen_office_updates_until_they_open_requests(client, estate):
    steve, jane = _client("steve@x.com"), _client("jane@x.com")
    own = steve.post("/api/portal/maintenance", json={
        "kind": "complaint", "category": "noise", "title": "Loud music"}).json()
    assert own["unseen_update"] is False  # the tenant's own report is not news to them
    logged = _new(client, estate, title="Staff noticed damp").json()["id"]  # logged by the office

    def unseen(tc):
        return sorted(r["title"] for r in tc.get("/api/portal/maintenance").json() if r["unseen_update"])

    assert unseen(steve) == ["Staff noticed damp"]
    assert steve.post("/api/portal/maintenance/seen").status_code == 204
    assert unseen(steve) == []

    # the office replies on one, and changes the other
    client.patch(f"/api/maintenance/{own['id']}", json={"status": "in_progress"})
    client.patch(f"/api/maintenance/{logged}", json={"resolution_note": "Plumber booked for Monday"})
    assert unseen(steve) == ["Loud music", "Staff noticed damp"]
    client.patch(f"/api/maintenance/{own['id']}", json={"status": "in_progress"})  # no change: no news
    assert unseen(jane) == []
    assert jane.post("/api/portal/maintenance/seen").status_code == 204  # clears only her own
    assert unseen(steve) == ["Loud music", "Staff noticed damp"]
    before = steve.get("/api/portal/maintenance").json()
    assert steve.post("/api/portal/maintenance/seen").status_code == 204
    after = steve.get("/api/portal/maintenance").json()
    assert unseen(steve) == []
    assert [r["updated_at"] for r in after] == [r["updated_at"] for r in before]  # seeing is not an edit
    assert client.post("/api/portal/maintenance/seen").status_code == 403  # staff have no portal

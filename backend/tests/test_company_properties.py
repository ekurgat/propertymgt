import pytest

from app.config import get_settings
from tests.factories import add_membership, login, make_company, make_user

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def _setup(owner_engine, client, role="company_admin", name="Acme", email="a@acme.co.ke"):
    with owner_engine.begin() as c:
        co = make_company(c, name)
        u = make_user(c, email)
        add_membership(c, co, u, role)
    login(client, email)
    return co


def _prop(client, name="Elim Springs Apartment", **kw):
    return client.post("/api/properties", json={"name": name, "location": "Nairobi", **kw})


def _unit(client, pid, label="508", **kw):
    body = {"label": label, "unit_type": "two_bedroom", "default_rent": "19000", **kw}
    return client.post(f"/api/properties/{pid}/units", json=body)


SETTINGS = {
    "name": "Acme",
    "email": None,
    "phone": None,
    "po_box": None,
    "address": None,
    "paybill": None,
    "token_paybill": None,
    "water_rate": "180",
    "billing_day": 27,
    "due_day": 6,
    "move_in_charge_mode": "prorated",
}


def test_update_settings_roundtrip(client, owner_engine):
    _setup(owner_engine, client)
    r = client.put("/api/company", json=SETTINGS)
    assert r.status_code == 200, r.text
    g = client.get("/api/company").json()
    assert g["water_rate"] == "180.00"
    assert (g["billing_day"], g["due_day"]) == (27, 6)
    assert g["move_in_charge_mode"] == "prorated"
    assert g["status"] == "active"


def test_number_formats_roundtrip_and_validation(client, owner_engine):
    _setup(owner_engine, client)
    g = client.get("/api/company").json()
    assert (g["invoice_number_format"], g["account_number_format"]) == ("INV{n}KE", "A{n}")
    body = {**SETTINGS, "invoice_number_format": " INV-{n} ", "account_number_format": "ACC{n}"}
    r = client.put("/api/company", json=body)
    assert r.status_code == 200, r.text
    assert (r.json()["invoice_number_format"], r.json()["account_number_format"]) == ("INV-{n}", "ACC{n}")
    # omitted keeps the current formats
    assert client.put("/api/company", json=SETTINGS).json()["account_number_format"] == "ACC{n}"
    for bad in ("INV", "{n}-{n}", "", "X" * 40 + "{n}", "INV\n{n}", "=1+{n}"):
        r = client.put("/api/company", json={**SETTINGS, "invoice_number_format": bad})
        assert r.status_code == 422, bad


def test_billing_day_29_rejected(client, owner_engine):
    _setup(owner_engine, client)
    assert client.put("/api/company", json={**SETTINGS, "billing_day": 29}).status_code == 422
    bad = {**SETTINGS, "move_in_charge_mode": "weird"}
    assert client.put("/api/company", json=bad).status_code == 422
    assert client.put("/api/company", json={**SETTINGS, "water_rate": "-1"}).status_code == 422


def test_staff_cannot_update_settings(client, owner_engine):
    _setup(owner_engine, client, role="company_staff")
    assert client.put("/api/company", json=SETTINGS).status_code == 403
    assert client.get("/api/company").status_code == 200


def test_settings_audit_has_only_changed_fields(client, owner_engine):
    from sqlalchemy import text

    co = _setup(owner_engine, client)
    client.put("/api/company", json=SETTINGS)
    with owner_engine.begin() as c:
        row = c.execute(
            text("select data from audit_log where action='company.settings.updated' "
                 "and company_id=:c"), {"c": co}).scalar_one()
    assert set(row) == {"water_rate"}


def test_create_property_and_unit(client, owner_engine):
    _setup(owner_engine, client)
    r = _prop(client)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    u = _unit(client, pid)
    assert u.status_code == 201, u.text
    units = client.get(f"/api/properties/{pid}/units").json()
    assert units[0]["default_rent"] == "19000.00"
    assert units[0]["unit_type"] == "two_bedroom"
    props = client.get("/api/properties").json()
    assert props[0]["unit_count"] == 1
    assert props[0]["occupied_count"] == 0
    assert props[0]["water_rate_override"] is None
    assert client.get(f"/api/properties/{pid}").json()["name"] == "Elim Springs Apartment"


def test_property_water_override_and_patch(client, owner_engine):
    _setup(owner_engine, client)
    pid = _prop(client, water_rate_override=150).json()["id"]
    assert client.get(f"/api/properties/{pid}").json()["water_rate_override"] == "150.00"
    r = client.patch(f"/api/properties/{pid}", json={"name": "  Renamed  ", "water_rate_override": None})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Renamed"
    assert r.json()["water_rate_override"] is None


def test_duplicate_property_name_case_insensitive_409(client, owner_engine):
    _setup(owner_engine, client)
    assert _prop(client).status_code == 201
    r = _prop(client, "elim springs apartment")
    assert r.status_code == 409
    assert r.json() == {"detail": "duplicate_name"}
    # request transaction stays usable afterwards
    assert client.get("/api/properties").status_code == 200


def test_duplicate_unit_label_409(client, owner_engine):
    _setup(owner_engine, client)
    pid = _prop(client).json()["id"]
    assert _unit(client, pid).status_code == 201
    r = _unit(client, pid, "508 ")
    assert r.status_code == 409
    assert r.json() == {"detail": "duplicate_label"}
    uid = _unit(client, pid, "509").json()["id"]
    r = client.patch(f"/api/units/{uid}", json={"label": "508"})
    assert r.status_code == 409


def test_archive_property_hides_it_and_its_units(client, owner_engine):
    _setup(owner_engine, client)
    pid = _prop(client).json()["id"]
    _unit(client, pid)
    assert client.post(f"/api/properties/{pid}/archive").status_code == 200
    assert client.get("/api/properties").json() == []
    inc = client.get("/api/properties?include_archived=true").json()
    assert inc[0]["is_active"] is False
    assert client.get(f"/api/properties/{pid}/units").json() == []
    units = client.get(f"/api/properties/{pid}/units?include_archived=true").json()
    assert units[0]["is_active"] is False


def test_archive_unit(client, owner_engine):
    _setup(owner_engine, client)
    pid = _prop(client).json()["id"]
    uid = _unit(client, pid).json()["id"]
    assert client.post(f"/api/units/{uid}/archive").status_code == 200
    assert client.get(f"/api/properties/{pid}/units").json() == []
    assert client.get("/api/properties").json()[0]["unit_count"] == 0


def test_negative_rent_422(client, owner_engine):
    _setup(owner_engine, client)
    pid = _prop(client).json()["id"]
    assert _unit(client, pid, default_rent="-5").status_code == 422
    assert _unit(client, pid, label="   ").status_code == 422
    assert _unit(client, pid, unit_type="castle").status_code == 422


def test_other_company_ids_are_404(client, owner_engine):
    _setup(owner_engine, client)
    pid = _prop(client).json()["id"]
    uid = _unit(client, pid).json()["id"]
    other = client.__class__(client.app)
    _setup(owner_engine, other, name="Beta", email="b@beta.co.ke")
    assert other.get(f"/api/properties/{pid}").status_code == 404
    assert other.patch(f"/api/properties/{pid}", json={"name": "x"}).status_code == 404
    assert other.post(f"/api/properties/{pid}/archive").status_code == 404
    assert other.get(f"/api/properties/{pid}/units").status_code == 404
    assert other.post(f"/api/properties/{pid}/units", json={
        "label": "1", "unit_type": "shop", "default_rent": 1}).status_code == 404
    assert other.patch(f"/api/units/{uid}", json={"label": "z"}).status_code == 404
    assert other.post(f"/api/units/{uid}/archive").status_code == 404
    assert other.get("/api/properties/999999").status_code == 404


def test_property_audit(client, owner_engine):
    from sqlalchemy import text

    _setup(owner_engine, client)
    pid = _prop(client).json()["id"]
    uid = _unit(client, pid).json()["id"]
    client.post(f"/api/units/{uid}/archive")
    client.post(f"/api/properties/{pid}/archive")
    with owner_engine.begin() as c:
        acts = set(c.execute(text("select action from audit_log")).scalars())
    assert {"property.created", "unit.created", "unit.archived", "property.archived"} <= acts


def test_staff_can_manage_properties(client, owner_engine):
    _setup(owner_engine, client, role="company_staff")
    assert _prop(client).status_code == 201


def test_logo_upload_and_get(client, owner_engine, storage):
    co = _setup(owner_engine, client)
    assert client.get("/api/company/logo").status_code == 404
    r = client.post("/api/company/logo", files={"file": ("l.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    assert (storage / "logos" / f"{co}.png").exists()
    g = client.get("/api/company/logo")
    assert g.status_code == 200
    assert g.headers["content-type"] == "image/png"
    assert g.content == PNG
    r = client.post("/api/company/logo", files={"file": ("l.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 200
    assert not (storage / "logos" / f"{co}.png").exists()
    assert client.get("/api/company/logo").headers["content-type"] == "image/jpeg"


def test_logo_too_big_422(client, owner_engine):
    _setup(owner_engine, client)
    big = PNG + b"\x00" * (1024 * 1024)
    r = client.post("/api/company/logo", files={"file": ("l.png", big, "image/png")})
    assert r.status_code == 422
    assert r.json() == {"detail": "invalid_logo"}


def test_logo_wrong_magic_422(client, owner_engine):
    _setup(owner_engine, client)
    r = client.post("/api/company/logo", files={"file": ("l.png", b"GIF89a....", "image/png")})
    assert r.status_code == 422
    assert r.json() == {"detail": "invalid_logo"}


def test_staff_cannot_upload_logo(client, owner_engine):
    _setup(owner_engine, client, role="company_staff")
    r = client.post("/api/company/logo", files={"file": ("l.png", PNG, "image/png")})
    assert r.status_code == 403


def _bulk(client, pid, **kw):
    body = {"prefix": "A", "start": 1, "count": 3, "unit_type": "bedsitter", "default_rent": "19000", **kw}
    return client.post(f"/api/properties/{pid}/units/bulk", json=body)


def test_bulk_units_created_with_numbered_labels(client, owner_engine):
    _setup(owner_engine, client)
    pid = _prop(client).json()["id"]
    r = _bulk(client, pid, start=8, count=3)
    assert r.status_code == 201, r.text
    assert [u["label"] for u in r.json()] == ["A8", "A9", "A10"]
    assert {u["default_rent"] for u in r.json()} == {"19000.00"}
    assert len(client.get(f"/api/properties/{pid}/units").json()) == 3


def test_bulk_units_all_or_nothing_on_duplicate(client, owner_engine):
    _setup(owner_engine, client)
    pid = _prop(client).json()["id"]
    assert _unit(client, pid, label="a2").status_code == 201
    r = _bulk(client, pid)
    assert r.status_code == 409
    assert r.json()["detail"] == "duplicate_label"
    assert r.json()["labels"] == ["a2"]
    assert [u["label"] for u in client.get(f"/api/properties/{pid}/units").json()] == ["a2"]


def test_bulk_units_validation(client, owner_engine):
    _setup(owner_engine, client)
    pid = _prop(client).json()["id"]
    assert _bulk(client, pid, count=0).status_code == 422
    assert _bulk(client, pid, count=201).status_code == 422
    assert _bulk(client, pid, default_rent="-1").status_code == 422
    assert _bulk(client, 999999).status_code == 404


def test_bulk_units_text_after_number(client, owner_engine):
    _setup(owner_engine, client)
    pid = _prop(client).json()["id"]
    r = _bulk(client, pid, prefix="B", start=1, count=3, position="after")
    assert r.status_code == 201, r.text
    assert [u["label"] for u in r.json()] == ["1B", "2B", "3B"]
    assert _bulk(client, pid, position="middle").status_code == 422


def test_property_place_details(client, owner_engine):
    _setup(owner_engine, client)
    r = _prop(client, county="  Nairobi ", sub_county="Westlands", estate="Kilimani Estate",
              notes="Blue gate, opposite the petrol station.",
              latitude="-1.292100", longitude="36.785600")
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["county"], p["sub_county"], p["estate"]) == (
        "Nairobi", "Westlands", "Kilimani Estate")
    assert p["notes"] == "Blue gate, opposite the petrol station."
    assert (p["latitude"], p["longitude"]) == (-1.2921, 36.7856)
    listed = client.get("/api/properties").json()[0]
    assert (listed["county"], listed["latitude"]) == ("Nairobi", -1.2921)
    # all optional: a plain property has none of them
    bare = _prop(client, name="Bare Court").json()
    assert [bare[k] for k in ("county", "sub_county", "estate", "notes", "latitude",
                              "longitude")] == [None] * 6
    # the pin can be cleared and the text corrected later
    r = client.patch(f"/api/properties/{p['id']}",
                     json={"latitude": None, "longitude": None, "estate": " "})
    assert r.status_code == 200, r.text
    assert (r.json()["latitude"], r.json()["longitude"], r.json()["estate"]) == (
        None, None, None)
    assert r.json()["county"] == "Nairobi"  # untouched fields stay


def test_property_place_validation(client, owner_engine):
    _setup(owner_engine, client)
    assert _prop(client, latitude="-1.29").status_code == 422  # half a pin
    assert _prop(client, latitude="91", longitude="36.8").status_code == 422
    assert _prop(client, latitude="-1.29", longitude="181").status_code == 422
    assert _prop(client, county="x" * 81).status_code == 422
    assert _prop(client, notes="x" * 2001).status_code == 422
    pid = _prop(client).json()["id"]
    assert client.patch(f"/api/properties/{pid}", json={"longitude": "36.8"}).status_code == 422


def test_statutory_numbers_saved_and_returned(client, owner_engine):
    _setup(owner_engine, client)
    body = {**SETTINGS, "kra_pin": " p051234567q ", "nssf_employer_number": " 123456 ",
            "sha_employer_code": "SHA-77"}
    r = client.put("/api/company", json=body)
    assert r.status_code == 200, r.text
    got = client.get("/api/company").json()
    assert (got["kra_pin"], got["nssf_employer_number"], got["sha_employer_code"]) == (
        "P051234567Q", "123456", "SHA-77")
    cleared = client.put("/api/company", json={**body, "kra_pin": "", "sha_employer_code": " "})
    assert cleared.json()["kra_pin"] is None and cleared.json()["sha_employer_code"] is None
    assert cleared.json()["nssf_employer_number"] == "123456"


def test_statutory_numbers_kept_when_omitted(client, owner_engine):
    _setup(owner_engine, client)
    client.put("/api/company", json={**SETTINGS, "kra_pin": "P051234567Q",
                                     "nssf_employer_number": "123456", "sha_employer_code": "S1"})
    got = client.put("/api/company", json=SETTINGS).json()
    assert (got["kra_pin"], got["nssf_employer_number"], got["sha_employer_code"]) == (
        "P051234567Q", "123456", "S1")


def test_invalid_kra_pin_rejected(client, owner_engine):
    _setup(owner_engine, client)
    for bad in ("P05123456Q", "1051234567Q", "P051234567", "PP51234567Q", "P0512345678Q", "P\u0660\u0665\u0661\u0662\u0663\u0664\u0665\u0666\u0667Q"):
        r = client.put("/api/company", json={**SETTINGS, "kra_pin": bad})
        assert r.status_code == 422 and r.json()["detail"] == "invalid_kra_pin", bad
    assert client.get("/api/company").json()["kra_pin"] is None

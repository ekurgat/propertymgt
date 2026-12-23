"""Seed a realistic demo company through the API of a running TenMS server (ENV=dev).

    python scripts/seed_demo.py [--base-url http://localhost:8000] [--name "Kilima Homes"]

Creates "Kilima Homes" (approved): 2 properties, 14 units, 12 tenants (11 active, 1 moved
out), monthly meter readings, three issued billing runs with payments (mostly paid, two
partial, two in arrears, one M-Pesa statement with an unmatched payment in suspense), a draft
run for the current month and one tenant with a portal login.

Everything goes through the API, so the ledger rules are the application's own. Idempotent:
when a company with the name already exists its seed is skipped (pass --name for another one;
removing a company is not offered because the ledger is append-only by design).

Finally HR & Payroll is switched on for the company and 4 employees are added (M-Pesa, bank,
cash and a disability-exempt one with a staff loan) with 2 pay grades, unless it already has
employees.

Last, five expenses (previous and current month) and an opening cash balance are added, unless
they are already there (seed_finance).

The demo logins are written to backend/.env (gitignored) as DEMO_ADMIN_EMAIL /
DEMO_ADMIN_PASSWORD, DEMO_STAFF_EMAIL / DEMO_STAFF_PASSWORD and DEMO_TENANT_EMAIL /
DEMO_TENANT_PASSWORD. Passwords are never printed.
"""

import argparse
import random
import re
import secrets
import sys
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from devapi import BACKEND_DIR, Api, invitation_token, outbox_mark, platform_admin, read_env, set_env_values

TZ = ZoneInfo("Africa/Nairobi")
D = Decimal

PROPERTIES = [
    ("Kilima Court", "Argwings Kodhek Rd, Kilimani, Nairobi", None, [
        ("A1", "two_bedroom", 38000, "KC-0411"), ("A2", "two_bedroom", 38000, "KC-0412"),
        ("A3", "one_bedroom", 26000, "KC-0413"), ("A4", "one_bedroom", 26000, "KC-0414"),
        ("B1", "three_bedroom", 55000, "KC-0421"), ("B2", "studio", 18000, "KC-0422"),
        ("B3", "studio", 18000, "KC-0423"), ("G1", "shop", 30000, "KC-0401"),
    ]),
    ("Mvule Gardens", "Limuru Rd, Ruaka", "120", [
        ("M1", "bedsitter", 9500, "MV-101"), ("M2", "bedsitter", 9500, "MV-102"),
        ("M3", "one_bedroom", 16000, "MV-103"), ("M4", "one_bedroom", 16000, "MV-104"),
        ("M5", "two_bedroom", 24000, "MV-105"), ("M6", "two_bedroom", 24000, "MV-106"),
    ]),
]

# unit, title, name, phone, start day (of the month four months back), charges, behaviour
#   behaviour per issued run (oldest first): 1 = pays in full, a fraction = part payment,
#   0 = nothing, "stmt" = pays in full late, through the M-Pesa statement upload
TENANTS = [
    ("A1", "Ms", "Wanjiru Kamau", "0712 345 678", 1,
     [("internet", "Internet (20 Mbps)", 2500)], [1, 1, D("0.7")]),
    ("A2", "Mr", "Brian Otieno", "0722 118 904", 1,
     [("internet", "Internet (20 Mbps)", 2500), ("service_charge", "Service charge", 3000)],
     [1, 1, 1]),
    ("A3", "Mrs", "Faith Njoroge", "0733 562 017", 1, [], [1, 1, 1]),
    ("A4", "Mr", "Kevin Mutua", "0745 990 312", 1, [], [1, 0, 0]),
    ("B1", "Dr", "Amina Hassan", "0701 774 455", 15,
     [("service_charge", "Service charge", 3000)], [1, 1, 1]),
    ("B2", "Mr", "Peter Kiprotich", "0790 203 661", 1, [], [1, 1, D("0.5")]),
    ("G1", "Ms", "Grace Akinyi", "0724 880 129", 1,
     [("garbage", "Garbage collection", 500)], [1, 1, 1]),
    ("M1", "Mr", "Daniel Kipchumba", "0757 410 222", 1,
     [("garbage", "Garbage collection", 300)], [1, 1, 1]),
    ("M2", "Ms", "Esther Chebet", "0768 331 908", 1,
     [("garbage", "Garbage collection", 300)], [1, 1]),  # moves out after the 2nd run
    ("M3", "Mr", "Joseph Mwangi", "0711 652 830", 1,
     [("garbage", "Garbage collection", 300)], [1, D("0.5"), 0]),
    ("M5", "Ms", "Mercy Atieno", "0729 044 517", 10,
     [("garbage", "Garbage collection", 300)], [1, 1, "stmt"]),
    ("M6", "Mr", "Samuel Kariuki", "0741 285 376", 1,
     [("garbage", "Garbage collection", 300)], [1, 1, "stmt"]),
]
PORTAL_TENANT = "Wanjiru Kamau"
STAFF_USER = "Naliaka Wekesa"
MOVED_OUT = "Esther Chebet"
METHODS = ["mpesa"] * 7 + ["bank", "cash"]


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "demo"


def email_for(name: str, domain: str) -> str:
    return f"{slug(name).replace('-', '.')}@{domain}"


class Seeder:
    def __init__(self, base: str, name: str) -> None:
        self.base, self.name = base, name
        self.domain = f"{slug(name)}.test"
        self.rng = random.Random(20261205)
        self.today = datetime.now(TZ).date()
        self.current = self.today.replace(day=1)
        self.staff = Api(base)
        self.units: dict[str, dict] = {}  # label -> unit
        self.tenancies: dict[str, dict] = {}  # tenant name -> {tenancy_id, tenant_id, ...}
        self.readings: dict[int, Decimal] = {}  # unit id -> latest value
        self.used_refs: set[str] = set()

    # ------------------------------------------------------------ helpers
    def ref(self) -> str:
        while True:
            r = "T" + "".join(self.rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789")
                              for _ in range(9))
            if r not in self.used_refs:
                self.used_refs.add(r)
                return r

    def paid_at(self, day: date) -> str:
        day = min(day, self.today)
        return f"{day.isoformat()}T{self.rng.randint(7, 20):02d}:{self.rng.randint(0, 59):02d}:00"

    def stamp(self, day: date) -> str:
        """Statement 'Completion Time' (Nairobi local)."""
        return self.paid_at(day).replace("T", " ")

    def balance(self, who: str) -> Decimal:
        t = self.tenancies[who]
        detail = self.staff.get(f"/tenants/{t['tenant_id']}")
        ty = next(x for x in detail["tenancies"] if x["id"] == t["tenancy_id"])
        return D(ty["balance"])

    def pay(self, who: str, amount: Decimal, day: date, method: str | None = None) -> None:
        t = self.tenancies[who]
        method = method or self.rng.choice(METHODS)
        self.staff.post("/payments", {
            "tenancy_id": t["tenancy_id"], "amount": str(amount), "method": method,
            "paid_at": self.paid_at(day),
            "reference": self.ref() if method in ("mpesa", "bank") else None,
            "payer_name": who.upper() if method == "mpesa" else who,
            "payer_phone": t["phone"].replace(" ", "") if method == "mpesa" else None,
        }, expect=201)

    def read_meters(self, on: date, labels: list[str]) -> None:
        rows = []
        for label in labels:
            u = self.units[label]
            step = D(self.rng.randint(15, 40) if u["unit_type"] == "shop"
                     else self.rng.randint(35, 140)) / 10
            self.readings[u["id"]] += step
            rows.append({"unit_id": u["id"], "value": str(self.readings[u["id"]])})
        self.staff.post("/readings/bulk", {"reading_date": on.isoformat(), "readings": rows})

    # ------------------------------------------------------------ steps
    def company(self) -> tuple[str, str]:
        admin_email = f"admin@{self.domain}"
        admin_pw = secrets.token_urlsafe(14)
        me = self.staff.post("/signup", {
            "company_name": self.name, "full_name": "Achieng Odera", "email": admin_email,
            "phone": "0722 456 789", "password": admin_pw}, expect=201)
        company_id = me["active_company_id"]
        platform = Api(self.base)
        try:
            platform.login(*platform_admin())
            platform.post(f"/platform/companies/{company_id}/approve")
        finally:
            platform.close()
        self.staff.post("/auth/refresh")
        c = self.staff.get("/company")
        for k in ("id", "status"):
            c.pop(k)
        c.update(email=f"accounts@{self.domain}", phone="0722 456 789",
                 po_box="P.O. Box 10245-00100", address="Argwings Kodhek Rd, Kilimani, Nairobi",
                 paybill="522533", water_rate="150.00", billing_day=25, due_day=5,
                 move_in_charge_mode="prorated")
        self.staff.put("/company", c)
        return admin_email, admin_pw

    def properties(self) -> None:
        for name, location, rate, units in PROPERTIES:
            p = self.staff.post("/properties", {"name": name, "location": location,
                                                "water_rate_override": rate}, expect=201)
            for label, utype, rent, meter in units:
                u = self.staff.post(f"/properties/{p['id']}/units", {
                    "label": label, "unit_type": utype, "default_rent": str(rent),
                    "water_meter_number": meter}, expect=201)
                self.units[label] = u
                self.readings[u["id"]] = D(self.rng.randint(80, 900))

    def enrol(self, start_month: date) -> None:
        for label, title, name, phone, day, charges, _ in TENANTS:
            u = self.units[label]
            start = start_month.replace(day=day)
            out = self.staff.post("/tenants/enrol", {
                "title": title, "full_name": name, "email": email_for(name, self.domain),
                "phone": phone, "id_number": str(self.rng.randint(21_000_000, 38_999_999)),
                "emergency_name": "Next of kin", "emergency_phone": "0700 000 000",
                "unit_id": u["id"], "start_date": start.isoformat(),
                "deposit_amount": u["default_rent"],
                "charges": [{"category": c, "name": n, "amount": str(a)} for c, n, a in charges],
                "opening_reading": str(self.readings[u["id"]]),
            }, expect=201)
            self.tenancies[name] = {"tenant_id": out["tenant_id"],
                                    "tenancy_id": out["tenancy_id"], "label": label,
                                    "phone": phone, "account": out["account_number"]}
            # deposit and first month paid on moving in
            self.pay(name, self.balance(name), start, "mpesa")

    def active_labels(self, n_run: int) -> list[str]:
        return [t[0] for t in TENANTS if len(t[6]) > n_run]

    def issued_run(self, n_run: int, period: date, statement: list) -> None:
        self.read_meters(add_months(period, -1).replace(day=28), self.active_labels(n_run))
        r = self.staff.post("/billing-runs", {"period": period.isoformat()}, expect=201)
        self.staff.post(f"/billing-runs/{r['id']}/issue")
        for _, _, name, _, _, _, plan in TENANTS:
            if len(plan) <= n_run:
                continue
            what = plan[n_run]
            due = self.balance(name)
            if due <= 0 or what == 0:
                continue
            if what == "stmt":
                statement.append((name, due))
                continue
            amount = (due * D(what)).quantize(D("1"), rounding=ROUND_HALF_UP)
            self.pay(name, amount, period + timedelta(days=self.rng.randint(0, 6)))

    def move_out(self, period: date) -> None:
        """The tenant leaves at the end of `period`'s month: final water reading, the deposit
        applied, the credit left over refunded."""
        t = self.tenancies[MOVED_OUT]
        u = self.units[t["label"]]
        end = add_months(period, 1) - timedelta(days=1)
        self.readings[u["id"]] += D("6.4")
        self.staff.post(f"/tenancies/{t['tenancy_id']}/end", {
            "end_date": end.isoformat(), "final_reading": str(self.readings[u["id"]]),
            "apply_deposit": True})
        credit = -self.balance(MOVED_OUT)
        if credit > 0:
            self.staff.post(f"/tenancies/{t['tenancy_id']}/refund", {
                "amount": str(credit), "reason": "Deposit balance refunded by M-Pesa"},
                expect=201)

    def upload_statement(self, rows: list) -> None:
        """Late payments through an M-Pesa PayBill statement, plus one payment whose account
        number was mistyped (unmatched, lands in suspense)."""
        header = ("Receipt No.,Completion Time,Details,Transaction Status,Paid In,Withdrawn,"
                  "Balance,A/C No.,Other Party Info")
        lines = [header]
        day = self.current + timedelta(days=1)
        for name, amount in rows:
            t = self.tenancies[name]
            phone = "254" + t["phone"].replace(" ", "")[1:]
            lines.append(f"{self.ref()},{self.stamp(day)},"
                         f"Pay Bill Online,Completed,\"{amount:,.2f}\",,,{t['account']},"
                         f"{phone} - {name.upper()}")
            day += timedelta(days=1)
        when = self.stamp(self.current + timedelta(days=2))
        lines.append(f"{self.ref()},{when},Pay Bill Online,Completed,\"12,000.00\",,,A1O04,"
                     "254733918204 - JOHN NDEGWA")  # mistyped account (A1004): unmatched
        lines.append(f"{self.ref()},{when},Business Charge,Completed,,55.00,,,")
        res = self.staff.request("POST", "/statements", files={
            "file": (f"mpesa-statement-{self.current:%Y-%m}.csv",
                     ("\n".join(lines) + "\n").encode(), "text/csv")}, expect=201).json()
        self.staff.post(f"/statements/{res['id']}/commit")

    def portal_user(self) -> tuple[str, str]:
        t = self.tenancies[PORTAL_TENANT]
        email = email_for(PORTAL_TENANT, self.domain)
        password = secrets.token_urlsafe(14)
        mark = outbox_mark()
        self.staff.post(f"/tenants/{t['tenant_id']}/invite", expect=201)
        token = invitation_token(email, mark)
        tenant = Api(self.base)
        try:
            tenant.post(f"/invitations/{token}/accept", {"password": password})
        finally:
            tenant.close()
        return email, password

    def staff_user(self) -> tuple[str, str]:
        """Invite a company_staff user and accept the invitation."""
        email = email_for(STAFF_USER, self.domain)
        password = secrets.token_urlsafe(14)
        mark = outbox_mark()
        self.staff.post("/staff/invitations", {"email": email, "full_name": STAFF_USER,
                                               "role": "company_staff"}, expect=201)
        token = invitation_token(email, mark)
        member = Api(self.base)
        try:
            member.post(f"/invitations/{token}/accept", {"password": password})
        finally:
            member.close()
        return email, password

    def run(self) -> None:
        periods = [add_months(self.current, n) for n in (-3, -2, -1)]
        # Logins go to .env as soon as each user exists, so a later failure keeps them.
        admin_email, admin_pw = self.company()
        set_env_values({"DEMO_ADMIN_EMAIL": admin_email, "DEMO_ADMIN_PASSWORD": admin_pw})
        print(f"company '{self.name}' created and approved (DEMO_ADMIN_* in backend/.env)")
        staff_email, staff_pw = self.staff_user()
        set_env_values({"DEMO_STAFF_EMAIL": staff_email, "DEMO_STAFF_PASSWORD": staff_pw})
        print(f"staff login for {STAFF_USER} (DEMO_STAFF_* in backend/.env)")
        self.properties()
        print(f"{len(PROPERTIES)} properties, {len(self.units)} units")
        self.enrol(add_months(self.current, -4))
        print(f"{len(TENANTS)} tenants enrolled, move-in invoices paid")
        tenant_email, tenant_pw = self.portal_user()
        set_env_values({"DEMO_TENANT_EMAIL": tenant_email, "DEMO_TENANT_PASSWORD": tenant_pw})
        print(f"portal login for {PORTAL_TENANT} (DEMO_TENANT_* in backend/.env)")
        statement: list = []
        for n, period in enumerate(periods):
            self.issued_run(n, period, statement)
            if n == 1:
                self.move_out(period)
            print(f"run {period:%B %Y} issued, payments recorded")
        self.upload_statement(statement)
        print("M-Pesa statement committed (1 payment unmatched, in suspense)")
        self.read_meters(add_months(self.current, 0) - timedelta(days=3),
                         self.active_labels(2))
        self.staff.post("/billing-runs", {"period": self.current.isoformat()}, expect=201)
        print(f"draft run {self.current:%B %Y} generated")


# ---------------------------------------------------------------- HR & payroll
# name, job title, department, pay method, basic (gross), extra fields
EMPLOYEES = [
    ("Joyce Wambui", "Caretaker", "Maintenance", "mpesa", 18000,
     {"phone": "0712 000 101", "id_number": "27145501", "kra_pin": "A001234567B",
      "start": -8}),
    ("Hassan Omar", "Security Guard", "Security", "bank", 22000,
     {"phone": "0722 000 102", "id_number": "28245502", "kra_pin": "A002345678C",
      "bank_name": "Equity Bank", "bank_branch": "Kilimani",
      "bank_account_number": "0170192837465", "bank_account_name": "Hassan Omar",
      "start": -14}),
    ("Lucy Naliaka", "Cleaner", "Maintenance", "cash", 14000,
     {"phone": "0733 000 103", "id_number": "29345503", "kra_pin": "A003456789D",
      "start": -5}),
    ("Peter Njenga", "Property Manager", "Management", "mpesa", 85000,
     {"phone": "0745 000 104", "id_number": "24445504", "kra_pin": "A004567890E",
      "disability_exempt": True, "disability_cert_number": "NCPWD/2024/0457",
      "start": -30, "loan": True}),
]


# Obviously fake but well-formed company statutory numbers for the return files.
STATUTORY = {"kra_pin": "P000000000A", "nssf_employer_number": "00000000",
             "sha_employer_code": "SHA-DEMO-0001"}


def set_statutory_numbers(api: Api) -> None:
    """Give the company its three statutory numbers, only the ones not set yet."""
    c = api.get("/company")
    missing = {k: v for k, v in STATUTORY.items() if not c.get(k)}
    if not missing:
        print("statutory numbers already set: left as is")
        return
    sys.path.insert(0, str(BACKEND_DIR))
    from app.company.router import CompanySettingsIn
    body = {k: v for k, v in c.items() if k in CompanySettingsIn.model_fields}
    body.update(missing)
    api.put("/company", body)
    print("statutory numbers set: " + ", ".join(missing))


def seed_hr(base: str, name: str) -> None:
    """Switch HR on for the company and add demo employees through the API. Idempotent: does
    nothing when the company already has employees."""
    domain = f"{slug(name)}.test"
    platform = Api(base)
    try:
        platform.login(*platform_admin())
        company = next(c for c in platform.get("/platform/companies")
                       if c["name"].strip().lower() == name.strip().lower())
        platform.post(f"/platform/companies/{company['id']}/hr", {"enabled": True})
    finally:
        platform.close()

    env = read_env()
    email = env.get("DEMO_ADMIN_EMAIL", f"admin@{domain}")
    password = env.get("DEMO_ADMIN_PASSWORD")
    if not password:
        print("HR switched on; DEMO_ADMIN_PASSWORD not in backend/.env, employees not seeded.")
        return
    api = Api(base)
    try:
        api.login(email, password)
        set_statutory_numbers(api)
        if api.get("/hr/employees"):
            print("HR on; employees already exist: nothing to add.")
            return
        today = datetime.now(TZ).date()
        month = today.replace(day=1)
        props = api.get("/properties")
        grades = {}
        for gname, code, lo, hi in (("Support staff", "S1", 10000, 30000),
                                    ("Management", "M1", 60000, 120000)):
            grades[code] = api.post("/hr/grades", {"name": gname, "code": code,
                                                   "min_basic": str(lo), "max_basic": str(hi)},
                                    expect=201)
        for i, (full, title, dept, method, basic, extra) in enumerate(EMPLOYEES):
            extra = dict(extra)
            start = add_months(month, extra.pop("start"))
            loan = extra.pop("loan", False)
            body = {"full_name": full, "job_title": title, "department": dept,
                    "pay_method": method, "start_date": start.isoformat(),
                    "employment_type": "permanent", "property_id": props[i % len(props)]["id"],
                    **extra}
            if method == "mpesa":
                body["mpesa_number"] = extra["phone"]
            emp = api.post("/hr/employees", body, expect=201)
            grade = grades["M1"] if basic >= 60000 else grades["S1"]
            api.post(f"/hr/employees/{emp['id']}/pay", {
                "effective_from": start.isoformat(), "pay_basis": "gross",
                "amount": str(basic), "grade_id": grade["id"], "reason": "Appointment"},
                expect=201)
            if loan:
                api.post(f"/hr/employees/{emp['id']}/loans", {
                    "kind": "loan", "principal": "60000", "instalment": "10000",
                    "start_month": month.isoformat(), "notes": "Staff loan (demo)"}, expect=201)
            print(f"employee {emp['number']} {full} ({method}"
                  f"{', loan' if loan else ''}{', disability exempt' if body.get('disability_exempt') else ''})")
    finally:
        api.close()


# ---------------------------------------------------------------- expenses & opening cash
REQUEST_TITLE = "Burst pipe in the Block A kitchen"
OPENING_CASH = "250000.00"


def existing_expenses(api: Api) -> set[tuple[str, str | None]]:
    """(description, payee) of every expense, whatever its date, voided ones included."""
    out = set()
    for state in ("all", "voided"):
        for e in api.get(f"/expenses?state={state}")["rows"]:
            out.add((e["description"], e["payee"]))
    return out


def seed_finance(base: str, name: str) -> None:
    """Five expenses in the previous and current month across both properties (one unpaid, one
    statutory remittance, one linked to a maintenance request) and the opening cash balance
    (250,000 as at the first of the previous month). Idempotent: the request is looked up by
    title, an expense by description + payee (any date), and the opening balance is only set while empty."""
    env = read_env()
    password = env.get("DEMO_ADMIN_PASSWORD")
    if not password:
        print("DEMO_ADMIN_PASSWORD not in backend/.env: expenses not seeded.")
        return
    email = env.get("DEMO_ADMIN_EMAIL", f"admin@{slug(name)}.test")
    today = datetime.now(TZ).date()
    current = today.replace(day=1)
    previous = add_months(current, -1)

    def on(month: date, day: int) -> date:
        return min(month.replace(day=day), today)

    api = Api(base)
    try:
        api.login(email, password)
        props = {p["name"]: p for p in api.get("/properties")}
        court, gardens = props["Kilima Court"], props["Mvule Gardens"]

        request = next((r for r in api.get("/maintenance") if r["title"] == REQUEST_TITLE), None)
        if request is None:
            request = api.post("/maintenance", {
                "kind": "maintenance", "category": "plumbing", "title": REQUEST_TITLE,
                "description": "Pipe under the sink burst; plumber called out.",
                "property_id": court["id"], "priority": "high"}, expect=201)

        # (date, category, description, amount, property, payee, (method, paid on) or None, request)
        rows = [
            (on(previous, 8), "repairs", "Plumber: burst pipe, Block A kitchen", "12500.00",
             court, "Mwangi Plumbing Works", ("mpesa", on(previous, 9)), request),
            (on(previous, 12), "security", "Security guard services", "22000.00",
             court, "Ulinzi Guards Ltd", ("bank", on(previous, 14)), None),
            (on(previous, 20), "garbage", "Garbage collection contract", "6000.00",
             gardens, "Ruaka Waste Handlers", ("cash", on(previous, 21)), None),
            (on(current, 5), "statutory_remittance",
             "PAYE, NSSF, SHIF and Housing Levy remittance", "18400.00",
             gardens, "Kenya Revenue Authority", ("bank", on(current, 6)), None),
            (on(current, 9), "utilities", "Common area electricity", "9800.00",
             court, "Kenya Power", None, None),
        ]
        # Looked up by description and payee over all dates, voided rows included, so a later
        # day or month (or a voided demo row) never causes a second copy.
        have = existing_expenses(api)
        added = 0
        for day, cat, desc, amount, prop, payee, paid, req in rows:
            if (desc, payee) in have:
                continue
            body = {"expense_date": day.isoformat(), "category": cat, "description": desc,
                    "amount": amount, "property_id": prop["id"], "payee": payee,
                    "status": "paid" if paid else "unpaid",
                    "maintenance_request_id": req["id"] if req else None}
            if paid:
                body.update(pay_method=paid[0], paid_on=paid[1].isoformat())
            api.post("/expenses", body, expect=201)
            added += 1
        print(f"expenses: {added} added, {len(rows) - added} already there")

        c = api.get("/company")
        if c.get("opening_cash_balance") is None:
            # PUT /company takes the whole settings body: build it from the schema's own fields.
            sys.path.insert(0, str(BACKEND_DIR))
            from app.company.router import CompanySettingsIn
            c = {k: v for k, v in c.items() if k in CompanySettingsIn.model_fields}
            c.update(opening_cash_balance=OPENING_CASH, opening_cash_date=previous.isoformat())
            api.put("/company", c)
            print(f"opening cash {OPENING_CASH} as at {previous.isoformat()} set")
        else:
            print("opening cash already set: left as is")
    finally:
        api.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--name", default="Kilima Homes")
    args = ap.parse_args()

    platform = Api(args.base_url)
    try:
        platform.login(*platform_admin())
        names = {c["name"].strip().lower() for c in platform.get("/platform/companies")}
    finally:
        platform.close()
    if args.name.strip().lower() in names:
        print(f"'{args.name}' already exists: skipping the company seed "
              "(use --name for another company).")
    else:
        seeder = Seeder(args.base_url, args.name)
        try:
            seeder.run()
        finally:
            seeder.staff.close()
    seed_hr(args.base_url, args.name)
    seed_finance(args.base_url, args.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())

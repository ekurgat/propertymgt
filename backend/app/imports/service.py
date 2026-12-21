"""Portfolio import (spec §8.6): onboard a company's current tenants from a spreadsheet.

upload → `parse` + `validate` → stored `preview` → `commit` (all or nothing) → `rollback`
(allowed until an invoice or payment touches an imported tenancy).

One row per tenancy. Rows sharing a property name (case-insensitive) share the property: the
first row creates it, later rows reuse it; a name that already exists in the company is reused.
Units likewise (by property + label); an existing unit must be vacant. Rows sharing an email
share the tenant (an existing tenant of the company with that email is reused).

Money:
- `opening_balance` (arrears +, credit −) posts one ledger `opening_balance` entry;
- `deposit_held` posts a pair of `deposit_held` entries, +X 'deposit' and −X 'deposit_paid':
  charged and paid before TenMS, so the balance is unchanged, there is no charge (invoice) and
  no payment, and `billing.service.deposit_held` counts the +X. The tenancy's deposit_amount
  is X.
Both are dated the commit date (the cut-over): the opening balance is the balance as at the
import, so its age (arrears report) starts then; the true age of old debt is unknown.
No invoice is created. The opening balance covers every period billed before the import, so
the tenancy's `billed_through` is the latest period with an issued billing run (none: null);
runs for periods up to it skip the tenancy, and the next one bills it with B/F = the opening
balance.

Everything runs in the caller's transaction under its RLS context; nothing here commits.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, get_args

from sqlalchemy import delete, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock
from app.billing import service
from app.billing.service import ZERO, money
from app.errors import DomainError
from app.models import (
    BillingRun,
    Invitation,
    Invoice,
    LedgerEntry,
    MeterReading,
    MoveOutCharge,
    Payment,
    PortfolioImport,
    Property,
    Tenancy,
    TenancyCharge,
    TenancyDocument,
    Tenant,
    Unit,
)
from app.payments.statements import parse_amount
from app.properties.schemas import UnitType
from app.readings import service as readings
from app.tenants.service import flush_tenancy

COLUMNS = (
    "property", "location", "unit", "unit_type", "default_rent", "meter_number",
    "tenant_title", "tenant_name", "email", "phone", "id_number", "start_date", "monthly_rent",
    "deposit_held", "opening_balance", "last_reading", "last_reading_date", "account_number",
    "internet", "service_charge", "garbage",
)  # fmt: skip
REQUIRED_COLUMNS = ("property", "unit", "tenant_name", "start_date")
CHARGES = (("internet", "Internet"), ("service_charge", "Service charge"),
           ("garbage", "Garbage"))
UNIT_TYPES = frozenset(get_args(UnitType))
MAX_MONEY = Decimal("9999999999.99")  # numeric(12,2)
ACCOUNT_RE = re.compile(r"[A-Z0-9-]{1,20}")  # kept account numbers (after upper-casing)
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d")
# created_ids keys, in rollback (delete) order: children first
CREATED_KEYS = ("ledger_entries", "meter_readings", "tenancy_charges", "tenancies", "tenants",
                "units", "properties")
MODELS = {"ledger_entries": LedgerEntry, "meter_readings": MeterReading,
          "tenancy_charges": TenancyCharge, "tenancies": Tenancy, "tenants": Tenant,
          "units": Unit, "properties": Property}


def template_csv() -> str:
    """The template: the header row only (one sheet, one row per tenancy)."""
    return ",".join(COLUMNS) + "\r\n"


# ---------------------------------------------------------------- parsing

def cell(v: Any) -> str | None:
    """A cell as trimmed text (None when blank). XLSX dates → ISO; whole floats lose '.0'."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    s = str(v).strip()
    return s or None


def header_key(h: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(h or "").strip().lower())


def parse(table: list[list[Any]], columns: tuple[str, ...] = COLUMNS,
          required: tuple[str, ...] = REQUIRED_COLUMNS) -> list[dict]:
    """Table → rows `{"line", "data": {column: text | None}}` (every template column).

    The header is the first non-blank row; columns are matched by name (case, spaces and
    hyphens ignored), unknown columns are ignored, blank rows skipped. 422 import_empty /
    import_columns_missing (with `columns`). `columns` / `required` default to the tenant
    template's; the employee import passes its own.
    """
    header_at = next((i for i, row in enumerate(table) if any(cell(c) for c in row)), None)
    if header_at is None:
        raise DomainError(422, "import_empty")
    cols: dict[str, int] = {}
    for j, h in enumerate(table[header_at]):
        key = header_key(h)
        if key in columns and key not in cols:
            cols[key] = j
    missing = [c for c in required if c not in cols]
    if missing:
        raise DomainError(422, "import_columns_missing", columns=missing)
    rows = []
    for i, row in enumerate(table[header_at + 1:], start=header_at + 2):
        if not any(cell(c) for c in row):
            continue
        rows.append({"line": i, "data": {
            c: (cell(row[cols[c]]) if c in cols and cols[c] < len(row) else None)
            for c in columns}})
    if not rows:
        raise DomainError(422, "import_empty")
    return rows


def name_key(name: str) -> str:
    """Names compare ignoring case and extra spaces."""
    return " ".join(name.split()).casefold()


def parse_date(s: str) -> date | None:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------- validation

@dataclass
class Plan:
    """A valid row, normalised: what commit creates for it."""

    line: int
    property: str
    location: str | None
    unit: str
    unit_type: str | None
    default_rent: Decimal | None
    meter_number: str | None
    title: str | None
    name: str
    email: str | None
    phone: str | None
    id_number: str | None
    start_date: date
    monthly_rent: Decimal
    deposit: Decimal
    opening: Decimal
    reading: Decimal | None
    reading_date: date | None
    account: str | None
    charges: list[tuple[str, str, Decimal]] = field(default_factory=list)
    property_id: int | None = None  # existing
    unit_id: int | None = None  # existing
    tenant_id: int | None = None  # existing
    reading_exists: bool = False  # same reading already recorded: nothing to create


class _Row:
    """Reads one row's cells, collecting errors as {field, code}."""

    def __init__(self, data: dict, today: date):
        self.data, self.today, self.errors = data, today, []

    def err(self, col: str, code: str) -> None:
        if not any(e["field"] == col for e in self.errors):  # first error per field
            self.errors.append({"field": col, "code": code})

    def text(self, col: str, *, required: bool = False) -> str | None:
        v = self.data.get(col)
        if v is None and required:
            self.err(col, "required")
        return v

    def money(self, col: str, *, signed: bool = False) -> Decimal | None:
        s = self.data.get(col)
        if s is None:
            return None
        v = parse_amount(s)
        if v is None or abs(v) > MAX_MONEY:
            self.err(col, "invalid_amount")
            return None
        if v < 0 and not signed:
            self.err(col, "negative_amount")
            return None
        return v

    def date(self, col: str, *, required: bool = False) -> date | None:
        s = self.text(col, required=required)
        if s is None:
            return None
        d = parse_date(s)
        if d is None:
            self.err(col, "invalid_date")
        elif d > self.today:
            self.err(col, "date_in_future")
            return None
        return d


def _lookups(db: Session, rows: list[_Row]) -> dict:
    """Existing company data the rows refer to (one query per kind)."""
    names = {r.data["property"].casefold() for r in rows if r.data.get("property")}
    props = {p.name.casefold(): p for p in db.scalars(
        select(Property).where(func.lower(Property.name).in_({n.lower() for n in names}))
    )} if names else {}
    units = {(u.property_id, u.label.casefold()): u for u in db.scalars(
        select(Unit).where(Unit.property_id.in_([p.id for p in props.values()]))
    )} if props else {}
    unit_ids = [u.id for u in units.values()]
    occupied = set(db.scalars(select(Tenancy.unit_id).where(
        Tenancy.unit_id.in_(unit_ids), Tenancy.status == "active"))) if unit_ids else set()
    last_end = dict(db.execute(
        select(Tenancy.unit_id, func.max(Tenancy.end_date)).where(Tenancy.unit_id.in_(unit_ids))
        .group_by(Tenancy.unit_id)).all()) if unit_ids else {}
    emails = {r.data["email"].strip().lower() for r in rows if r.data.get("email")}
    tenants = {t.email: (t.id, t.full_name) for t in db.scalars(
        select(Tenant).where(Tenant.email.in_(emails)))} if emails else {}
    accounts = {r.data["account_number"].strip().upper() for r in rows
                if r.data.get("account_number")}
    taken = set(db.scalars(select(func.upper(Tenancy.account_number)).where(
        func.upper(Tenancy.account_number).in_(accounts)))) if accounts else set()
    return {"props": props, "units": units, "occupied": occupied, "last_end": last_end,
            "tenants": tenants, "taken": taken}


def _check_reading(db: Session, r: _Row, plan: Plan) -> None:
    """An existing unit's readings: the imported one must fit between them (save_reading
    rules); the same value on the same date is already recorded."""
    same = db.scalar(select(MeterReading.value).where(
        MeterReading.unit_id == plan.unit_id, MeterReading.reading_date == plan.reading_date))
    if same is not None:
        if same != plan.reading:
            r.err("last_reading", "reading_exists")
        plan.reading_exists = True
        return
    prev = db.scalar(select(MeterReading.value).where(
        MeterReading.unit_id == plan.unit_id, MeterReading.reading_date < plan.reading_date)
        .order_by(MeterReading.reading_date.desc()).limit(1))
    nxt = db.scalar(select(MeterReading.value).where(
        MeterReading.unit_id == plan.unit_id, MeterReading.reading_date > plan.reading_date)
        .order_by(MeterReading.reading_date).limit(1))
    if prev is not None and plan.reading < prev:
        r.err("last_reading", "reading_below_previous")
    elif nxt is not None and plan.reading > nxt:
        r.err("last_reading", "reading_above_next")


def validate(db: Session, rows: list[dict], today: date) -> tuple[list[dict], list[Plan]]:
    """Check every row against the file and the company. Returns the rows with `errors`
    ([{field, code}]) and `new_property` / `new_unit` / `new_tenant` flags, and the plans of
    the valid rows (in file order).

    Codes: required, invalid_date, date_in_future, invalid_amount, negative_amount,
    invalid_unit_type, invalid_email, property_archived, unit_archived, unit_occupied,
    tenancy_overlap, unit_repeated_in_file, duplicate_account_number (in the company),
    account_repeated_in_file, invalid_account_number (not 1–20 of A–Z, 0–9, '-'),
    email_name_mismatch (an earlier row, or the company's existing tenant with that email, has
    another name), reading_exists, reading_below_previous,
    reading_above_next.
    """
    checks = [_Row(r["data"], today) for r in rows]
    found = _lookups(db, checks)
    out, plans = [], []
    seen_units: set[tuple[str, str]] = set()
    seen_props: set[str] = set()
    seen_accounts: set[str] = set()
    seen_emails: dict[str, str] = {}  # email → first row's tenant name (_same_name key)
    for row, r in zip(rows, checks, strict=True):
        prop_name = r.text("property", required=True)
        unit_label = r.text("unit", required=True)
        name = r.text("tenant_name", required=True)
        start = r.date("start_date", required=True)
        unit_type = r.text("unit_type")
        if unit_type is not None:
            unit_type = re.sub(r"[\s\-]+", "_", unit_type.lower())
            if unit_type not in UNIT_TYPES:
                r.err("unit_type", "invalid_unit_type")
        default_rent = r.money("default_rent")
        monthly_rent = r.money("monthly_rent")
        deposit = r.money("deposit_held")
        opening = r.money("opening_balance", signed=True)
        reading = r.money("last_reading")
        reading_date = r.date("last_reading_date")
        if (r.text("last_reading") is None) != (r.text("last_reading_date") is None):
            r.err("last_reading" if r.text("last_reading") is None else "last_reading_date",
                  "required")
        charges = []
        for col, label in CHARGES:
            amount = r.money(col)
            if amount:
                charges.append((col, label, amount))
        email = r.text("email")
        if email is not None:
            email = email.lower()
            if not re.fullmatch(r"[^@\s]+@[^@\s]+", email):
                r.err("email", "invalid_email")
        account = r.text("account_number")
        account = account.upper() if account else None
        if account and not ACCOUNT_RE.fullmatch(account):
            r.err("account_number", "invalid_account_number")
            account = None

        # property and unit: existing, or created by this file
        new_property = new_unit = False
        prop = unit = None
        if prop_name:
            prop = found["props"].get(prop_name.casefold())
            new_property = prop is None and prop_name.casefold() not in seen_props
            seen_props.add(prop_name.casefold())
            if prop is not None and not prop.is_active:
                r.err("property", "property_archived")
        if prop_name and unit_label:
            key = (prop_name.casefold(), unit_label.casefold())
            if key in seen_units:
                r.err("unit", "unit_repeated_in_file")
            seen_units.add(key)
            if prop is not None:
                unit = found["units"].get((prop.id, unit_label.casefold()))
            new_unit = unit is None
            if unit is not None:
                if not unit.is_active:
                    r.err("unit", "unit_archived")
                elif unit.id in found["occupied"]:
                    r.err("unit", "unit_occupied")
                elif start and (end := found["last_end"].get(unit.id)) and start < end:
                    r.err("start_date", "tenancy_overlap")
            else:
                if unit_type is None:
                    r.err("unit_type", "required")
                if default_rent is None:
                    default_rent = monthly_rent
        if monthly_rent is None:
            monthly_rent = unit.default_rent if unit is not None else default_rent
        if monthly_rent is None and not any(e["field"] == "monthly_rent" for e in r.errors):
            r.err("monthly_rent", "required")

        # tenant: by email within the file and the company
        tenant_id = None
        new_tenant = True
        if email and not any(e["field"] == "email" for e in r.errors):
            existing = found["tenants"].get(email)
            if existing is not None:  # the company's tenant with this email: same person?
                tenant_id = existing[0]
                if name and name_key(existing[1]) != name_key(name):
                    r.err("tenant_name", "email_name_mismatch")
            if email in seen_emails:
                new_tenant = False
                if name and seen_emails[email] != name_key(name):
                    r.err("tenant_name", "email_name_mismatch")
            else:
                seen_emails[email] = name_key(name or "")
            new_tenant = new_tenant and tenant_id is None

        if account:
            if account in found["taken"]:
                r.err("account_number", "duplicate_account_number")
            elif account in seen_accounts:
                r.err("account_number", "account_repeated_in_file")
            seen_accounts.add(account)

        plan = None
        if not r.errors:
            plan = Plan(
                line=row["line"], property=prop_name, location=r.text("location"),
                unit=unit_label, unit_type=unit_type, default_rent=default_rent,
                meter_number=r.text("meter_number"), title=r.text("tenant_title"), name=name,
                email=email, phone=r.text("phone"), id_number=r.text("id_number"),
                start_date=start, monthly_rent=monthly_rent, deposit=deposit or ZERO,
                opening=opening or ZERO, reading=reading, reading_date=reading_date,
                account=account, charges=charges, property_id=prop and prop.id,
                unit_id=unit and unit.id, tenant_id=tenant_id,
            )
            if unit is not None and reading is not None:
                _check_reading(db, r, plan)
        if plan is not None and not r.errors:
            plans.append(plan)
        out.append({"line": row["line"], "data": row["data"], "errors": r.errors,
                    "new_property": new_property, "new_unit": new_unit,
                    "new_tenant": new_tenant})
    return out, plans


def summary(rows: list[dict]) -> dict:
    """Counts and money totals of a row list (totals over the valid rows)."""
    valid = [r for r in rows if not r["errors"]]

    def total(col: str) -> Decimal:
        return money(sum((parse_amount(r["data"].get(col)) or ZERO for r in valid), ZERO))

    return {
        "rows": len(rows), "valid": len(valid), "invalid": len(rows) - len(valid),
        "new_properties": sum(r["new_property"] for r in valid),
        "new_units": sum(r["new_unit"] for r in valid),
        "new_tenants": sum(r["new_tenant"] for r in valid),
        "opening_balance": total("opening_balance"), "deposit_held": total("deposit_held"),
    }


# ---------------------------------------------------------------- preview / commit

def preview(db: Session, *, company_id: int, user_id: int, filename: str,
            rows: list[dict]) -> PortfolioImport:
    """Validate parsed rows and store them as a `preview` import (nothing else written)."""
    checked, _ = validate(db, rows, clock.today())
    imp = PortfolioImport(company_id=company_id, filename=filename[:255] or "import",
                          uploaded_by=user_id, status="preview", rows=checked)
    db.add(imp)
    db.flush()
    db.refresh(imp)
    return imp


def _lock_import(db: Session, import_id: int) -> PortfolioImport:
    imp = db.scalars(select(PortfolioImport).where(PortfolioImport.id == import_id)
                     .with_for_update().execution_options(populate_existing=True)).first()
    if imp is None:
        raise DomainError(404, "not_found")
    return imp


def _flush_unique(db: Session, code: str) -> None:
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as e:
        raise DomainError(409, code) from e


def commit(db: Session, import_id: int, *, actor_user_id: int) -> PortfolioImport:
    """Create everything a preview import describes, all or nothing.

    Rows are re-validated against the current data first (after locking the existing units
    they use, so concurrent enrolments queue): any invalid row → 422 import_invalid and
    nothing is written. Per valid row: property and unit (unless existing or created by an
    earlier row), tenant (unless matched by email), tenancy (account number kept, else
    allocated), recurring charges, the last meter reading (`readings.save_reading`), and the
    opening-balance / deposit-held ledger entries (module docstring). Created ids are kept in
    `created_ids` for rollback. 409 import_not_preview; unique-index races → 409
    duplicate_name / duplicate_label / duplicate_email / unit_occupied /
    duplicate_account_number.
    """
    imp = _lock_import(db, import_id)
    if imp.status != "preview":
        raise DomainError(409, "import_not_preview")
    raw = [{"line": r["line"], "data": r["data"]} for r in imp.rows]
    today = clock.today()
    rows, plans = validate(db, raw, today)
    unit_ids = sorted({p.unit_id for p in plans if p.unit_id is not None})
    # Lock order as in enrolment: the units, then (allocation) the company row. save_reading
    # later locks the unit's active tenancies, but those are the ones created here (the units
    # are vacant), invisible to other transactions, so taking them after the company row
    # cannot deadlock.
    # Re-validate only when existing units were locked (what the first pass saw may have
    # changed before the locks); new rows are guarded by the unique indexes.
    if unit_ids:
        db.execute(select(Unit.id).where(Unit.id.in_(unit_ids)).order_by(Unit.id)
                   .with_for_update()).all()
        rows, plans = validate(db, raw, today)
    if any(r["errors"] for r in rows):
        raise DomainError(422, "import_invalid")

    created: dict[str, list[int]] = {k: [] for k in CREATED_KEYS}
    props: dict[str, int] = {}
    units: dict[tuple[int, str], int] = {}
    tenants: dict[str, int] = {}
    company_id = imp.company_id
    kept = frozenset(p.account for p in plans if p.account)  # not allocated to earlier rows
    # the opening balance covers every period billed before the import: runs for periods up
    # to the latest issued one skip these tenancies (`Tenancy.billed_through`)
    billed_through = db.scalar(select(func.max(BillingRun.period))
                               .where(BillingRun.status == "issued"))

    def add(key: str, obj, code: str | None = None) -> None:
        db.add(obj)
        if code:
            _flush_unique(db, code)
        else:
            db.flush()
        created[key].append(obj.id)

    for plan, row in zip(plans, (r for r in rows if not r["errors"]), strict=True):
        pid = plan.property_id or props.get(plan.property.casefold())
        if pid is None:
            p = Property(company_id=company_id, name=plan.property, location=plan.location)
            add("properties", p, "duplicate_name")
            pid = props[plan.property.casefold()] = p.id
        uid = plan.unit_id
        if uid is None:
            u = Unit(company_id=company_id, property_id=pid, label=plan.unit,
                     unit_type=plan.unit_type, default_rent=plan.default_rent,
                     water_meter_number=plan.meter_number)
            add("units", u, "duplicate_label")
            uid = units[(pid, plan.unit.casefold())] = u.id
        tid = plan.tenant_id or (tenants.get(plan.email) if plan.email else None)
        if tid is None:
            t = Tenant(company_id=company_id, title=plan.title, full_name=plan.name,
                       email=plan.email, phone=plan.phone, id_number=plan.id_number)
            add("tenants", t, "duplicate_email")
            tid = t.id
            if plan.email:
                tenants[plan.email] = tid
        account = plan.account or service.allocate_account_number(db, kept)
        tenancy = Tenancy(company_id=company_id, tenant_id=tid, unit_id=uid,
                          start_date=plan.start_date, monthly_rent=plan.monthly_rent,
                          deposit_amount=plan.deposit, account_number=account, status="active",
                          billed_through=billed_through)
        db.add(tenancy)
        flush_tenancy(db)
        created["tenancies"].append(tenancy.id)
        for category, name, amount in plan.charges:
            add("tenancy_charges", TenancyCharge(company_id=company_id, tenancy_id=tenancy.id,
                                                 category=category, name=name, amount=amount))
        if plan.reading is not None and not plan.reading_exists:
            reading = readings.save_reading(db, company_id=company_id, user_id=actor_user_id,
                                            unit_id=uid, on=plan.reading_date,
                                            value=plan.reading)
            created["meter_readings"].append(reading.id)
        entries = []
        if plan.opening:
            entries.append(("opening_balance", "opening_balance", plan.opening,
                            "Opening balance (imported)"))
        if plan.deposit:
            entries += [("deposit_held", "deposit", plan.deposit,
                         "Deposit held (imported): charged before TenMS"),
                        ("deposit_held", "deposit_paid", -plan.deposit,
                         "Deposit held (imported): paid before TenMS")]
        for entry_type, category, amount, description in entries:
            add("ledger_entries", LedgerEntry(
                company_id=company_id, tenancy_id=tenancy.id, entry_date=today,
                entry_type=entry_type, category=category, amount=money(amount),
                description=description, created_by=actor_user_id))
        row.update(tenancy_id=tenancy.id, account_number=account)

    imp.rows, imp.created_ids = rows, created
    imp.status, imp.committed_at = "committed", func.now()
    db.flush()
    db.refresh(imp)
    return imp


# ---------------------------------------------------------------- rollback

def _ids(imp: PortfolioImport, key: str) -> list[int]:
    return list((imp.created_ids or {}).get(key) or [])


def has_activity(db: Session, imp: PortfolioImport) -> bool:
    """An invoice (any status), a payment, a move-out charge, an agreement file, or a ledger
    entry the import did not create touches one of its tenancies."""
    ids = _ids(imp, "tenancies")
    if not ids:
        return False
    own = _ids(imp, "ledger_entries")
    return bool(db.scalar(select(
        exists().where(Invoice.tenancy_id.in_(ids))
        | exists().where(Payment.tenancy_id.in_(ids))
        | exists().where(MoveOutCharge.tenancy_id.in_(ids))
        | exists().where(TenancyDocument.tenancy_id.in_(ids))
        | exists().where(LedgerEntry.tenancy_id.in_(ids), LedgerEntry.id.not_in(own or [0]))
    )))


def rollback(db: Session, import_id: int) -> PortfolioImport:
    """Delete everything a committed import created (children first) and mark it
    rolled_back.

    Locks the import, then its tenancies (lock order), so a billing run or payment either
    sees them gone or has already touched them. 409 import_not_committed;
    409 import_has_activity (an invoice, payment, move-out charge, agreement or other ledger
    entry on its tenancies);
    409 import_in_use (an imported tenant has a portal account or invitation, or a later
    record — unit, tenancy, reading — uses an imported row; the foreign keys refuse).
    The DELETE grants are limited by policy to rows listed in a committed import
    (migration 0008).
    """
    imp = _lock_import(db, import_id)
    if imp.status != "committed":
        raise DomainError(409, "import_not_committed")
    service.lock_tenancies(db, sorted(_ids(imp, "tenancies")))
    if has_activity(db, imp):
        raise DomainError(409, "import_has_activity")
    tenant_ids = _ids(imp, "tenants")
    if tenant_ids and db.scalar(select(
        exists().where(Tenant.id.in_(tenant_ids), Tenant.user_id.is_not(None))
        | exists().where(Invitation.tenant_id.in_(tenant_ids))
    )):
        raise DomainError(409, "import_in_use")
    try:
        with db.begin_nested():
            db.execute(delete(TenancyCharge).where(
                TenancyCharge.tenancy_id.in_(_ids(imp, "tenancies"))))
            for key in CREATED_KEYS:
                ids = _ids(imp, key)
                if ids and key != "tenancy_charges":
                    model = MODELS[key]
                    n = db.execute(delete(model).where(model.id.in_(ids))).rowcount
                    if n != len(set(ids)):  # the DB policies kept rows (touched meanwhile)
                        raise DomainError(409, "import_has_activity")
    except IntegrityError as e:
        raise DomainError(409, "import_in_use") from e
    imp.status, imp.rolled_back_at = "rolled_back", func.now()
    db.flush()
    db.refresh(imp)
    return imp


"""The permission catalogue: what a company-staff role can be allowed to do.

A company admin always holds every permission. A company-staff member holds the permissions
of their role (`memberships.role_id` → `company_roles`), or of the company's default role
when none is assigned. `DEFAULT_STAFF_PERMISSIONS` is what the default "Staff" role starts
with, and what applies while a company has no default role row yet.

Some lookups stay open to every staff member because other screens depend on them: property
and unit lists, the list of billing periods, the company profile and the staff list.
"""

from typing import NamedTuple


class Permission(NamedTuple):
    key: str
    group: str
    label: str
    description: str


PERMISSIONS: tuple[Permission, ...] = (
    Permission("dashboard.view", "Dashboard", "View dashboard",
               "See the dashboard figures: collections, arrears and occupancy."),
    Permission("properties.manage", "Properties", "Manage properties and units",
               "Add, edit and archive properties and units."),
    Permission("tenants.view", "Tenants", "View tenants",
               "See tenants, their tenancies, statements and agreements."),
    Permission("tenants.manage", "Tenants", "Manage tenants",
               "Enrol tenants, edit their details and tenancy, invite them to the portal "
               "and attach agreements."),
    Permission("tenancies.end", "Tenants", "End tenancies",
               "Record move-out charges, end a tenancy, apply the deposit and refund it."),
    Permission("readings.view", "Meter readings", "View meter readings",
               "See water meter readings."),
    Permission("readings.manage", "Meter readings", "Enter meter readings",
               "Enter and correct water meter readings."),
    Permission("billing.view", "Billing", "View billing runs and invoices",
               "Open billing runs and invoices and download invoice PDFs."),
    Permission("billing.manage", "Billing", "Run billing",
               "Generate, refresh and issue billing runs."),
    Permission("invoices.edit", "Billing", "Edit invoice lines",
               "Add, change and remove lines on an invoice."),
    Permission("invoices.void", "Billing", "Void invoices", "Void an issued invoice."),
    Permission("penalties.waive", "Billing", "Waive late penalties",
               "Waive a late rent penalty."),
    Permission("payments.view", "Payments", "View payments",
               "See recorded payments and the suspense list."),
    Permission("payments.record", "Payments", "Record payments",
               "Record payments, upload M-Pesa statements and assign suspense payments."),
    Permission("payments.reverse", "Payments", "Reverse payments",
               "Reverse a recorded payment."),
    Permission("maintenance.view", "Maintenance", "View maintenance requests",
               "See maintenance requests."),
    Permission("maintenance.manage", "Maintenance", "Manage maintenance requests",
               "Log maintenance requests and update their status."),
    Permission("expenses.view", "Maintenance", "View expenses",
               "See recorded expenses and their receipts."),
    Permission("expenses.manage", "Maintenance", "Record expenses",
               "Record, edit, pay and void expenses and attach receipts."),
    Permission("reports.view", "Reports", "View reports",
               "Open and download all reports."),
    Permission("settings.company", "Settings", "Company settings",
               "Change the company profile, billing settings and logo."),
    Permission("settings.staff", "Settings", "Manage staff",
               "Invite and deactivate staff and change their role."),
    Permission("settings.roles", "Settings", "Manage roles and permissions",
               "Create roles and change what each role can do."),
    Permission("settings.mpesa", "Settings", "M-Pesa integration",
               "Change the M-Pesa settings and see callbacks."),
    Permission("settings.import", "Settings", "Import data",
               "Import tenants and opening balances from a spreadsheet."),
    Permission("hr.view", "HR & Payroll", "View employees",
               "See employees, their employment details and documents."),
    Permission("hr.manage", "HR & Payroll", "Manage employees",
               "Add and edit employees, record leave and change employment details."),
    Permission("payroll.view", "HR & Payroll", "View payroll",
               "See salaries, payroll runs, payslips and payment lists."),
    Permission("payroll.run", "HR & Payroll", "Run payroll",
               "Create and recalculate payroll runs and send payslips."),
    Permission("payroll.approve", "HR & Payroll", "Approve payroll",
               "Approve and finalise a payroll run so it can be paid."),
)

ALL_PERMISSIONS: frozenset[str] = frozenset(p.key for p in PERMISSIONS)

# What company staff could do before roles existed: everything except waiving penalties, the
# settings pages, HR & Payroll (salaries are opt-in per role) and expenses.
DEFAULT_STAFF_PERMISSIONS: frozenset[str] = frozenset(
    k for k in ALL_PERMISSIONS
    if not k.startswith(("settings.", "hr.", "payroll.", "expenses."))
    and k != "penalties.waive")

DEFAULT_ROLE_NAME = "Staff"

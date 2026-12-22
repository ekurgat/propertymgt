from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.properties.schemas import Name, OptText
from app.tenants.schemas import MoneyOut, OptEmail

Amount = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
PayMethod = Literal["mpesa", "bank", "cash"]
EmploymentType = Literal["permanent", "contract", "casual"]  # = the employees CHECK (0027)
PayBasis = Literal["gross", "net"]
ItemKind = Literal["earning", "deduction", "relief"]


class GradeIn(BaseModel):
    name: Name
    code: Name
    min_basic: Amount = Decimal(0)
    max_basic: Amount = Decimal(0)
    steps: list[Amount] | None = None
    sort_order: int = 0

    @model_validator(mode="after")
    def _bounds(self):
        if self.min_basic > self.max_basic:
            raise ValueError("min_basic must not exceed max_basic")
        return self


class GradePatch(BaseModel):
    name: Name | None = None
    code: Name | None = None
    min_basic: Amount | None = None
    max_basic: Amount | None = None
    steps: list[Amount] | None = None
    sort_order: int | None = None


class GradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    code: str
    min_basic: MoneyOut | None  # null unless the caller holds payroll.view
    max_basic: MoneyOut | None
    steps: list[str] | None
    sort_order: int


class StartingPay(BaseModel):
    """First pay, saved with a new employee and effective from the first of the start month."""
    pay_basis: PayBasis = "gross"
    amount: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class EmployeeIn(BaseModel):
    full_name: Name
    id_number: OptText = None
    kra_pin: OptText = None
    nssf_number: OptText = None
    sha_number: OptText = None
    phone: OptText = None
    email: OptEmail = None
    date_of_birth: date | None = None
    gender: OptText = None
    job_title: OptText = None
    department: OptText = None
    property_id: int | None = None
    employment_type: EmploymentType = "permanent"
    start_date: date
    disability_exempt: bool = False
    disability_cert_number: OptText = None
    disability_cert_expiry: date | None = None
    secondary_employment: bool = False
    pay_method: PayMethod = "mpesa"
    mpesa_number: OptText = None
    bank_name: OptText = None
    bank_branch: OptText = None
    bank_account_number: OptText = None
    bank_account_name: OptText = None
    starting_pay: StartingPay | None = None


class EmployeePatch(BaseModel):
    full_name: Name | None = None
    id_number: OptText = None
    kra_pin: OptText = None
    nssf_number: OptText = None
    sha_number: OptText = None
    phone: OptText = None
    email: OptEmail = None
    date_of_birth: date | None = None
    gender: OptText = None
    job_title: OptText = None
    department: OptText = None
    property_id: int | None = None
    employment_type: EmploymentType | None = None
    start_date: date | None = None
    disability_exempt: bool | None = None
    disability_cert_number: OptText = None
    disability_cert_expiry: date | None = None
    secondary_employment: bool | None = None
    pay_method: PayMethod | None = None
    mpesa_number: OptText = None
    bank_name: OptText = None
    bank_branch: OptText = None
    bank_account_number: OptText = None
    bank_account_name: OptText = None


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    full_name: str
    id_number: str | None
    kra_pin: str | None
    nssf_number: str | None
    sha_number: str | None
    phone: str | None
    email: str | None
    date_of_birth: date | None
    gender: str | None
    job_title: str | None
    department: str | None
    property_id: int | None
    employment_type: str
    start_date: date
    end_date: date | None
    exit_reason: str | None
    status: str
    disability_exempt: bool
    disability_cert_number: str | None
    disability_cert_expiry: date | None
    secondary_employment: bool
    pay_method: str
    mpesa_number: str | None
    bank_name: str | None
    bank_branch: str | None
    bank_account_number: str | None
    bank_account_name: str | None
    mpesa_destination: str | None = None  # mpesa_number or phone; only when pay_method = mpesa
    user_id: int | None = None  # the login linked to this employee (stage 4)
    basic: str | None = None  # only with payroll.view
    pay_basis: str | None = None  # only with payroll.view


class ExitIn(BaseModel):
    end_date: date
    reason: OptText = None


class PayIn(BaseModel):
    effective_from: date
    pay_basis: PayBasis = "gross"
    amount: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
    grade_id: int | None = None
    step: int | None = Field(default=None, ge=1)
    reason: OptText = None


class PayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    employee_id: int
    effective_from: date
    pay_basis: str
    amount: MoneyOut
    grade_id: int | None
    step: int | None
    reason: str | None


class ItemIn(BaseModel):
    kind: ItemKind
    name: Name
    amount: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
    taxable: bool = True
    reduces_taxable: bool = False
    relief_type: Literal["insurance"] | None = None
    from_month: date
    to_month: date | None = None


class ItemPatch(BaseModel):
    name: Name | None = None
    amount: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)] | None = None
    taxable: bool | None = None
    reduces_taxable: bool | None = None
    relief_type: Literal["insurance"] | None = None
    from_month: date | None = None
    to_month: date | None = None


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    employee_id: int
    kind: str
    name: str
    amount: MoneyOut
    taxable: bool
    reduces_taxable: bool
    relief_type: str | None
    from_month: date
    to_month: date | None

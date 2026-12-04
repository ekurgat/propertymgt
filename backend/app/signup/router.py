from fastapi import APIRouter, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, text

from app.audit import write_audit
from app.auth.deps import DbDep
from app.auth.passwords import hash_password
from app.auth.router import MeOut, start_session
from app.db import set_context
from app.errors import DomainError
from app.models import Company, Membership, User

router = APIRouter(prefix="/api", tags=["signup"])


class SignupIn(BaseModel):
    company_name: str = Field(min_length=1)
    full_name: str = Field(min_length=1)
    email: str = Field(min_length=3)
    phone: str = ""
    password: str = Field(min_length=8)

    @field_validator("email")
    @classmethod
    def _norm_email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v:
            raise ValueError("invalid email")
        return v


@router.post("/signup", response_model=MeOut, status_code=201)
def signup(body: SignupIn, response: Response, db: DbDep) -> MeOut:
    set_context(db, company_id=None, user_id=None)
    if db.scalars(select(User.id).where(User.email == body.email)).first() is not None:
        raise DomainError(409, "email_taken")

    # Reserve the id first: the companies INSERT policy requires id = app_company_id().
    company_id = db.execute(
        text("select nextval(pg_get_serial_sequence('companies', 'id'))")
    ).scalar_one()
    set_context(db, company_id=company_id, user_id=None)
    db.add(Company(id=company_id, name=body.company_name.strip(), status="pending",
                   email=body.email, phone=body.phone.strip() or None))
    user = User(email=body.email, full_name=body.full_name.strip(),
                phone=body.phone.strip() or None, password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    db.add(Membership(company_id=company_id, user_id=user.id, role="company_admin"))
    write_audit(db, company_id=company_id, actor_user_id=user.id, action="company.signup",
                entity_type="company", entity_id=company_id)
    db.flush()
    return start_session(db, response, user)

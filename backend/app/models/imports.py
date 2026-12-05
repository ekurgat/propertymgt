from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedMixin, IdMixin


class PortfolioImport(IdMixin, CreatedMixin, Base):
    """A spreadsheet of an existing portfolio (spec §8.6): preview → committed → rolled_back.

    `rows`: the file's rows (raw cell text per template column) as of the upload.
    `created_ids`: per table, the ids the commit created (what rollback deletes).
    """

    __tablename__ = "imports"

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    filename: Mapped[str] = mapped_column(Text)
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(Text, server_default="preview")
    rows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    created_ids: Mapped[dict[str, list[int]] | None] = mapped_column(JSONB)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

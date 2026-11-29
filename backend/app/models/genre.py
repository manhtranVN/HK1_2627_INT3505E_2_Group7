"""Genre ORM model matching PostgreSQL table `genres`."""

from __future__ import annotations

import uuid

from sqlalchemy import CheckConstraint, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class Genre(db.Model):
    """Movie genre entity."""

    __tablename__ = "genres"
    __table_args__ = (CheckConstraint("length(trim(name)) > 0", name="ck_genres_name_nonempty"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    slug: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)

"""Group orders and the operator's off switches."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt


class Group(Base):
    """People ordering together into the host's cart. A host has at most one group."""

    __tablename__ = "groups"

    code: Mapped[str] = mapped_column(String(12), primary_key=True)
    host_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    created_at: Mapped[CreatedAt]


class GroupMember(Base):
    """Someone other than the host. Their diet and allergies also apply to the host's cart."""

    __tablename__ = "group_members"

    code: Mapped[str] = mapped_column(
        ForeignKey("groups.code", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[CreatedAt]


class Switch(Base):
    """A part of the system an operator turned on or off. No row means on."""

    __tablename__ = "switches"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    enabled: Mapped[bool]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

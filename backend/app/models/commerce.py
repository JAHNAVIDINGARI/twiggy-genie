"""Users, carts, confirmations, orders, background events and conversations."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt, TimestampMixin, UuidPrimaryKey
from app.models.catalogue import COORDINATE

ORDER_STATUSES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED")
STATUS_LIST = ", ".join(f"'{status}'" for status in ORDER_STATUSES)


def text_array() -> Any:
    return mapped_column(ARRAY(String(100)), server_default=text("'{}'"), default=list)


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[UuidPrimaryKey]
    email: Mapped[str] = mapped_column(String(254), unique=True)
    # Empty for evaluation users, who can only use their token.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_evaluation: Mapped[bool] = mapped_column(server_default=text("false"), default=False)
    # Increased at logout, which makes every earlier token invalid.
    token_version: Mapped[int] = mapped_column(Integer, server_default=text("1"), default=1)

    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)


class Profile(TimestampMixin, Base):
    __tablename__ = "profiles"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(100), server_default="", default="")
    # Safety critical. Changed only by the user through the profile API.
    diet: Mapped[str] = mapped_column(String(10), server_default="nonveg", default="nonveg")
    allergens: Mapped[list[str]] = text_array()
    city_id: Mapped[UUID | None] = mapped_column(ForeignKey("cities.id", ondelete="RESTRICT"))
    address: Mapped[str | None] = mapped_column(String(500))
    latitude: Mapped[Decimal | None] = mapped_column(COORDINATE)
    longitude: Mapped[Decimal | None] = mapped_column(COORDINATE)
    budget_minor: Mapped[int | None] = mapped_column(Integer)
    # Soft preferences: they affect ranking only.
    preferred_cuisines: Mapped[list[str]] = text_array()
    preferred_spice: Mapped[int | None] = mapped_column(SmallInteger)
    liked_dishes: Mapped[list[str]] = text_array()
    disliked_dishes: Mapped[list[str]] = text_array()
    # Increased when a change could make an existing order preview unsafe.
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"), default=1)

    __table_args__ = (
        CheckConstraint("diet IN ('veg', 'jain', 'eggetarian', 'nonveg')", name="diet_valid"),
        CheckConstraint("budget_minor > 0", name="budget_positive"),
        CheckConstraint("preferred_spice BETWEEN 1 AND 5", name="spice_range"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
    )


class Cart(TimestampMixin, Base):
    """One cart per user, holding dishes from one restaurant."""

    __tablename__ = "carts"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    restaurant_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("restaurants.id", ondelete="RESTRICT")
    )
    # Allergens mentioned while ordering. They add to the profile, never replace it.
    extra_allergens: Mapped[list[str]] = text_array()
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"), default=1)


class CartItem(Base):
    __tablename__ = "cart_items"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("carts.user_id", ondelete="CASCADE"), primary_key=True
    )
    dish_id: Mapped[UUID] = mapped_column(
        ForeignKey("dishes.id", ondelete="RESTRICT"), primary_key=True
    )
    quantity: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[CreatedAt]

    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 50", name="quantity_range"),)


class Confirmation(Base):
    """Permission to place one exact order. Only a hash of the secret ID is stored."""

    __tablename__ = "confirmations"

    id: Mapped[UuidPrimaryKey]
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Covers items, prices, catalogue versions, profile version and policy version.
    snapshot_hash: Mapped[str] = mapped_column(String(64))
    total_minor: Mapped[int] = mapped_column(Integer)
    # 1 after the preview, 2 after the extra question for high-value orders.
    stage: Mapped[int] = mapped_column(SmallInteger, default=1)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]


class Order(TimestampMixin, Base):
    __tablename__ = "orders"

    id: Mapped[UuidPrimaryKey]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    # Unique: one confirmation can never create two orders.
    confirmation_id: Mapped[UUID] = mapped_column(
        ForeignKey("confirmations.id", ondelete="RESTRICT"), unique=True
    )
    restaurant_id: Mapped[UUID] = mapped_column(ForeignKey("restaurants.id", ondelete="RESTRICT"))
    restaurant_name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20))
    total_minor: Mapped[int] = mapped_column(Integer)
    currency_code: Mapped[str] = mapped_column(String(3))
    eta_minutes: Mapped[int] = mapped_column(Integer)
    delivery_address: Mapped[str] = mapped_column(String(600))
    # The safety checks as they were when the order was placed.
    safety_checks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)

    __table_args__ = (
        CheckConstraint(f"status IN ({STATUS_LIST})", name="status_valid"),
        CheckConstraint("total_minor >= 0", name="total_not_negative"),
        Index("ix_orders_user_created", "user_id", "created_at"),
    )


class OrderItem(Base):
    """A copy of the dish as ordered, unaffected by later catalogue changes."""

    __tablename__ = "order_items"

    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="RESTRICT"), primary_key=True
    )
    dish_id: Mapped[UUID] = mapped_column(
        ForeignKey("dishes.id", ondelete="RESTRICT"), primary_key=True
    )
    dish_ref: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(SmallInteger)
    unit_price_minor: Mapped[int] = mapped_column(Integer)


class OrderEvent(Base):
    """Status history."""

    __tablename__ = "order_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[CreatedAt]


class OutboxEvent(Base):
    """Work saved in the same transaction as the change that caused it."""

    __tablename__ = "outbox_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    event_type: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"), default=0)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set when all attempts are used up. Needs a person to look at it.
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[CreatedAt]

    __table_args__ = (
        Index(
            "ix_outbox_events_pending",
            "run_at",
            postgresql_where=text("processed_at IS NULL AND failed_at IS NULL"),
        ),
    )


class RateLimit(Base):
    """Request counts per time window, shared by all copies of the app."""

    __tablename__ = "rate_limits"

    bucket: Mapped[str] = mapped_column(String(200), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    count: Mapped[int] = mapped_column(Integer)


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"

    id: Mapped[UuidPrimaryKey]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(100), default="")
    # What the agent must remember between messages, such as a pending confirmation.
    state: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}", default=dict)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    # Cards and execution trace shown with the message.
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}", default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )

    __table_args__ = (CheckConstraint("role IN ('user', 'assistant')", name="role_valid"),)

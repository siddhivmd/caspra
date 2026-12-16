# app/arcade/models.py

from datetime import datetime
import enum
from uuid import UUID as PyUUID

from sqlalchemy import (
    VARCHAR,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.core.mixins import TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class GameCategory(enum.StrEnum):
    RACING = "racing"
    SHOOTING = "shooting"
    SPORTS = "sports"
    REDEMPTION = "redemption"
    KIDDIE = "kiddie"
    VR = "vr"
    CLASSIC = "classic"


class PlayStatus(enum.StrEnum):
    STARTED = "started"
    DECLINED = "declined"
    REFUNDED = "refunded"  # started, then credited back at the counter


class DeclineReason(enum.StrEnum):
    INSUFFICIENT_FUNDS = "insufficient_funds"
    CARD_BLOCKED = "card_blocked"
    CARD_UNKNOWN = "card_unknown"
    CARD_UNASSIGNED = "card_unassigned"
    GAME_DISABLED = "game_disabled"
    READER_OFFLINE = "reader_offline"
    DUPLICATE_SCAN = "duplicate_scan"


class PaymentMethod(enum.StrEnum):
    CASH = "cash"
    CARD = "card"
    UPI = "upi"


class RechargeStatus(enum.StrEnum):
    PENDING = "pending"
    PAID = "paid"
    CANCELLED = "cancelled"


def _fk(table: str, owner: str, column: str = "id", ondelete: str = "SET NULL") -> ForeignKey:
    return ForeignKey(f"{table}.{column}", name=f"fk_{owner}_{table}_{column}", ondelete=ondelete)


class ArcadeGame(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """A game machine on the floor, priced per play and linked to a (mock) reader."""

    __tablename__ = "arcade_games"

    name: Mapped[str] = mapped_column(VARCHAR(120), nullable=False)
    category: Mapped[str] = mapped_column(VARCHAR(40), nullable=False)
    price_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(VARCHAR(3), nullable=False)
    device_id: Mapped[PyUUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("devices", "arcade_games"), nullable=True, index=True
    )
    image_url: Mapped[str | None] = mapped_column(VARCHAR(500), nullable=True)
    description: Mapped[str | None] = mapped_column(VARCHAR(300), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ArcadeGamePlay(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """One scan at a game: a started play (with its ledger transaction) or a decline."""

    __tablename__ = "arcade_game_plays"

    game_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True),
        _fk("arcade_games", "arcade_game_plays", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    card_id: Mapped[PyUUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("cards", "arcade_game_plays"), nullable=True, index=True
    )
    card_uid: Mapped[str] = mapped_column(VARCHAR(120), nullable=False)
    customer_id: Mapped[PyUUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("customers", "arcade_game_plays"), nullable=True, index=True
    )
    transaction_id: Mapped[PyUUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("transactions", "arcade_game_plays"), nullable=True
    )
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(VARCHAR(3), nullable=False)
    status: Mapped[str] = mapped_column(VARCHAR(20), nullable=False, index=True)
    decline_reason: Mapped[str | None] = mapped_column(VARCHAR(40), nullable=True)
    balance_after_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class ArcadeRechargePack(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """A counter top-up preset, e.g. pay ₹500 and get ₹75 bonus credit."""

    __tablename__ = "arcade_recharge_packs"

    name: Mapped[str] = mapped_column(VARCHAR(80), nullable=False)
    price_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    bonus_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(VARCHAR(3), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    highlight: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ArcadeRecharge(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """A counter sale that loads credit onto a guest's wallet.

    ``paid_minor`` is real revenue; ``bonus_minor`` is promotional credit booked against
    the ledger's adjustment account, so reports never count bonus as sales.
    """

    __tablename__ = "arcade_recharges"

    receipt_no: Mapped[str] = mapped_column(VARCHAR(40), nullable=False, index=True)
    customer_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True),
        _fk("customers", "arcade_recharges", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    wallet_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True), _fk("wallets", "arcade_recharges", ondelete="CASCADE"), nullable=False
    )
    card_id: Mapped[PyUUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("cards", "arcade_recharges"), nullable=True
    )
    pack_id: Mapped[PyUUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("arcade_recharge_packs", "arcade_recharges"), nullable=True
    )
    paid_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    bonus_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(VARCHAR(3), nullable=False)
    payment_method: Mapped[str] = mapped_column(VARCHAR(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(VARCHAR(20), nullable=False, index=True)
    mock_upi_ref: Mapped[str | None] = mapped_column(VARCHAR(60), nullable=True)
    paid_transaction_id: Mapped[PyUUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("transactions", "arcade_recharges_paid"), nullable=True
    )
    bonus_transaction_id: Mapped[PyUUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("transactions", "arcade_recharges_bonus"), nullable=True
    )
    staff_user_id: Mapped[PyUUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("users", "arcade_recharges"), nullable=True
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ArcadeGuestProfile(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Arcade-specific guest details kept beside Caspra's customer record."""

    __tablename__ = "arcade_guest_profiles"
    __table_args__ = (UniqueConstraint("customer_id", name="uq_arcade_guest_profiles_customer_id"),)

    customer_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True),
        _fk("customers", "arcade_guest_profiles", ondelete="CASCADE"),
        nullable=False,
    )
    child_name: Mapped[str | None] = mapped_column(VARCHAR(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(VARCHAR(500), nullable=True)

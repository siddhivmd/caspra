# app/arcade/schemas.py

from datetime import date, datetime
import re
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.arcade.models import (
    DeclineReason,
    GameCategory,
    PaymentMethod,
    PlayStatus,
    RechargeStatus,
)

# ---------- Games ----------


class GameCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=120)
    category: GameCategory
    price_minor: int = Field(..., gt=0, le=10_000_000)
    image_url: str | None = Field(None, max_length=500)
    description: str | None = Field(None, max_length=300)
    enabled: bool = True
    sort_order: int = Field(0, ge=0, le=10_000)


class GameUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=2, max_length=120)
    category: GameCategory | None = None
    price_minor: int | None = Field(None, gt=0, le=10_000_000)
    image_url: str | None = Field(None, max_length=500)
    description: str | None = Field(None, max_length=300)
    enabled: bool | None = None
    sort_order: int | None = Field(None, ge=0, le=10_000)


class GameOut(BaseModel):
    id: UUID
    name: str
    category: GameCategory
    price_minor: int
    currency: str
    device_id: UUID | None
    reader_name: str | None
    reader_status: str | None
    image_url: str | None
    description: str | None
    enabled: bool
    sort_order: int
    plays_today: int


# ---------- Recharge packs ----------


class PackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=80)
    price_minor: int = Field(..., gt=0, le=10_000_000)
    bonus_minor: int = Field(0, ge=0, le=10_000_000)
    active: bool = True
    highlight: bool = False
    sort_order: int = Field(0, ge=0, le=10_000)


class PackUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=2, max_length=80)
    price_minor: int | None = Field(None, gt=0, le=10_000_000)
    bonus_minor: int | None = Field(None, ge=0, le=10_000_000)
    active: bool | None = None
    highlight: bool | None = None
    sort_order: int | None = Field(None, ge=0, le=10_000)


class PackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    price_minor: int
    bonus_minor: int
    currency: str
    active: bool
    highlight: bool
    sort_order: int


# ---------- Guests and wristbands ----------


class WristbandOut(BaseModel):
    card_id: UUID
    uid: str
    status: str
    issued_at: datetime


DEFAULT_COUNTRY_CODE = "91"  # India: bare 10-digit mobile numbers get +91


def normalize_phone(value: str) -> str:
    """One stored format per number, so duplicates are caught however it was typed.

    "98765 43210", "098765-43210", "919876543210" and "+91 98765 43210" all become
    "+919876543210". Numbers with another country code keep it.
    """
    digits = re.sub(r"\D", "", value)
    if value.strip().startswith("+"):
        normalized = f"+{digits}"
    elif len(digits) == 10:
        normalized = f"+{DEFAULT_COUNTRY_CODE}{digits}"
    elif len(digits) == 11 and digits.startswith("0"):
        normalized = f"+{DEFAULT_COUNTRY_CODE}{digits[1:]}"
    elif len(digits) == 12 and digits.startswith(DEFAULT_COUNTRY_CODE):
        normalized = f"+{digits}"
    else:
        raise ValueError("Enter a 10-digit mobile number, or start with + and the country code")
    if not 8 <= len(digits) <= 15:
        raise ValueError("Enter a valid mobile number")
    return normalized


class GuestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=2, max_length=200)
    phone: str = Field(..., min_length=6, max_length=40)
    email: str | None = Field(None, max_length=320)
    child_name: str | None = Field(None, max_length=120)
    notes: str | None = Field(None, max_length=500)
    issue_wristband: bool = True

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        return normalize_phone(value)


class GuestUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(None, min_length=2, max_length=200)
    phone: str | None = Field(None, min_length=6, max_length=40)
    email: str | None = Field(None, max_length=320)
    child_name: str | None = Field(None, max_length=120)
    notes: str | None = Field(None, max_length=500)

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str | None) -> str | None:
        return normalize_phone(value) if value is not None else None


class WristbandIssueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    block_existing: bool = Field(
        True, description="Mark the guest's current active bands as lost (lost-band swap)."
    )


class GuestSummaryOut(BaseModel):
    customer_id: UUID
    full_name: str | None
    phone: str | None
    email: str | None
    child_name: str | None
    status: str
    wallet_id: UUID | None
    balance_minor: int
    currency: str
    wristband: WristbandOut | None
    low_balance: bool
    created_at: datetime


class GuestListOut(BaseModel):
    items: list[GuestSummaryOut]
    total: int


class GuestDetailOut(GuestSummaryOut):
    notes: str | None
    wristbands: list[WristbandOut]
    total_recharged_minor: int
    total_bonus_minor: int
    total_played_minor: int
    plays_count: int
    last_visit_at: datetime | None


# ---------- Recharges ----------


class RechargeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: UUID
    payment_method: PaymentMethod
    pack_id: UUID | None = None
    amount_minor: int | None = Field(None, gt=0, le=10_000_000, description="Custom amount")

    @model_validator(mode="after")
    def _one_amount_source(self) -> Self:
        if (self.pack_id is None) == (self.amount_minor is None):
            raise ValueError("Provide exactly one of pack_id or amount_minor")
        return self


class ReaderTopupRequest(BaseModel):
    """MOCK pay-at-the-game top-up: the reader shows a UPI QR for the scanned band."""

    model_config = ConfigDict(extra="forbid")

    card_uid: str = Field(..., min_length=1, max_length=120)
    pack_id: UUID


class RechargeOut(BaseModel):
    id: UUID
    receipt_no: str
    customer_id: UUID
    customer_name: str | None
    child_name: str | None
    phone: str | None
    card_uid: str | None
    pack_name: str | None
    paid_minor: int
    bonus_minor: int
    total_credit_minor: int
    currency: str
    payment_method: PaymentMethod
    status: RechargeStatus
    mock_upi_ref: str | None
    mock_upi_payload: str | None = Field(
        None, description="MOCK UPI intent string to render as a QR. Not a real payee."
    )
    balance_after_minor: int | None
    staff_name: str | None
    created_at: datetime
    paid_at: datetime | None


class RechargeListOut(BaseModel):
    items: list[RechargeOut]


# ---------- Plays ----------


class PlayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    game_id: UUID
    card_uid: str = Field(..., min_length=1, max_length=120)


class PlayRefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=3, max_length=200)


class PlayOut(BaseModel):
    id: UUID
    game_id: UUID
    game_name: str
    game_category: str
    card_uid: str
    customer_id: UUID | None
    customer_name: str | None
    child_name: str | None
    amount_minor: int
    currency: str
    status: PlayStatus
    decline_reason: DeclineReason | None
    balance_after_minor: int | None
    transaction_id: UUID | None
    created_at: datetime


class PlayResultOut(PlayOut):
    message: str


class PlayListOut(BaseModel):
    items: list[PlayOut]


# ---------- Reports ----------


class DayTotals(BaseModel):
    recharge_revenue_minor: int
    recharge_count: int
    bonus_issued_minor: int
    plays_count: int
    play_value_minor: int
    declined_plays: int
    active_wristbands: int
    new_guests: int


class DailyPoint(BaseModel):
    day: date
    recharge_minor: int
    play_minor: int
    plays: int


class GameStat(BaseModel):
    game_id: UUID
    name: str
    category: str
    plays: int
    value_minor: int


class HourStat(BaseModel):
    hour: int
    plays: int


class MethodStat(BaseModel):
    method: PaymentMethod
    amount_minor: int
    count: int


class DashboardOut(BaseModel):
    currency: str
    timezone: str
    days: int
    today: DayTotals
    yesterday: DayTotals
    daily: list[DailyPoint]
    top_games: list[GameStat]
    busiest_hours: list[HourStat]
    payment_methods: list[MethodStat]
    low_balance_wristbands: int
    blocked_wristbands: int
    outstanding_balance_minor: int


class SalesDayRow(BaseModel):
    day: date
    cash_minor: int
    card_minor: int
    upi_minor: int
    total_paid_minor: int
    bonus_minor: int
    recharges: int
    plays: int
    play_value_minor: int


class ArcadeSalesReportOut(BaseModel):
    currency: str
    date_from: date
    date_to: date
    days: list[SalesDayRow]
    games: list[GameStat]
    payment_methods: list[MethodStat]
    total_paid_minor: int
    total_bonus_minor: int
    total_play_value_minor: int
    total_plays: int

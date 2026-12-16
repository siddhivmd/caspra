# app/arcade/service.py

from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
import secrets
from typing import Literal
from urllib.parse import quote
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.arcade.models import (
    ArcadeGame,
    ArcadeGamePlay,
    ArcadeGuestProfile,
    ArcadeRecharge,
    ArcadeRechargePack,
    DeclineReason,
    PaymentMethod,
    PlayStatus,
    RechargeStatus,
)
from app.arcade.schemas import (
    GameCreate,
    GameOut,
    GameUpdate,
    GuestCreate,
    GuestDetailOut,
    GuestListOut,
    GuestSummaryOut,
    GuestUpdate,
    PackCreate,
    PackOut,
    PackUpdate,
    PlayOut,
    PlayRefundRequest,
    PlayRequest,
    PlayResultOut,
    ReaderTopupRequest,
    RechargeCreate,
    RechargeOut,
    WristbandIssueRequest,
    WristbandOut,
)
from app.arcade.simulator_mock import mock_reader_charge
from app.core.config import settings
from app.core.domain_errors import ConflictError, NotFoundError, ServiceUnavailableError
from app.core.security import encrypt_device_secret, generate_device_secret
from app.models.device.device import Card, CardStatus, Device, DeviceStatus
from app.models.identity.user import User
from app.models.ledger.wallet import (
    Customer,
    CustomerStatus,
    LedgerAccountType,
    LedgerDirection,
    LedgerEntry,
    Transaction,
    TransactionStatus,
    TransactionType,
    Wallet,
    WalletStatus,
)
from app.models.tenant.organization import Organization
from app.schemas.wallet import WalletTopupRequest
from app.services.ledger import LedgerService
from app.utils.idempotency import canonical_request_hash

WALLET_TYPE = "credit"
LOW_BALANCE_MINOR = 6_000  # below the price of most games
GuestFilter = Literal["all", "low_balance", "blocked"]

DECLINE_MESSAGES: dict[DeclineReason, str] = {
    DeclineReason.INSUFFICIENT_FUNDS: "Low balance, please recharge",
    DeclineReason.CARD_BLOCKED: "Wristband is blocked, please visit the counter",
    DeclineReason.CARD_UNKNOWN: "Wristband not recognised",
    DeclineReason.CARD_UNASSIGNED: "Wristband is not linked to a guest",
    DeclineReason.GAME_DISABLED: "This game is switched off",
    DeclineReason.READER_OFFLINE: "Game reader is offline",
    DeclineReason.DUPLICATE_SCAN: "Already started, wait a few seconds before tapping again",
}


# ---------- time helpers (reports and "today" use the venue's timezone) ----------


def venue_tz() -> ZoneInfo:
    return ZoneInfo(settings.arcade_timezone)


def venue_today() -> date:
    return datetime.now(venue_tz()).date()


def day_start_utc(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=venue_tz()).astimezone(UTC)


def as_aware(value: datetime) -> datetime:
    """SQLite returns naive datetimes; everything is stored in UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def new_wristband_uid() -> str:
    return f"AOS-{secrets.token_hex(4).upper()}"


def _receipt_no() -> str:
    # 8 hex characters: about 4 billion per day, and create_recharge still checks for a clash.
    return f"R{venue_today():%y%m%d}-{secrets.token_hex(4).upper()}"


def _wristband_out(card: Card) -> WristbandOut:
    return WristbandOut(
        card_id=card.id, uid=card.uid, status=card.status, issued_at=card.created_at
    )


def _current_band(cards: Sequence[Card]) -> Card | None:
    """The guest's active band, else the most recent one (cards sorted newest first)."""
    for card in cards:
        if card.status == CardStatus.ACTIVE.value:
            return card
    return cards[0] if cards else None


class ArcadeService:
    def __init__(self) -> None:
        self._ledger = LedgerService()

    async def tenant_currency(self, db: AsyncSession, tenant_id: UUID) -> str:
        org = await db.get(Organization, tenant_id)
        return org.default_currency if org is not None else "INR"

    # ================================ Games ================================

    async def list_games(self, db: AsyncSession, tenant_id: UUID) -> list[GameOut]:
        games = (
            (
                await db.execute(
                    select(ArcadeGame)
                    .where(ArcadeGame.tenant_id == tenant_id)
                    .order_by(ArcadeGame.sort_order, ArcadeGame.name)
                )
            )
            .scalars()
            .all()
        )
        device_ids = [game.device_id for game in games if game.device_id is not None]
        devices: dict[UUID, Device] = {}
        if device_ids:
            rows = await db.execute(select(Device).where(Device.id.in_(device_ids)))
            devices = {device.id: device for device in rows.scalars()}
        counts_stmt = (
            select(ArcadeGamePlay.game_id, func.count())
            .where(
                ArcadeGamePlay.tenant_id == tenant_id,
                ArcadeGamePlay.status == PlayStatus.STARTED.value,
                ArcadeGamePlay.created_at >= day_start_utc(venue_today()),
            )
            .group_by(ArcadeGamePlay.game_id)
        )
        counts = dict((await db.execute(counts_stmt)).tuples().all())
        return [
            self._game_out(game, devices.get(game.device_id), counts.get(game.id, 0))
            for game in games
        ]

    async def get_game(self, db: AsyncSession, tenant_id: UUID, game_id: UUID) -> ArcadeGame:
        game = await db.get(ArcadeGame, game_id)
        if game is None or game.tenant_id != tenant_id:
            raise NotFoundError("Game", str(game_id))
        return game

    async def create_game(self, db: AsyncSession, tenant_id: UUID, payload: GameCreate) -> GameOut:
        currency = await self.tenant_currency(db, tenant_id)
        device = Device(
            tenant_id=tenant_id,
            name=f"{payload.name} reader (mock)",
            serial=f"MOCK-RDR-{secrets.token_hex(3).upper()}",
            type="reader",
            status=DeviceStatus.ACTIVE.value,
            hmac_secret_encrypted=encrypt_device_secret(generate_device_secret()),
            hmac_secret_version=1,
        )
        db.add(device)
        await db.flush()
        game = ArcadeGame(
            tenant_id=tenant_id,
            name=payload.name,
            category=payload.category.value,
            price_minor=payload.price_minor,
            currency=currency,
            device_id=device.id,
            image_url=payload.image_url,
            description=payload.description,
            enabled=payload.enabled,
            sort_order=payload.sort_order,
        )
        db.add(game)
        await db.commit()
        return self._game_out(game, device, 0)

    async def update_game(
        self, db: AsyncSession, tenant_id: UUID, game_id: UUID, payload: GameUpdate
    ) -> GameOut:
        game = await self.get_game(db, tenant_id, game_id)
        changes = payload.model_dump(exclude_unset=True)
        if "category" in changes and changes["category"] is not None:
            changes["category"] = str(changes["category"])
        for field, value in changes.items():
            if value is None and field in {"name", "category", "price_minor", "enabled"}:
                continue
            setattr(game, field, value)
        device = await db.get(Device, game.device_id) if game.device_id else None
        if device is not None and "name" in changes and changes["name"]:
            device.name = f"{changes['name']} reader (mock)"
        await db.commit()
        games = {g.id: g for g in await self.list_games(db, tenant_id)}
        return games[game.id]

    @staticmethod
    def _game_out(game: ArcadeGame, device: Device | None, plays_today: int) -> GameOut:
        return GameOut(
            id=game.id,
            name=game.name,
            category=game.category,
            price_minor=game.price_minor,
            currency=game.currency,
            device_id=game.device_id,
            reader_name=device.name if device else None,
            reader_status=device.status if device else None,
            image_url=game.image_url,
            description=game.description,
            enabled=game.enabled,
            sort_order=game.sort_order,
            plays_today=plays_today,
        )

    # ================================ Packs ================================

    async def list_packs(
        self, db: AsyncSession, tenant_id: UUID, *, active_only: bool = False
    ) -> list[PackOut]:
        stmt = select(ArcadeRechargePack).where(ArcadeRechargePack.tenant_id == tenant_id)
        if active_only:
            stmt = stmt.where(ArcadeRechargePack.active.is_(True))
        stmt = stmt.order_by(ArcadeRechargePack.sort_order, ArcadeRechargePack.price_minor)
        return [PackOut.model_validate(p) for p in (await db.execute(stmt)).scalars()]

    async def create_pack(self, db: AsyncSession, tenant_id: UUID, payload: PackCreate) -> PackOut:
        pack = ArcadeRechargePack(
            tenant_id=tenant_id,
            currency=await self.tenant_currency(db, tenant_id),
            **payload.model_dump(),
        )
        db.add(pack)
        await db.commit()
        return PackOut.model_validate(pack)

    async def update_pack(
        self, db: AsyncSession, tenant_id: UUID, pack_id: UUID, payload: PackUpdate
    ) -> PackOut:
        pack = await self._get_pack(db, tenant_id, pack_id)
        for field, value in payload.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(pack, field, value)
        await db.commit()
        return PackOut.model_validate(pack)

    async def _get_pack(
        self, db: AsyncSession, tenant_id: UUID, pack_id: UUID
    ) -> ArcadeRechargePack:
        pack = await db.get(ArcadeRechargePack, pack_id)
        if pack is None or pack.tenant_id != tenant_id:
            raise NotFoundError("Recharge pack", str(pack_id))
        return pack

    # ================================ Guests ================================

    def _guest_base(self, tenant_id: UUID, currency: str) -> Select:
        return (
            select(Customer, ArcadeGuestProfile, Wallet)
            .outerjoin(ArcadeGuestProfile, ArcadeGuestProfile.customer_id == Customer.id)
            .outerjoin(
                Wallet,
                (Wallet.customer_id == Customer.id)
                & (Wallet.type == WALLET_TYPE)
                & (Wallet.currency == currency),
            )
            .where(Customer.tenant_id == tenant_id)
        )

    async def search_guests(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        q: str | None,
        guest_filter: GuestFilter,
        limit: int,
        offset: int,
    ) -> GuestListOut:
        currency = await self.tenant_currency(db, tenant_id)
        stmt = self._guest_base(tenant_id, currency)
        if q and q.strip():
            pattern = f"%{q.strip().lower()}%"
            band_match = select(Card.customer_id).where(
                Card.tenant_id == tenant_id, func.lower(Card.uid).like(pattern)
            )
            stmt = stmt.where(
                or_(
                    func.lower(Customer.full_name).like(pattern),
                    func.lower(Customer.phone).like(pattern),
                    func.lower(ArcadeGuestProfile.child_name).like(pattern),
                    Customer.id.in_(band_match),
                )
            )
        if guest_filter == "low_balance":
            active_band = select(Card.customer_id).where(
                Card.tenant_id == tenant_id, Card.status == CardStatus.ACTIVE.value
            )
            stmt = stmt.where(
                Wallet.balance_minor < LOW_BALANCE_MINOR, Customer.id.in_(active_band)
            )
        elif guest_filter == "blocked":
            blocked_band = select(Card.customer_id).where(
                Card.tenant_id == tenant_id,
                Card.status.in_([CardStatus.BLOCKED.value, CardStatus.LOST.value]),
            )
            stmt = stmt.where(Customer.id.in_(blocked_band))

        total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await db.execute(
                stmt.order_by(Customer.created_at.desc(), Customer.id).limit(limit).offset(offset)
            )
        ).all()
        cards = await self._cards_by_customer(db, tenant_id, [row[0].id for row in rows])
        items = [
            self._guest_summary(customer, profile, wallet, cards.get(customer.id, []), currency)
            for customer, profile, wallet in rows
        ]
        return GuestListOut(items=items, total=total)

    async def _cards_by_customer(
        self, db: AsyncSession, tenant_id: UUID, customer_ids: list[UUID]
    ) -> dict[UUID, list[Card]]:
        if not customer_ids:
            return {}
        stmt = (
            select(Card)
            .where(Card.tenant_id == tenant_id, Card.customer_id.in_(customer_ids))
            .order_by(Card.created_at.desc())
        )
        grouped: dict[UUID, list[Card]] = {}
        for card in (await db.execute(stmt)).scalars():
            if card.customer_id is not None:
                grouped.setdefault(card.customer_id, []).append(card)
        return grouped

    @staticmethod
    def _guest_summary(
        customer: Customer,
        profile: ArcadeGuestProfile | None,
        wallet: Wallet | None,
        cards: Sequence[Card],
        currency: str,
    ) -> GuestSummaryOut:
        band = _current_band(cards)
        balance = wallet.balance_minor if wallet is not None else 0
        return GuestSummaryOut(
            customer_id=customer.id,
            full_name=customer.full_name,
            phone=customer.phone,
            email=customer.email,
            child_name=profile.child_name if profile else None,
            status=customer.status,
            wallet_id=wallet.id if wallet else None,
            balance_minor=balance,
            currency=currency,
            wristband=_wristband_out(band) if band else None,
            low_balance=balance < LOW_BALANCE_MINOR,
            created_at=customer.created_at,
        )

    async def _ensure_phone_free(
        self, db: AsyncSession, tenant_id: UUID, phone: str, *, exclude: UUID | None = None
    ) -> None:
        """Refuse a phone number another active guest already uses (stored normalized)."""
        stmt = select(Customer.id).where(
            Customer.tenant_id == tenant_id,
            Customer.phone == phone,
            Customer.status == CustomerStatus.ACTIVE.value,
        )
        if exclude is not None:
            stmt = stmt.where(Customer.id != exclude)
        if (await db.execute(stmt.limit(1))).first() is not None:
            raise ConflictError(
                "A guest with this phone number already exists", code="duplicate_phone"
            )

    async def create_guest(
        self, db: AsyncSession, tenant_id: UUID, payload: GuestCreate
    ) -> GuestDetailOut:
        await self._ensure_phone_free(db, tenant_id, payload.phone)
        currency = await self.tenant_currency(db, tenant_id)
        customer = Customer(
            tenant_id=tenant_id,
            full_name=payload.full_name,
            phone=payload.phone,
            email=payload.email,
            status=CustomerStatus.ACTIVE.value,
        )
        db.add(customer)
        await db.flush()
        db.add(
            ArcadeGuestProfile(
                tenant_id=tenant_id,
                customer_id=customer.id,
                child_name=payload.child_name,
                notes=payload.notes,
            )
        )
        db.add(
            Wallet(
                tenant_id=tenant_id,
                customer_id=customer.id,
                balance_minor=0,
                currency=currency,
                type=WALLET_TYPE,
                status=WalletStatus.ACTIVE.value,
            )
        )
        if payload.issue_wristband:
            db.add(await self._new_card(db, tenant_id, customer.id))
        await db.commit()
        return await self.get_guest(db, tenant_id, customer.id)

    async def _new_card(self, db: AsyncSession, tenant_id: UUID, customer_id: UUID) -> Card:
        for _ in range(5):
            uid = new_wristband_uid()
            clash = await db.execute(
                select(Card.id).where(Card.tenant_id == tenant_id, Card.uid == uid)
            )
            if clash.first() is None:
                return Card(
                    tenant_id=tenant_id,
                    uid=uid,
                    type="wristband",
                    status=CardStatus.ACTIVE.value,
                    customer_id=customer_id,
                )
        raise ConflictError("Could not allocate a unique wristband id; try again")

    async def _get_customer(self, db: AsyncSession, tenant_id: UUID, customer_id: UUID) -> Customer:
        customer = await db.get(Customer, customer_id)
        if customer is None or customer.tenant_id != tenant_id:
            raise NotFoundError("Guest", str(customer_id))
        return customer

    async def _ensure_wallet(
        self, db: AsyncSession, tenant_id: UUID, customer_id: UUID, currency: str
    ) -> Wallet:
        wallet = (
            (
                await db.execute(
                    select(Wallet).where(
                        Wallet.tenant_id == tenant_id,
                        Wallet.customer_id == customer_id,
                        Wallet.type == WALLET_TYPE,
                        Wallet.currency == currency,
                    )
                )
            )
            .scalars()
            .first()
        )
        if wallet is None:
            wallet = Wallet(
                tenant_id=tenant_id,
                customer_id=customer_id,
                balance_minor=0,
                currency=currency,
                type=WALLET_TYPE,
                status=WalletStatus.ACTIVE.value,
            )
            db.add(wallet)
            await db.flush()
        return wallet

    async def get_guest(
        self, db: AsyncSession, tenant_id: UUID, customer_id: UUID
    ) -> GuestDetailOut:
        currency = await self.tenant_currency(db, tenant_id)
        row = (
            await db.execute(
                self._guest_base(tenant_id, currency).where(Customer.id == customer_id)
            )
        ).first()
        if row is None:
            raise NotFoundError("Guest", str(customer_id))
        customer, profile, wallet = row
        cards = (await self._cards_by_customer(db, tenant_id, [customer.id])).get(customer.id, [])
        summary = self._guest_summary(customer, profile, wallet, cards, currency)

        recharged, bonus = (
            await db.execute(
                select(
                    func.coalesce(func.sum(ArcadeRecharge.paid_minor), 0),
                    func.coalesce(func.sum(ArcadeRecharge.bonus_minor), 0),
                ).where(
                    ArcadeRecharge.tenant_id == tenant_id,
                    ArcadeRecharge.customer_id == customer.id,
                    ArcadeRecharge.status == RechargeStatus.PAID.value,
                )
            )
        ).one()
        played, plays_count = (
            await db.execute(
                select(func.coalesce(func.sum(ArcadeGamePlay.amount_minor), 0), func.count()).where(
                    ArcadeGamePlay.tenant_id == tenant_id,
                    ArcadeGamePlay.customer_id == customer.id,
                    ArcadeGamePlay.status == PlayStatus.STARTED.value,
                )
            )
        ).one()
        last_visit = (
            await db.execute(
                select(func.max(ArcadeGamePlay.created_at)).where(
                    ArcadeGamePlay.tenant_id == tenant_id,
                    ArcadeGamePlay.customer_id == customer.id,
                )
            )
        ).scalar_one_or_none()
        return GuestDetailOut(
            **summary.model_dump(),
            notes=profile.notes if profile else None,
            wristbands=[_wristband_out(card) for card in cards],
            total_recharged_minor=int(recharged),
            total_bonus_minor=int(bonus),
            total_played_minor=int(played),
            plays_count=int(plays_count),
            last_visit_at=as_aware(last_visit) if last_visit else None,
        )

    async def update_guest(
        self, db: AsyncSession, tenant_id: UUID, customer_id: UUID, payload: GuestUpdate
    ) -> GuestDetailOut:
        customer = await self._get_customer(db, tenant_id, customer_id)
        changes = payload.model_dump(exclude_unset=True)
        if changes.get("phone"):
            await self._ensure_phone_free(db, tenant_id, changes["phone"], exclude=customer.id)
        for field in ("full_name", "phone", "email"):
            if field in changes:
                setattr(customer, field, changes[field])
        if "child_name" in changes or "notes" in changes:
            profile = (
                (
                    await db.execute(
                        select(ArcadeGuestProfile).where(
                            ArcadeGuestProfile.customer_id == customer.id
                        )
                    )
                )
                .scalars()
                .first()
            )
            if profile is None:
                profile = ArcadeGuestProfile(tenant_id=tenant_id, customer_id=customer.id)
                db.add(profile)
            if "child_name" in changes:
                profile.child_name = changes["child_name"]
            if "notes" in changes:
                profile.notes = changes["notes"]
        await db.commit()
        return await self.get_guest(db, tenant_id, customer_id)

    async def issue_wristband(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        customer_id: UUID,
        payload: WristbandIssueRequest,
    ) -> GuestDetailOut:
        customer = await self._get_customer(db, tenant_id, customer_id)
        if payload.block_existing:
            active = await db.execute(
                select(Card).where(
                    Card.tenant_id == tenant_id,
                    Card.customer_id == customer.id,
                    Card.status == CardStatus.ACTIVE.value,
                )
            )
            for card in active.scalars():
                card.status = CardStatus.LOST.value
        db.add(await self._new_card(db, tenant_id, customer.id))
        await db.commit()
        return await self.get_guest(db, tenant_id, customer.id)

    # ================================ Recharges ================================

    async def create_recharge(
        self, db: AsyncSession, tenant_id: UUID, staff: User, payload: RechargeCreate
    ) -> RechargeOut:
        customer = await self._get_customer(db, tenant_id, payload.customer_id)
        currency = await self.tenant_currency(db, tenant_id)
        wallet = await self._ensure_wallet(db, tenant_id, customer.id, currency)
        if wallet.status != WalletStatus.ACTIVE.value:
            raise ConflictError(f"Guest wallet is {wallet.status}; recharge is not allowed")
        if payload.pack_id is not None:
            pack = await self._get_pack(db, tenant_id, payload.pack_id)
            if not pack.active:
                raise ConflictError("This recharge pack is no longer on sale")
            paid, bonus = pack.price_minor, pack.bonus_minor
        else:
            pack = None
            paid, bonus = payload.amount_minor or 0, 0
        cards = (await self._cards_by_customer(db, tenant_id, [customer.id])).get(customer.id, [])
        band = _current_band(cards)
        is_upi = payload.payment_method == PaymentMethod.UPI
        recharge = ArcadeRecharge(
            tenant_id=tenant_id,
            receipt_no=await self._unique_receipt_no(db, tenant_id),
            customer_id=customer.id,
            wallet_id=wallet.id,
            card_id=band.id if band else None,
            pack_id=pack.id if pack else None,
            paid_minor=paid,
            bonus_minor=bonus,
            currency=currency,
            payment_method=payload.payment_method.value,
            status=RechargeStatus.PENDING.value,
            mock_upi_ref=f"MOCKUPI{secrets.token_hex(5).upper()}" if is_upi else None,
            staff_user_id=staff.id,
        )
        db.add(recharge)
        await db.commit()
        if not is_upi:
            await self._settle(db, recharge)
        return await self.get_recharge(db, tenant_id, recharge.id)

    async def _unique_receipt_no(self, db: AsyncSession, tenant_id: UUID) -> str:
        for _ in range(5):
            receipt_no = _receipt_no()
            clash = await db.execute(
                select(ArcadeRecharge.id).where(
                    ArcadeRecharge.tenant_id == tenant_id,
                    ArcadeRecharge.receipt_no == receipt_no,
                )
            )
            if clash.first() is None:
                return receipt_no
        raise ConflictError("Could not allocate a unique receipt number; try again")

    async def reader_topup_mock(
        self, db: AsyncSession, tenant_id: UUID, staff: User, payload: ReaderTopupRequest
    ) -> RechargeOut:
        """MOCK pay-at-the-game top-up: a pending UPI recharge for the scanned band's guest."""
        card = (
            (
                await db.execute(
                    select(Card).where(
                        Card.tenant_id == tenant_id, Card.uid == payload.card_uid.strip()
                    )
                )
            )
            .scalars()
            .first()
        )
        if card is None or card.customer_id is None:
            raise NotFoundError("Wristband", payload.card_uid)
        if card.status != CardStatus.ACTIVE.value:
            raise ConflictError("This wristband is not active; please visit the counter")
        return await self.create_recharge(
            db,
            tenant_id,
            staff,
            RechargeCreate(
                customer_id=card.customer_id,
                payment_method=PaymentMethod.UPI,
                pack_id=payload.pack_id,
            ),
        )

    async def reader_topup_settle_mock(
        self, db: AsyncSession, tenant_id: UUID, recharge_id: UUID, *, paid: bool
    ) -> RechargeOut:
        """Confirm or cancel a pay-at-the-game top-up. Only UPI recharges qualify."""
        recharge = await self._get_recharge_row(db, tenant_id, recharge_id)
        if recharge.payment_method != PaymentMethod.UPI.value:
            raise ConflictError("Only UPI top-ups can be settled from a game reader")
        if paid:
            return await self.mark_paid_mock(db, tenant_id, recharge_id)
        return await self.cancel_recharge(db, tenant_id, recharge_id)

    async def mark_paid_mock(
        self, db: AsyncSession, tenant_id: UUID, recharge_id: UUID
    ) -> RechargeOut:
        """MOCK payment confirmation: stands in for a UPI gateway callback."""
        recharge = await self._get_recharge_row(db, tenant_id, recharge_id)
        if recharge.status == RechargeStatus.CANCELLED.value:
            raise ConflictError("This recharge was cancelled")
        if recharge.status == RechargeStatus.PENDING.value:
            await self._settle(db, recharge)
        return await self.get_recharge(db, tenant_id, recharge_id)

    async def cancel_recharge(
        self, db: AsyncSession, tenant_id: UUID, recharge_id: UUID
    ) -> RechargeOut:
        recharge = await self._get_recharge_row(db, tenant_id, recharge_id)
        if recharge.status == RechargeStatus.PAID.value:
            raise ConflictError("A paid recharge cannot be cancelled; refund it instead")
        recharge.status = RechargeStatus.CANCELLED.value
        await db.commit()
        return await self.get_recharge(db, tenant_id, recharge_id)

    async def _settle(self, db: AsyncSession, recharge: ArcadeRecharge) -> None:
        """Book the paid amount and any bonus on the ledger, then mark the sale paid.

        Idempotency keys are derived from the recharge id, so retrying a half-settled
        recharge replays the existing ledger transactions instead of double-crediting.
        """
        paid_txn = await self._ledger.topup(
            db,
            recharge.tenant_id,
            recharge.wallet_id,
            WalletTopupRequest(
                amount_minor=recharge.paid_minor,
                currency=recharge.currency,
                idempotency_key=uuid5(NAMESPACE_URL, f"arcade-recharge:{recharge.id}:paid"),
                description=(f"Recharge {recharge.receipt_no} ({recharge.payment_method.upper()})"),
            ),
        )
        bonus_txn = None
        if recharge.bonus_minor > 0:
            bonus_txn = await self._post_bonus(db, recharge)
        recharge.status = RechargeStatus.PAID.value
        recharge.paid_at = datetime.now(UTC)
        recharge.paid_transaction_id = paid_txn.id
        recharge.bonus_transaction_id = bonus_txn.id if bonus_txn else None
        await db.commit()

    async def _post_bonus(self, db: AsyncSession, recharge: ArcadeRecharge) -> Transaction:
        """Credit promotional bonus against the ADJUSTMENT account, not cash clearing.

        Uses LedgerService's posting helpers so the entry pair is balanced, locked and
        idempotent exactly like a normal top-up; only the counterparty account differs.
        """
        ledger = self._ledger
        tenant_id = recharge.tenant_id
        key = uuid5(NAMESPACE_URL, f"arcade-recharge:{recharge.id}:bonus")
        request_hash = canonical_request_hash(
            "arcade.bonus",
            wallet_id=recharge.wallet_id,
            amount_minor=recharge.bonus_minor,
            currency=recharge.currency,
            recharge_id=recharge.id,
        )
        existing = await ledger._replay(db, tenant_id, key, request_hash)
        if existing is not None:
            return existing
        wallet = await ledger._get_wallet_locked(db, tenant_id, recharge.wallet_id)
        txn = Transaction(
            tenant_id=tenant_id,
            idempotency_key=key,
            request_hash=request_hash,
            type=TransactionType.CREDIT.value,
            amount_minor=recharge.bonus_minor,
            currency=wallet.currency,
            status=TransactionStatus.POSTED.value,
            wallet_id=wallet.id,
            customer_id=wallet.customer_id,
            description=f"Bonus credit {recharge.receipt_no}",
        )
        db.add(txn)
        await db.flush()
        wallet_account = await ledger._wallet_account(db, tenant_id, wallet)
        promo_account = await ledger._system_account(
            db, tenant_id, LedgerAccountType.ADJUSTMENT, wallet.currency
        )
        db.add_all(
            [
                LedgerEntry(
                    tenant_id=tenant_id,
                    transaction_id=txn.id,
                    account_id=wallet_account.id,
                    wallet_id=wallet.id,
                    direction=LedgerDirection.CREDIT.value,
                    amount_minor=recharge.bonus_minor,
                    currency=wallet.currency,
                ),
                LedgerEntry(
                    tenant_id=tenant_id,
                    transaction_id=txn.id,
                    account_id=promo_account.id,
                    wallet_id=None,
                    direction=LedgerDirection.DEBIT.value,
                    amount_minor=recharge.bonus_minor,
                    currency=wallet.currency,
                ),
            ]
        )
        wallet.balance_minor += recharge.bonus_minor
        return await ledger._commit_transaction(db, txn, tenant_id, key, request_hash)

    async def _get_recharge_row(
        self, db: AsyncSession, tenant_id: UUID, recharge_id: UUID
    ) -> ArcadeRecharge:
        recharge = await db.get(ArcadeRecharge, recharge_id)
        if recharge is None or recharge.tenant_id != tenant_id:
            raise NotFoundError("Recharge", str(recharge_id))
        return recharge

    async def get_recharge(
        self, db: AsyncSession, tenant_id: UUID, recharge_id: UUID
    ) -> RechargeOut:
        recharge = await self._get_recharge_row(db, tenant_id, recharge_id)
        return (await self._recharge_outs(db, tenant_id, [recharge]))[0]

    async def list_recharges(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        customer_id: UUID | None,
        limit: int,
    ) -> list[RechargeOut]:
        stmt = select(ArcadeRecharge).where(ArcadeRecharge.tenant_id == tenant_id)
        if customer_id is not None:
            stmt = stmt.where(ArcadeRecharge.customer_id == customer_id)
        stmt = stmt.order_by(ArcadeRecharge.created_at.desc()).limit(limit)
        rows = list((await db.execute(stmt)).scalars())
        return await self._recharge_outs(db, tenant_id, rows)

    async def _recharge_outs(
        self, db: AsyncSession, tenant_id: UUID, rows: list[ArcadeRecharge]
    ) -> list[RechargeOut]:
        if not rows:
            return []

        async def _by_id(model, ids: set[UUID | None]) -> dict:
            clean = {i for i in ids if i is not None}
            if not clean:
                return {}
            result = await db.execute(select(model).where(model.id.in_(clean)))
            return {item.id: item for item in result.scalars()}

        customers = await _by_id(Customer, {r.customer_id for r in rows})
        cards = await _by_id(Card, {r.card_id for r in rows})
        packs = await _by_id(ArcadeRechargePack, {r.pack_id for r in rows})
        staff = await _by_id(User, {r.staff_user_id for r in rows})
        wallets = await _by_id(Wallet, {r.wallet_id for r in rows})
        profiles = {
            p.customer_id: p
            for p in (
                await db.execute(
                    select(ArcadeGuestProfile).where(
                        ArcadeGuestProfile.customer_id.in_(list(customers))
                    )
                )
            ).scalars()
        }
        org = await db.get(Organization, tenant_id)
        payee = quote(org.name if org else "Arcade")
        outs: list[RechargeOut] = []
        for r in rows:
            customer = customers.get(r.customer_id)
            profile = profiles.get(r.customer_id)
            card = cards.get(r.card_id)
            pack = packs.get(r.pack_id)
            user = staff.get(r.staff_user_id)
            wallet = wallets.get(r.wallet_id)
            upi_payload = None
            if r.payment_method == PaymentMethod.UPI.value:
                upi_payload = (
                    f"upi://pay?pa=arcade-demo@mockupi&pn={payee}"
                    f"&am={r.paid_minor / 100:.2f}&cu={r.currency}&tr={r.mock_upi_ref}"
                    f"&tn={quote('MOCK payment ' + r.receipt_no)}"
                )
            outs.append(
                RechargeOut(
                    id=r.id,
                    receipt_no=r.receipt_no,
                    customer_id=r.customer_id,
                    customer_name=customer.full_name if customer else None,
                    child_name=profile.child_name if profile else None,
                    phone=customer.phone if customer else None,
                    card_uid=card.uid if card else None,
                    pack_name=pack.name if pack else None,
                    paid_minor=r.paid_minor,
                    bonus_minor=r.bonus_minor,
                    total_credit_minor=r.paid_minor + r.bonus_minor,
                    currency=r.currency,
                    payment_method=r.payment_method,
                    status=r.status,
                    mock_upi_ref=r.mock_upi_ref,
                    mock_upi_payload=upi_payload,
                    balance_after_minor=wallet.balance_minor if wallet else None,
                    staff_name=(user.full_name or user.email) if user else None,
                    created_at=as_aware(r.created_at),
                    paid_at=as_aware(r.paid_at) if r.paid_at else None,
                )
            )
        return outs

    # ================================ Plays ================================

    async def simulate_play(
        self, db: AsyncSession, app: FastAPI, tenant_id: UUID, payload: PlayRequest
    ) -> PlayResultOut:
        """Scan a wristband at a game through its MOCK reader (see simulator_mock)."""
        game = await self.get_game(db, tenant_id, payload.game_id)
        card_uid = payload.card_uid.strip()
        card = (
            (
                await db.execute(
                    select(Card).where(Card.tenant_id == tenant_id, Card.uid == card_uid)
                )
            )
            .scalars()
            .first()
        )
        device = await db.get(Device, game.device_id) if game.device_id else None
        customer_id = card.customer_id if card else None

        reason: DeclineReason | None = None
        txn_id: UUID | None = None
        balance: int | None = None
        if not game.enabled:
            reason = DeclineReason.GAME_DISABLED
        elif card is None:
            reason = DeclineReason.CARD_UNKNOWN
        elif device is None or device.status != DeviceStatus.ACTIVE.value:
            reason = DeclineReason.READER_OFFLINE
        elif await self._played_recently(db, tenant_id, game.id, card_uid):
            reason = DeclineReason.DUPLICATE_SCAN
        else:
            # End the read transaction before re-entering the app for the device call.
            await db.commit()
            response = await mock_reader_charge(
                app,
                device,
                {
                    "card_uid": card_uid,
                    "amount_minor": game.price_minor,
                    "currency": game.currency,
                    "idempotency_key": str(uuid4()),
                    "description": f"Play: {game.name}",
                },
            )
            if response.status_code == 201:
                body = response.json()
                txn_id = UUID(body["transaction_id"])
                balance = body.get("balance_minor")
            elif response.status_code == 402:
                reason = DeclineReason.INSUFFICIENT_FUNDS
            elif response.status_code == 422 and "not assigned" in response.text:
                reason = DeclineReason.CARD_UNASSIGNED
            elif response.status_code in (404, 422):
                reason = DeclineReason.CARD_BLOCKED
            else:
                raise ServiceUnavailableError(
                    f"Mock reader call failed with HTTP {response.status_code}"
                )

        if balance is None and customer_id is not None:
            wallet = (
                (
                    await db.execute(
                        select(Wallet).where(
                            Wallet.tenant_id == tenant_id,
                            Wallet.customer_id == customer_id,
                            Wallet.type == WALLET_TYPE,
                            Wallet.currency == game.currency,
                        )
                    )
                )
                .scalars()
                .first()
            )
            if wallet is not None:
                await db.refresh(wallet)
                balance = wallet.balance_minor

        play = ArcadeGamePlay(
            tenant_id=tenant_id,
            game_id=game.id,
            card_id=card.id if card else None,
            card_uid=card_uid,
            customer_id=customer_id,
            transaction_id=txn_id,
            amount_minor=game.price_minor,
            currency=game.currency,
            status=PlayStatus.STARTED.value if reason is None else PlayStatus.DECLINED.value,
            decline_reason=reason.value if reason else None,
            balance_after_minor=balance,
        )
        db.add(play)
        await db.commit()
        out = (await self._play_outs(db, tenant_id, [play]))[0]
        message = "Game started, enjoy!" if reason is None else DECLINE_MESSAGES[reason]
        return PlayResultOut(**out.model_dump(), message=message)

    async def _played_recently(
        self, db: AsyncSession, tenant_id: UUID, game_id: UUID, card_uid: str
    ) -> bool:
        """True if this band started this game within the double-tap cooldown."""
        cooldown = settings.arcade_play_cooldown_seconds
        if cooldown <= 0:
            return False
        since = datetime.now(UTC) - timedelta(seconds=cooldown)
        recent = await db.scalar(
            select(ArcadeGamePlay.id)
            .where(
                ArcadeGamePlay.tenant_id == tenant_id,
                ArcadeGamePlay.game_id == game_id,
                ArcadeGamePlay.card_uid == card_uid,
                ArcadeGamePlay.status == PlayStatus.STARTED.value,
                ArcadeGamePlay.created_at >= since,
            )
            .limit(1)
        )
        return recent is not None

    async def refund_play(
        self, db: AsyncSession, tenant_id: UUID, play_id: UUID, payload: PlayRefundRequest
    ) -> PlayOut:
        """Credit a started play back to the guest (e.g. the machine did not start).

        Uses the ledger's compensating refund; the play is then reported as refunded,
        so it no longer counts as game revenue.
        """
        play = await db.get(ArcadeGamePlay, play_id)
        if play is None or play.tenant_id != tenant_id:
            raise NotFoundError("Play", str(play_id))
        if play.status != PlayStatus.STARTED.value or play.transaction_id is None:
            raise ConflictError("Only a started play can be refunded")
        await self._ledger.refund(
            db,
            tenant_id,
            play.transaction_id,
            uuid5(NAMESPACE_URL, f"arcade-play-refund:{play.id}"),
            None,
            f"Play refund: {payload.reason}",
        )
        play.status = PlayStatus.REFUNDED.value
        await db.commit()
        return (await self._play_outs(db, tenant_id, [play]))[0]

    async def set_band_blocked(
        self, db: AsyncSession, tenant_id: UUID, customer_id: UUID, *, blocked: bool
    ) -> GuestDetailOut:
        """Block the guest's active band (lost, misuse) or unblock their latest band."""
        await self._get_customer(db, tenant_id, customer_id)
        cards = (await self._cards_by_customer(db, tenant_id, [customer_id])).get(customer_id, [])
        if blocked:
            target = next((c for c in cards if c.status == CardStatus.ACTIVE.value), None)
            if target is None:
                raise ConflictError("This guest has no active wristband to block")
            target.status = CardStatus.BLOCKED.value
        else:
            if any(c.status == CardStatus.ACTIVE.value for c in cards):
                raise ConflictError("This guest already has an active wristband")
            target = next((c for c in cards if c.status == CardStatus.BLOCKED.value), None)
            if target is None:
                raise ConflictError("This guest has no blocked wristband to unblock")
            target.status = CardStatus.ACTIVE.value
        await db.commit()
        return await self.get_guest(db, tenant_id, customer_id)

    async def list_plays(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        limit: int,
        since: datetime | None = None,
        game_id: UUID | None = None,
        customer_id: UUID | None = None,
    ) -> list[PlayOut]:
        stmt = select(ArcadeGamePlay).where(ArcadeGamePlay.tenant_id == tenant_id)
        if since is not None:
            stmt = stmt.where(ArcadeGamePlay.created_at > since)
        if game_id is not None:
            stmt = stmt.where(ArcadeGamePlay.game_id == game_id)
        if customer_id is not None:
            stmt = stmt.where(ArcadeGamePlay.customer_id == customer_id)
        stmt = stmt.order_by(ArcadeGamePlay.created_at.desc()).limit(limit)
        return await self._play_outs(db, tenant_id, list((await db.execute(stmt)).scalars()))

    async def _play_outs(
        self, db: AsyncSession, tenant_id: UUID, plays: list[ArcadeGamePlay]
    ) -> list[PlayOut]:
        if not plays:
            return []
        game_ids = {p.game_id for p in plays}
        customer_ids = {p.customer_id for p in plays if p.customer_id is not None}
        games = {
            g.id: g
            for g in (
                await db.execute(select(ArcadeGame).where(ArcadeGame.id.in_(game_ids)))
            ).scalars()
        }
        customers: dict[UUID, Customer] = {}
        profiles: dict[UUID, ArcadeGuestProfile] = {}
        if customer_ids:
            customers = {
                c.id: c
                for c in (
                    await db.execute(select(Customer).where(Customer.id.in_(customer_ids)))
                ).scalars()
            }
            profiles = {
                p.customer_id: p
                for p in (
                    await db.execute(
                        select(ArcadeGuestProfile).where(
                            ArcadeGuestProfile.customer_id.in_(customer_ids)
                        )
                    )
                ).scalars()
            }
        outs: list[PlayOut] = []
        for p in plays:
            game = games[p.game_id]
            customer = customers.get(p.customer_id) if p.customer_id else None
            profile = profiles.get(p.customer_id) if p.customer_id else None
            outs.append(
                PlayOut(
                    id=p.id,
                    game_id=p.game_id,
                    game_name=game.name,
                    game_category=game.category,
                    card_uid=p.card_uid,
                    customer_id=p.customer_id,
                    customer_name=customer.full_name if customer else None,
                    child_name=profile.child_name if profile else None,
                    amount_minor=p.amount_minor,
                    currency=p.currency,
                    status=p.status,
                    decline_reason=p.decline_reason,
                    balance_after_minor=p.balance_after_minor,
                    transaction_id=p.transaction_id,
                    created_at=as_aware(p.created_at),
                )
            )
        return outs


def local_days_back(days: int) -> tuple[date, datetime]:
    """First local day of an N-day window ending today, and its UTC start."""
    first = venue_today() - timedelta(days=days - 1)
    return first, day_start_utc(first)

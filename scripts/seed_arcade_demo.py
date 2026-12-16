"""Seed the arcade demo: an Indian family entertainment centre with 30 days of history.

Re-runnable. A previous demo tenant with the same slug is retired (slug renamed, tenant
closed, logins disabled) and a fresh one is created. Ledger rows are immutable by
design, so old demo data is archived rather than deleted.

    docker compose exec api python scripts/seed_arcade_demo.py --dry-run
    docker compose exec api python scripts/seed_arcade_demo.py

Every value movement is a balanced double-entry ledger transaction, exactly the shape
the live arcade service posts: recharges credit the wallet against cash clearing,
bonus credit against the adjustment account, and plays debit the wallet into merchant
revenue through the game's mock reader device.
"""

import argparse
import asyncio
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
import hashlib
from pathlib import Path
import random
import sys
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.admin_permissions import AdminPermission  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.security import (  # noqa: E402
    encrypt_device_secret,
    generate_device_secret,
    hash_password,
)
from app.db.session import create_engine, create_session_factory  # noqa: E402

# Through app.models (which registers every table) to avoid an import cycle.
from app.models import (  # noqa: E402
    ArcadeGame,
    ArcadeGamePlay,
    ArcadeGuestProfile,
    ArcadeRecharge,
    ArcadeRechargePack,
)
from app.models.device.device import Card, Device  # noqa: E402
from app.models.identity.user import Permission, Role, RolePermission, User  # noqa: E402
from app.models.ledger.wallet import (  # noqa: E402
    Customer,
    LedgerAccount,
    LedgerEntry,
    Transaction,
    Wallet,
)
from app.models.tenant.organization import Membership, Organization, OrgSettings  # noqa: E402

VENUE_TZ = ZoneInfo("Asia/Kolkata")
CURRENCY = "INR"
DEFAULT_SLUG = "arcade-demo"
DEFAULT_NAME = "Jhoola Play Centre"
DEFAULT_PASSWORD = "ArcadeDemo@2026"  # noqa: S105 - documented demo login
LOW_BALANCE_MINOR = 6_000

# (email local part, full name, role name, permissions; None means the built-in owner role)
STAFF: tuple[tuple[str, str, str, list[str] | None], ...] = (
    ("owner", "Riya Kapoor", "owner", None),
    (
        "counter",
        "Arjun Mehta",
        "arcade_counter",
        [AdminPermission.ARCADE_POS.value, AdminPermission.ARCADE_PLAY.value],
    ),
    ("floor", "Sana Shaikh", "arcade_floor", [AdminPermission.ARCADE_PLAY.value]),
)

# name, category, price (rupees), popularity weight, enabled, description
GAMES: tuple[tuple[str, str, int, int, bool, str], ...] = (
    ("Turbo Drift Racer", "racing", 100, 10, True, "Twin-seat drift racing, 3 tracks"),
    ("Mumbai Taxi Rush", "racing", 80, 8, True, "Beat the traffic to Marine Drive"),
    ("Ghat Road Bike Rally", "racing", 90, 6, True, "Motorbike sim with tilt seat"),
    ("Zombie Siege VR", "vr", 150, 7, True, "4-minute VR shooter, age 12+"),
    ("Himalayan Coaster VR", "vr", 150, 5, True, "VR roller coaster ride"),
    ("Cyber Strike", "shooting", 80, 7, True, "Light-gun co-op shooter"),
    ("Water Gun Blaster", "shooting", 50, 6, True, "Hit the targets, win tickets"),
    ("Hoop Shot Champion", "sports", 60, 9, True, "60-second basketball challenge"),
    ("Air Hockey Arena", "sports", 60, 8, False, "Under maintenance: puck sensor"),
    ("Cricket Super Over", "sports", 100, 9, True, "Face a bowling machine, 6 balls"),
    ("Mini Bowling Lane", "sports", 70, 5, True, "Short-lane bowling, 2 frames"),
    ("Jackpot Coin Pusher", "redemption", 40, 7, True, "Redemption tickets every drop"),
    ("Claw Crane Deluxe", "redemption", 50, 10, True, "Plush prizes, skill claw"),
    ("Mini Carousel", "kiddie", 30, 6, True, "Kiddie ride, ages 2 to 6"),
    ("Whack-a-Croc", "kiddie", 40, 7, True, "Reflex game for little ones"),
)

# name, price, bonus (rupees), highlight, sale weight
PACKS: tuple[tuple[str, int, int, bool, int], ...] = (
    ("Starter", 200, 0, False, 34),
    ("Fun Pack", 500, 75, True, 38),
    ("Mega Pack", 1000, 200, False, 20),
    ("Party Pack", 2000, 500, False, 5),
)
PAYMENT_WEIGHTS = (("upi", 55), ("cash", 30), ("card", 15))

FIRST_NAMES = (
    "Aarav",
    "Vivaan",
    "Aditya",
    "Ishaan",
    "Rohan",
    "Kabir",
    "Arjun",
    "Rahul",
    "Vikram",
    "Siddharth",
    "Karan",
    "Nikhil",
    "Imran",
    "Farhan",
    "Joseph",
    "Harpreet",
    "Ananya",
    "Priya",
    "Sneha",
    "Kavya",
    "Meera",
    "Pooja",
    "Neha",
    "Divya",
    "Aisha",
    "Zoya",
    "Fatima",
    "Lakshmi",
    "Shreya",
    "Riddhi",
    "Tanvi",
    "Gurpreet",
    "Nisha",
    "Swati",
)
LAST_NAMES = (
    "Sharma",
    "Verma",
    "Patel",
    "Shah",
    "Iyer",
    "Nair",
    "Reddy",
    "Rao",
    "Gupta",
    "Joshi",
    "Kulkarni",
    "Deshmukh",
    "Banerjee",
    "Chatterjee",
    "Khan",
    "Qureshi",
    "Singh",
    "Gill",
    "Fernandes",
    "D'Souza",
    "Menon",
    "Pillai",
    "Agarwal",
    "Mehta",
    "Malhotra",
    "Bhat",
)
CHILD_NAMES = (
    "Aanya",
    "Myra",
    "Kiara",
    "Saanvi",
    "Anika",
    "Pari",
    "Ira",
    "Navya",
    "Reyansh",
    "Vihaan",
    "Ayaan",
    "Advik",
    "Krish",
    "Shaurya",
    "Atharv",
    "Dhruv",
    "Arnav",
    "Yash",
    "Zara",
    "Inaya",
    "Rehan",
    "Kabir",
    "Tara",
    "Riya",
)

WEEKDAY_HOURS = {11: 2, 12: 3, 13: 4, 14: 4, 15: 5, 16: 7, 17: 9, 18: 10, 19: 9, 20: 7, 21: 4}
WEEKEND_HOURS = {11: 5, 12: 7, 13: 8, 14: 8, 15: 8, 16: 9, 17: 10, 18: 10, 19: 9, 20: 7, 21: 4}


def _stamps(at: datetime) -> dict[str, datetime]:
    return {"created_at": at, "updated_at": at}


def _rupees(value: int) -> int:
    return value * 100


@dataclass(slots=True)
class Guest:
    customer: Customer
    wallet: Wallet
    account: LedgerAccount
    card: Card
    visits: int = 0
    last_seen: datetime | None = None


@dataclass(slots=True)
class Seeder:
    db: AsyncSession
    rng: random.Random
    org: Organization
    counter_user: User
    games: list[ArcadeGame]
    weights: list[int]
    packs: list[ArcadeRechargePack]
    cash: LedgerAccount
    revenue: LedgerAccount
    promo: LedgerAccount
    max_guests: int
    guests: list[Guest] = field(default_factory=list)
    used_uids: set[str] = field(default_factory=set)
    used_phones: set[str] = field(default_factory=set)
    used_receipts: set[str] = field(default_factory=set)
    # Rows are added layer by layer so foreign keys always point at flushed parents.
    customers: list[Customer] = field(default_factory=list)
    holders: list[object] = field(default_factory=list)
    transactions: list[Transaction] = field(default_factory=list)
    entries: list[LedgerEntry] = field(default_factory=list)
    activity: list[object] = field(default_factory=list)
    stats: Counter[str] = field(default_factory=Counter)

    # ---------- people ----------

    def _uid(self) -> str:
        while True:
            uid = f"AOS-{self.rng.getrandbits(32):08X}"
            if uid not in self.used_uids:
                self.used_uids.add(uid)
                return uid

    def _phone(self) -> str:
        while True:
            phone = f"+91{self.rng.choice('6789')}{self.rng.randint(0, 999_999_999):09d}"
            if phone not in self.used_phones:
                self.used_phones.add(phone)
                return phone

    def new_card(self, customer: Customer, at: datetime, status: str = "active") -> Card:
        card = Card(
            id=uuid4(),
            tenant_id=self.org.id,
            uid=self._uid(),
            type="wristband",
            status=status,
            customer_id=customer.id,
            **_stamps(at),
        )
        self.holders.append(card)
        return card

    def new_guest(self, at: datetime) -> Guest:
        first, last = self.rng.choice(FIRST_NAMES), self.rng.choice(LAST_NAMES)
        index = len(self.guests) + 1
        customer = Customer(
            id=uuid4(),
            tenant_id=self.org.id,
            external_id=f"ARC-{index:05d}",
            full_name=f"{first} {last}",
            phone=self._phone(),
            email=(
                f"{first.lower()}.{last.lower().replace(chr(39), '')}{index}@example.test"
                if self.rng.random() < 0.4
                else None
            ),
            status="active",
            **_stamps(at),
        )
        wallet = Wallet(
            id=uuid4(),
            tenant_id=self.org.id,
            customer_id=customer.id,
            balance_minor=0,
            currency=CURRENCY,
            type="credit",
            status="active",
            **_stamps(at),
        )
        account = LedgerAccount(
            id=uuid4(),
            tenant_id=self.org.id,
            code=f"wallet:{wallet.id}",
            type="wallet_liability",
            currency=CURRENCY,
            status="active",
            wallet_id=wallet.id,
            **_stamps(at),
        )
        child = self.rng.choice(CHILD_NAMES) if self.rng.random() < 0.8 else None
        if child and self.rng.random() < 0.2:
            child = f"{child} & {self.rng.choice(CHILD_NAMES)}"
        profile = ArcadeGuestProfile(
            id=uuid4(),
            tenant_id=self.org.id,
            customer_id=customer.id,
            child_name=child,
            notes=None,
            **_stamps(at),
        )
        self.customers.append(customer)
        self.holders.extend([wallet, account, profile])
        guest = Guest(customer, wallet, account, self.new_card(customer, at))
        self.guests.append(guest)
        return guest

    # ---------- money ----------

    def _txn(
        self,
        guest: Guest,
        kind: str,
        amount: int,
        at: datetime,
        description: str,
        system: LedgerAccount,
        device_id: UUID | None = None,
    ) -> Transaction:
        incoming = kind == "credit"
        txn = Transaction(
            id=uuid4(),
            tenant_id=self.org.id,
            idempotency_key=uuid4(),
            request_hash=hashlib.sha256(f"arcade-seed:{uuid4()}".encode()).hexdigest(),
            type=kind,
            amount_minor=amount,
            currency=CURRENCY,
            status="posted",
            wallet_id=guest.wallet.id,
            customer_id=guest.customer.id,
            device_id=device_id,
            description=description,
            **_stamps(at),
        )
        guest.wallet.balance_minor += amount if incoming else -amount
        guest.wallet.updated_at = at
        self.transactions.append(txn)
        for account, wallet_id, direction in (
            (guest.account, guest.wallet.id, "credit" if incoming else "debit"),
            (system, None, "debit" if incoming else "credit"),
        ):
            self.entries.append(
                LedgerEntry(
                    id=uuid4(),
                    tenant_id=self.org.id,
                    transaction_id=txn.id,
                    account_id=account.id,
                    wallet_id=wallet_id,
                    direction=direction,
                    amount_minor=amount,
                    currency=CURRENCY,
                    **_stamps(at),
                )
            )
        return txn

    def recharge(self, guest: Guest, at: datetime) -> None:
        if self.rng.random() < 0.04:
            pack, paid, bonus = None, _rupees(self.rng.choice((100, 300, 400, 700))), 0
        else:
            pack = self.rng.choices(self.packs, weights=[p[4] for p in PACKS])[0]
            paid, bonus = pack.price_minor, pack.bonus_minor
        method = self.rng.choices(
            [m for m, _ in PAYMENT_WEIGHTS], weights=[w for _, w in PAYMENT_WEIGHTS]
        )[0]
        while True:
            receipt = f"R{at.astimezone(VENUE_TZ):%y%m%d}-{self.rng.getrandbits(32):08X}"
            if receipt not in self.used_receipts:
                self.used_receipts.add(receipt)
                break
        paid_txn = self._txn(
            guest, "credit", paid, at, f"Recharge {receipt} ({method.upper()})", self.cash
        )
        bonus_txn = (
            self._txn(guest, "credit", bonus, at, f"Bonus credit {receipt}", self.promo)
            if bonus
            else None
        )
        self.activity.append(
            ArcadeRecharge(
                id=uuid4(),
                tenant_id=self.org.id,
                receipt_no=receipt,
                customer_id=guest.customer.id,
                wallet_id=guest.wallet.id,
                card_id=guest.card.id,
                pack_id=pack.id if pack else None,
                paid_minor=paid,
                bonus_minor=bonus,
                currency=CURRENCY,
                payment_method=method,
                status="paid",
                mock_upi_ref=(
                    f"MOCKUPI{self.rng.getrandbits(40):010X}" if method == "upi" else None
                ),
                paid_transaction_id=paid_txn.id,
                bonus_transaction_id=bonus_txn.id if bonus_txn else None,
                staff_user_id=self.counter_user.id,
                paid_at=at,
                **_stamps(at),
            )
        )
        self.stats["recharges"] += 1

    def play(self, guest: Guest, game: ArcadeGame, at: datetime) -> bool:
        started = guest.wallet.balance_minor >= game.price_minor
        txn = (
            self._txn(
                guest,
                "debit",
                game.price_minor,
                at,
                f"Play: {game.name}",
                self.revenue,
                device_id=game.device_id,
            )
            if started
            else None
        )
        self.activity.append(
            ArcadeGamePlay(
                id=uuid4(),
                tenant_id=self.org.id,
                game_id=game.id,
                card_id=guest.card.id,
                card_uid=guest.card.uid,
                customer_id=guest.customer.id,
                transaction_id=txn.id if txn else None,
                amount_minor=game.price_minor,
                currency=CURRENCY,
                status="started" if started else "declined",
                decline_reason=None if started else "insufficient_funds",
                balance_after_minor=guest.wallet.balance_minor,
                **_stamps(at),
            )
        )
        self.stats["plays" if started else "declined"] += 1
        return started

    # ---------- a visit ----------

    def pick_guest(self, at: datetime) -> Guest:
        returning = [
            g for g in self.guests if g.last_seen and at - g.last_seen > timedelta(hours=4)
        ]
        new_share = 0.45 if len(self.guests) < self.max_guests else 0.0
        if returning and (self.rng.random() >= new_share):
            # Regulars come back more often than one-off birthday visitors.
            return self.rng.choices(returning, weights=[1 + g.visits * 2 for g in returning])[0]
        return self.new_guest(at)

    def visit(self, at: datetime, now: datetime) -> None:
        guest = self.pick_guest(at)
        guest.visits += 1
        if guest.wallet.balance_minor < _rupees(300) or self.rng.random() < 0.6:
            self.recharge(guest, at)
        clock = at + timedelta(minutes=self.rng.randint(2, 6))
        wanted = self.rng.randint(4, 14)
        topped_up = False
        for _ in range(wanted):
            if clock > now:
                break
            game = self.rng.choices(self.games, weights=self.weights)[0]
            if not self.play(guest, game, clock):
                # Out of credit: some families top up at the counter and keep playing.
                if topped_up or self.rng.random() > 0.45:
                    break
                clock += timedelta(minutes=self.rng.randint(3, 8))
                if clock > now:
                    break
                self.recharge(guest, clock)
                topped_up = True
                continue
            clock += timedelta(minutes=self.rng.randint(3, 11))
        guest.last_seen = clock


def _visit_times(
    rng: random.Random, day: date, index: int, days: int, now: datetime
) -> list[datetime]:
    weekday = day.weekday()
    base = {4: 30, 5: 56, 6: 60}.get(weekday, 22)
    growth = 1 + 0.15 * index / max(days - 1, 1)  # gentle month-on-month growth story
    count = max(5, round(base * growth * rng.uniform(0.82, 1.18)))
    if day == now.astimezone(VENUE_TZ).date():
        # Demo day: a full day's footfall in the hours before the seed ran, so "today"
        # tiles look busy whenever the pitch happens. The last visits trail off near now.
        start = max(datetime.combine(day, time.min, VENUE_TZ), now - timedelta(hours=8))
        span = max((now - timedelta(minutes=20) - start).total_seconds(), 60.0)
        offsets = sorted(span * rng.random() ** 0.7 for _ in range(count))
        return [start + timedelta(seconds=offset) for offset in offsets]
    hours = WEEKEND_HOURS if weekday >= 5 else WEEKDAY_HOURS
    picked = rng.choices(list(hours), weights=list(hours.values()), k=count)
    times = [
        datetime.combine(day, time(hour, rng.randint(0, 59), rng.randint(0, 59)), VENUE_TZ)
        for hour in picked
    ]
    return sorted(t.astimezone(UTC) for t in times)


# ---------- tenant, staff, catalogue ----------


async def _retire_existing(db: AsyncSession, slug: str, stamp: str) -> bool:
    org = (await db.execute(select(Organization).where(Organization.slug == slug))).scalar()
    if org is None:
        return False
    org.slug = f"{slug}-archived-{stamp}"
    org.status = "closed"
    users = (await db.execute(select(User).where(User.tenant_id == org.id))).scalars()
    for user in users:
        user.email = f"archived-{stamp}-{user.email}"[:320]
        user.status = "inactive"
    await db.flush()
    return True


async def _role(db: AsyncSession, name: str, codes: list[str] | None) -> Role:
    role = (await db.execute(select(Role).where(Role.name == name))).scalar()
    if role is None:
        role = Role(
            id=uuid4(),
            name=name,
            description="Built-in tenant owner" if codes is None else f"Arcade demo: {name}",
            is_system=codes is None,
        )
        db.add(role)
        await db.flush()
    for code in codes or []:
        permission = (await db.execute(select(Permission).where(Permission.code == code))).scalar()
        if permission is None:
            permission = Permission(id=uuid4(), code=code, description=code)
            db.add(permission)
            await db.flush()
        linked = await db.execute(
            select(RolePermission.id).where(
                RolePermission.role_id == role.id, RolePermission.permission_id == permission.id
            )
        )
        if linked.first() is None:
            db.add(RolePermission(id=uuid4(), role_id=role.id, permission_id=permission.id))
    await db.flush()
    return role


async def seed(db: AsyncSession, args: argparse.Namespace) -> dict[str, object]:
    rng = random.Random(args.random_seed)  # noqa: S311 - deterministic demo data
    now = datetime.now(UTC)
    today = now.astimezone(VENUE_TZ).date()
    first_day = today - timedelta(days=args.days - 1)
    start = datetime.combine(first_day, time(9), VENUE_TZ).astimezone(UTC)
    stamp = now.strftime("%Y%m%d%H%M%S")
    retired = await _retire_existing(db, args.slug, stamp)

    org = Organization(
        id=uuid4(),
        name=args.tenant_name,
        slug=args.slug,
        status="active",
        default_currency=CURRENCY,
        **_stamps(start - timedelta(days=1)),
    )
    db.add(org)
    await db.flush()
    db.add(
        OrgSettings(
            id=uuid4(),
            tenant_id=org.id,
            timezone="Asia/Kolkata",
            branding={"display_name": args.tenant_name},
            config={"demo_data": True, "arcade_demo": True},
        )
    )

    users: dict[str, User] = {}
    for local, full_name, role_name, codes in STAFF:
        role = await _role(db, role_name, codes)
        user = User(
            id=uuid4(),
            tenant_id=org.id,
            email=f"{local}@{args.email_domain}",
            hashed_password=hash_password(args.password),
            full_name=full_name,
            status="active",
            role_id=role.id,
        )
        db.add(user)
        await db.flush()
        db.add(
            Membership(
                id=uuid4(), tenant_id=org.id, user_id=user.id, role_id=role.id, status="active"
            )
        )
        users[local] = user

    accounts = {
        kind: LedgerAccount(
            id=uuid4(),
            tenant_id=org.id,
            code=f"{kind}:{CURRENCY}",
            type=kind,
            currency=CURRENCY,
            status="active",
            **_stamps(start),
        )
        for kind in ("cash_clearing", "merchant_revenue", "adjustment")
    }
    db.add_all(accounts.values())

    games: list[ArcadeGame] = []
    devices: list[Device] = []
    for order, (name, category, price, _weight, enabled, description) in enumerate(GAMES):
        device = Device(
            id=uuid4(),
            tenant_id=org.id,
            name=f"{name} reader (mock)",
            serial=f"MOCK-RDR-{order + 1:03d}",
            type="reader",
            status="active",
            hmac_secret_encrypted=encrypt_device_secret(generate_device_secret()),
            hmac_secret_version=1,
            **_stamps(start),
        )
        devices.append(device)
        games.append(
            ArcadeGame(
                id=uuid4(),
                tenant_id=org.id,
                name=name,
                category=category,
                price_minor=_rupees(price),
                currency=CURRENCY,
                device_id=device.id,
                image_url=None,
                description=description,
                enabled=enabled,
                sort_order=order * 10,
                **_stamps(start),
            )
        )
    packs = [
        ArcadeRechargePack(
            id=uuid4(),
            tenant_id=org.id,
            name=name,
            price_minor=_rupees(price),
            bonus_minor=_rupees(bonus),
            currency=CURRENCY,
            active=True,
            highlight=highlight,
            sort_order=order * 10,
            **_stamps(start),
        )
        for order, (name, price, bonus, highlight, _w) in enumerate(PACKS)
    ]
    db.add_all(devices)
    await db.flush()
    db.add_all([*games, *packs])
    await db.flush()

    playable = [(g, w[3]) for g, w in zip(games, GAMES, strict=True) if g.enabled]
    seeder = Seeder(
        db=db,
        rng=rng,
        org=org,
        counter_user=users["counter"],
        games=[g for g, _ in playable],
        weights=[w for _, w in playable],
        packs=packs,
        cash=accounts["cash_clearing"],
        revenue=accounts["merchant_revenue"],
        promo=accounts["adjustment"],
        max_guests=args.guests,
    )
    for index in range(args.days):
        day = first_day + timedelta(days=index)
        for at in _visit_times(rng, day, index, args.days, now):
            if at <= now:
                seeder.visit(at, now)

    # Story beats for the profile screen: lost bands that were replaced, blocked bands.
    seen = [g for g in seeder.guests if g.last_seen is not None]
    rng.shuffle(seen)
    for guest in seen[:3]:
        guest.card.status = "lost"
        guest.card = seeder.new_card(guest.customer, guest.last_seen + timedelta(minutes=5))
    blocked = [g for g in seen[3:] if g.wallet.balance_minor >= _rupees(150)][:4]
    for guest in blocked:
        guest.card.status = "blocked"
        guest.card.updated_at = guest.last_seen + timedelta(minutes=10)

    db.add_all(seeder.customers)
    await db.flush()
    db.add_all([row for row in seeder.holders if not isinstance(row, LedgerAccount)])
    await db.flush()
    db.add_all([row for row in seeder.holders if isinstance(row, LedgerAccount)])
    await db.flush()
    db.add_all(seeder.transactions)
    await db.flush()
    db.add_all(seeder.entries)
    await db.flush()
    db.add_all(seeder.activity)
    await db.flush()

    low = sum(
        1
        for g in seeder.guests
        if g.card.status == "active" and g.wallet.balance_minor < LOW_BALANCE_MINOR
    )
    return {
        "retired_previous": retired,
        "tenant": f"{org.name} ({org.slug})",
        "logins": {local: f"{local}@{args.email_domain}" for local, *_ in STAFF},
        "password": args.password,
        "days": f"{first_day} to {today}",
        "games": len(games),
        "packs": len(packs),
        "guests": len(seeder.guests),
        "recharges": seeder.stats["recharges"],
        "plays": seeder.stats["plays"],
        "declined_plays": seeder.stats["declined"],
        "ledger_transactions": len(seeder.transactions),
        "low_balance_bands": low,
        "blocked_bands": len(blocked),
        "replaced_lost_bands": 3,
        "sample_band": seeder.guests[0].card.uid if seeder.guests else None,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--slug", default=DEFAULT_SLUG)
    parser.add_argument("--tenant-name", default=DEFAULT_NAME)
    parser.add_argument("--email-domain", default="arcadeos.demo")
    parser.add_argument("--password", default=DEFAULT_PASSWORD)
    parser.add_argument("--days", type=int, default=30, choices=range(1, 91), metavar="1-90")
    parser.add_argument("--guests", type=int, default=200)
    parser.add_argument("--random-seed", type=int, default=20261216)
    parser.add_argument(
        "--dry-run", action="store_true", help="Build everything, print totals, then roll back"
    )
    return parser


async def _run(args: argparse.Namespace) -> int:
    engine = create_engine(settings.database_url, echo=False)
    try:
        async with create_session_factory(engine)() as db, db.begin():
            result = await seed(db, args)
            if args.dry_run:
                await db.rollback()
    finally:
        await engine.dispose()
    print("DRY RUN: nothing was saved" if args.dry_run else "Arcade demo seeded")
    for key, value in result.items():
        print(f"  {key}: {value}")
    return 0


def main() -> int:
    return asyncio.run(_run(_parser().parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())

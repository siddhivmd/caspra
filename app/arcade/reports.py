# app/arcade/reports.py
"""Owner dashboard and sales reports.

Rows for the window are loaded once and bucketed in Python by the venue's local day
and hour. That keeps the maths identical on PostgreSQL and SQLite (tests), and a
venue's 30-day window is only a few thousand rows.
"""

from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import io
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.arcade.models import (
    ArcadeGame,
    ArcadeGamePlay,
    ArcadeRecharge,
    PaymentMethod,
    PlayStatus,
    RechargeStatus,
)
from app.arcade.schemas import (
    DailyPoint,
    DashboardOut,
    DayTotals,
    GameStat,
    HourStat,
    MethodStat,
    SalesDayRow,
    ArcadeSalesReportOut,
)
from app.arcade.service import (
    LOW_BALANCE_MINOR,
    WALLET_TYPE,
    ArcadeService,
    as_aware,
    day_start_utc,
    venue_today,
    venue_tz,
)
from app.core.config import settings
from app.core.domain_errors import ValidationError
from app.models.device.device import Card, CardStatus
from app.models.ledger.wallet import Customer, Wallet

MAX_REPORT_DAYS = 366


@dataclass
class _Window:
    recharges: list[tuple[datetime, int, int, str]] = field(default_factory=list)
    plays: list[tuple[datetime, UUID, int, str, UUID | None]] = field(default_factory=list)
    new_guests: list[datetime] = field(default_factory=list)


def _local(value: datetime) -> datetime:
    return as_aware(value).astimezone(venue_tz())


async def _load_window(db: AsyncSession, tenant_id: UUID, first: date, last: date) -> _Window:
    start = day_start_utc(first)
    end = day_start_utc(last + timedelta(days=1))
    window = _Window()
    recharge_rows = await db.execute(
        select(
            ArcadeRecharge.paid_at,
            ArcadeRecharge.paid_minor,
            ArcadeRecharge.bonus_minor,
            ArcadeRecharge.payment_method,
        ).where(
            ArcadeRecharge.tenant_id == tenant_id,
            ArcadeRecharge.status == RechargeStatus.PAID.value,
            ArcadeRecharge.paid_at >= start,
            ArcadeRecharge.paid_at < end,
        )
    )
    window.recharges = [
        (_local(at), paid, bonus, method) for at, paid, bonus, method in recharge_rows
    ]
    play_rows = await db.execute(
        select(
            ArcadeGamePlay.created_at,
            ArcadeGamePlay.game_id,
            ArcadeGamePlay.amount_minor,
            ArcadeGamePlay.status,
            ArcadeGamePlay.card_id,
        ).where(
            ArcadeGamePlay.tenant_id == tenant_id,
            ArcadeGamePlay.created_at >= start,
            ArcadeGamePlay.created_at < end,
        )
    )
    window.plays = [(_local(at), gid, amt, status, cid) for at, gid, amt, status, cid in play_rows]
    guest_rows = await db.execute(
        select(Customer.created_at).where(
            Customer.tenant_id == tenant_id,
            Customer.created_at >= start,
            Customer.created_at < end,
        )
    )
    window.new_guests = [_local(at) for (at,) in guest_rows]
    return window


def _day_totals(window: _Window, day: date) -> DayTotals:
    recharges = [r for r in window.recharges if r[0].date() == day]
    plays = [p for p in window.plays if p[0].date() == day]
    started = [p for p in plays if p[3] == PlayStatus.STARTED.value]
    return DayTotals(
        recharge_revenue_minor=sum(r[1] for r in recharges),
        recharge_count=len(recharges),
        bonus_issued_minor=sum(r[2] for r in recharges),
        plays_count=len(started),
        play_value_minor=sum(p[2] for p in started),
        declined_plays=len(plays) - len(started),
        active_wristbands=len({p[4] for p in started if p[4] is not None}),
        new_guests=sum(1 for g in window.new_guests if g.date() == day),
    )


async def _game_stats(db: AsyncSession, tenant_id: UUID, window: _Window) -> list[GameStat]:
    plays: Counter[UUID] = Counter()
    value: Counter[UUID] = Counter()
    for _, game_id, amount, status, _card in window.plays:
        if status == PlayStatus.STARTED.value:
            plays[game_id] += 1
            value[game_id] += amount
    games = (
        await db.execute(select(ArcadeGame).where(ArcadeGame.tenant_id == tenant_id))
    ).scalars()
    stats = [
        GameStat(
            game_id=g.id,
            name=g.name,
            category=g.category,
            plays=plays.get(g.id, 0),
            value_minor=value.get(g.id, 0),
        )
        for g in games
    ]
    return sorted(stats, key=lambda s: (-s.value_minor, -s.plays, s.name))


def _method_stats(window: _Window) -> list[MethodStat]:
    amount: Counter[str] = Counter()
    count: Counter[str] = Counter()
    for _, paid, _bonus, method in window.recharges:
        amount[method] += paid
        count[method] += 1
    return [
        MethodStat(method=m, amount_minor=amount.get(m.value, 0), count=count.get(m.value, 0))
        for m in PaymentMethod
    ]


async def dashboard(db: AsyncSession, tenant_id: UUID, days: int) -> DashboardOut:
    today = venue_today()
    first = today - timedelta(days=max(days, 2) - 1)
    window = await _load_window(db, tenant_id, first, today)
    series_first = today - timedelta(days=days - 1)

    daily: list[DailyPoint] = []
    for offset in range(days):
        day = series_first + timedelta(days=offset)
        totals = _day_totals(window, day)
        daily.append(
            DailyPoint(
                day=day,
                recharge_minor=totals.recharge_revenue_minor,
                play_minor=totals.play_value_minor,
                plays=totals.plays_count,
            )
        )

    in_series = _Window(
        recharges=[r for r in window.recharges if r[0].date() >= series_first],
        plays=[p for p in window.plays if p[0].date() >= series_first],
    )
    hours: Counter[int] = Counter(
        p[0].hour for p in in_series.plays if p[3] == PlayStatus.STARTED.value
    )

    currency = await ArcadeService().tenant_currency(db, tenant_id)
    active_band_holders = select(Card.customer_id).where(
        Card.tenant_id == tenant_id, Card.status == CardStatus.ACTIVE.value
    )
    low_balance = (
        await db.execute(
            select(func.count()).where(
                Wallet.tenant_id == tenant_id,
                Wallet.type == WALLET_TYPE,
                Wallet.currency == currency,
                Wallet.balance_minor < LOW_BALANCE_MINOR,
                Wallet.customer_id.in_(active_band_holders),
            )
        )
    ).scalar_one()
    blocked = (
        await db.execute(
            select(func.count()).where(
                Card.tenant_id == tenant_id,
                Card.status.in_([CardStatus.BLOCKED.value, CardStatus.LOST.value]),
            )
        )
    ).scalar_one()
    outstanding = (
        await db.execute(
            select(func.coalesce(func.sum(Wallet.balance_minor), 0)).where(
                Wallet.tenant_id == tenant_id,
                Wallet.type == WALLET_TYPE,
                Wallet.currency == currency,
            )
        )
    ).scalar_one()

    return DashboardOut(
        currency=currency,
        timezone=settings.arcade_timezone,
        days=days,
        today=_day_totals(window, today),
        yesterday=_day_totals(window, today - timedelta(days=1)),
        daily=daily,
        top_games=(await _game_stats(db, tenant_id, in_series))[:8],
        busiest_hours=[HourStat(hour=h, plays=hours.get(h, 0)) for h in range(24)],
        payment_methods=_method_stats(in_series),
        low_balance_wristbands=int(low_balance),
        blocked_wristbands=int(blocked),
        outstanding_balance_minor=int(outstanding),
    )


async def sales_report(
    db: AsyncSession, tenant_id: UUID, date_from: date, date_to: date
) -> ArcadeSalesReportOut:
    if date_to < date_from:
        raise ValidationError("date_to must be on or after date_from")
    if (date_to - date_from).days >= MAX_REPORT_DAYS:
        raise ValidationError(f"Reports cover at most {MAX_REPORT_DAYS} days")
    window = await _load_window(db, tenant_id, date_from, date_to)

    by_day: dict[date, dict[str, int]] = defaultdict(Counter)
    for at, paid, bonus, method in window.recharges:
        bucket = by_day[at.date()]
        bucket[method] += paid
        bucket["bonus"] += bonus
        bucket["recharges"] += 1
    for at, _game, amount, status, _card in window.plays:
        if status == PlayStatus.STARTED.value:
            bucket = by_day[at.date()]
            bucket["plays"] += 1
            bucket["play_value"] += amount

    rows: list[SalesDayRow] = []
    day = date_from
    while day <= date_to:
        b = by_day.get(day, Counter())
        cash, card, upi = b["cash"], b["card"], b["upi"]
        rows.append(
            SalesDayRow(
                day=day,
                cash_minor=cash,
                card_minor=card,
                upi_minor=upi,
                total_paid_minor=cash + card + upi,
                bonus_minor=b["bonus"],
                recharges=b["recharges"],
                plays=b["plays"],
                play_value_minor=b["play_value"],
            )
        )
        day += timedelta(days=1)

    return ArcadeSalesReportOut(
        currency=await ArcadeService().tenant_currency(db, tenant_id),
        date_from=date_from,
        date_to=date_to,
        days=rows,
        games=await _game_stats(db, tenant_id, window),
        payment_methods=_method_stats(window),
        total_paid_minor=sum(r.total_paid_minor for r in rows),
        total_bonus_minor=sum(r.bonus_minor for r in rows),
        total_play_value_minor=sum(r.play_value_minor for r in rows),
        total_plays=sum(r.plays for r in rows),
    )


def _rupees(minor: int) -> str:
    return f"{minor / 100:.2f}"


def sales_csv(report: ArcadeSalesReportOut, kind: str) -> str:
    """CSV for spreadsheets: amounts in major units (e.g. rupees), two decimals."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    if kind == "games":
        writer.writerow(["game", "category", "plays", f"revenue_{report.currency}"])
        for g in report.games:
            writer.writerow([g.name, g.category, g.plays, _rupees(g.value_minor)])
    else:
        writer.writerow(
            [
                "date",
                "cash",
                "card",
                "upi",
                "total_paid",
                "bonus_credit",
                "recharges",
                "plays",
                "play_value",
            ]
        )
        for r in report.days:
            writer.writerow(
                [
                    r.day.isoformat(),
                    _rupees(r.cash_minor),
                    _rupees(r.card_minor),
                    _rupees(r.upi_minor),
                    _rupees(r.total_paid_minor),
                    _rupees(r.bonus_minor),
                    r.recharges,
                    r.plays,
                    _rupees(r.play_value_minor),
                ]
            )
    return buffer.getvalue()

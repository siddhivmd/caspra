# app/arcade/router.py
"""Admin API routes for the arcade layer, mounted at /admin/api/v1/arcade."""

from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import deps
from app.api.deps import get_current_admin, require_admin_permission
from app.arcade import reports
from app.arcade.schemas import (
    ArcadeSalesReportOut,
    DashboardOut,
    GameCreate,
    GameOut,
    GameUpdate,
    GuestCreate,
    GuestDetailOut,
    GuestListOut,
    GuestUpdate,
    PackCreate,
    PackOut,
    PackUpdate,
    PlayListOut,
    PlayOut,
    PlayRefundRequest,
    PlayRequest,
    PlayResultOut,
    ReaderTopupRequest,
    RechargeCreate,
    RechargeListOut,
    RechargeOut,
    WristbandIssueRequest,
)
from app.arcade.service import ArcadeService, GuestFilter, venue_today
from app.core.admin_permissions import AdminPermission
from app.models.identity.user import User

router = APIRouter(prefix="/arcade", tags=["admin-arcade"])

Db = Annotated[AsyncSession, Depends(deps.get_db)]
AnyStaff = Annotated[User, Depends(get_current_admin)]
PosStaff = Annotated[User, Depends(require_admin_permission(AdminPermission.ARCADE_POS))]
FloorStaff = Annotated[User, Depends(require_admin_permission(AdminPermission.ARCADE_PLAY))]
Manager = Annotated[User, Depends(require_admin_permission(AdminPermission.ARCADE_MANAGE))]
Reporter = Annotated[User, Depends(require_admin_permission(AdminPermission.REPORTS_READ))]


# ---------- Games ----------


@router.get("/games", response_model=list[GameOut])
async def list_games(db: Db, user: AnyStaff) -> list[GameOut]:
    """All games on the floor, with today's play count and reader status."""
    return await ArcadeService().list_games(db, user.tenant_id)


@router.post("/games", response_model=GameOut, status_code=status.HTTP_201_CREATED)
async def create_game(payload: GameCreate, db: Db, user: Manager) -> GameOut:
    """Add a game. A mock reader device with its own HMAC secret is created for it."""
    return await ArcadeService().create_game(db, user.tenant_id, payload)


@router.patch("/games/{game_id}", response_model=GameOut)
async def update_game(game_id: UUID, payload: GameUpdate, db: Db, user: Manager) -> GameOut:
    return await ArcadeService().update_game(db, user.tenant_id, game_id, payload)


# ---------- Recharge packs ----------


@router.get("/packs", response_model=list[PackOut])
async def list_packs(db: Db, user: AnyStaff, active_only: bool = Query(False)) -> list[PackOut]:
    return await ArcadeService().list_packs(db, user.tenant_id, active_only=active_only)


@router.post("/packs", response_model=PackOut, status_code=status.HTTP_201_CREATED)
async def create_pack(payload: PackCreate, db: Db, user: Manager) -> PackOut:
    return await ArcadeService().create_pack(db, user.tenant_id, payload)


@router.patch("/packs/{pack_id}", response_model=PackOut)
async def update_pack(pack_id: UUID, payload: PackUpdate, db: Db, user: Manager) -> PackOut:
    return await ArcadeService().update_pack(db, user.tenant_id, pack_id, payload)


# ---------- Guests ----------


@router.get("/guests", response_model=GuestListOut)
async def search_guests(
    db: Db,
    user: AnyStaff,
    q: str | None = Query(None, max_length=120, description="Name, phone, child or band id"),
    filter: GuestFilter = Query("all"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> GuestListOut:
    return await ArcadeService().search_guests(
        db, user.tenant_id, q=q, guest_filter=filter, limit=limit, offset=offset
    )


@router.post("/guests", response_model=GuestDetailOut, status_code=status.HTTP_201_CREATED)
async def create_guest(payload: GuestCreate, db: Db, user: PosStaff) -> GuestDetailOut:
    """Register a guest: Caspra customer + credit wallet + (optionally) a QR wristband."""
    return await ArcadeService().create_guest(db, user.tenant_id, payload)


@router.get("/guests/{customer_id}", response_model=GuestDetailOut)
async def get_guest(customer_id: UUID, db: Db, user: AnyStaff) -> GuestDetailOut:
    return await ArcadeService().get_guest(db, user.tenant_id, customer_id)


@router.patch("/guests/{customer_id}", response_model=GuestDetailOut)
async def update_guest(
    customer_id: UUID, payload: GuestUpdate, db: Db, user: PosStaff
) -> GuestDetailOut:
    return await ArcadeService().update_guest(db, user.tenant_id, customer_id, payload)


@router.post(
    "/guests/{customer_id}/wristbands",
    response_model=GuestDetailOut,
    status_code=status.HTTP_201_CREATED,
)
async def issue_wristband(
    customer_id: UUID, payload: WristbandIssueRequest, db: Db, user: PosStaff
) -> GuestDetailOut:
    """Issue a new QR wristband, by default marking the guest's old band as lost."""
    return await ArcadeService().issue_wristband(db, user.tenant_id, customer_id, payload)


@router.post("/guests/{customer_id}/wristband/block", response_model=GuestDetailOut)
async def block_wristband(customer_id: UUID, db: Db, user: PosStaff) -> GuestDetailOut:
    """Block the guest's active band; it is refused at every game until unblocked."""
    return await ArcadeService().set_band_blocked(db, user.tenant_id, customer_id, blocked=True)


@router.post("/guests/{customer_id}/wristband/unblock", response_model=GuestDetailOut)
async def unblock_wristband(customer_id: UUID, db: Db, user: PosStaff) -> GuestDetailOut:
    return await ArcadeService().set_band_blocked(db, user.tenant_id, customer_id, blocked=False)


# ---------- Recharges ----------


@router.get("/recharges", response_model=RechargeListOut)
async def list_recharges(
    db: Db,
    user: AnyStaff,
    customer_id: UUID | None = Query(None),
    limit: int = Query(25, ge=1, le=200),
) -> RechargeListOut:
    items = await ArcadeService().list_recharges(
        db, user.tenant_id, customer_id=customer_id, limit=limit
    )
    return RechargeListOut(items=items)


@router.post("/recharges", response_model=RechargeOut, status_code=status.HTTP_201_CREATED)
async def create_recharge(payload: RechargeCreate, db: Db, user: PosStaff) -> RechargeOut:
    """Sell credit. Cash and card settle at once; UPI waits for mock confirmation."""
    return await ArcadeService().create_recharge(db, user.tenant_id, user, payload)


@router.get("/recharges/{recharge_id}", response_model=RechargeOut)
async def get_recharge(recharge_id: UUID, db: Db, user: AnyStaff) -> RechargeOut:
    return await ArcadeService().get_recharge(db, user.tenant_id, recharge_id)


@router.post("/recharges/{recharge_id}/mock-mark-paid", response_model=RechargeOut)
async def mock_mark_paid(recharge_id: UUID, db: Db, user: PosStaff) -> RechargeOut:
    """MOCK: confirm a pending UPI payment (stands in for a payment gateway callback)."""
    return await ArcadeService().mark_paid_mock(db, user.tenant_id, recharge_id)


@router.post("/recharges/{recharge_id}/cancel", response_model=RechargeOut)
async def cancel_recharge(recharge_id: UUID, db: Db, user: PosStaff) -> RechargeOut:
    return await ArcadeService().cancel_recharge(db, user.tenant_id, recharge_id)


# ---------- Plays ----------


@router.post("/simulate/play", response_model=PlayResultOut)
async def simulate_play(
    payload: PlayRequest, request: Request, db: Db, user: FloorStaff
) -> PlayResultOut:
    """MOCK reader scan: signs a Device API charge server-side for the game's reader.

    Returns 200 for both outcomes; ``status`` is ``started`` or ``declined``.
    """
    return await ArcadeService().simulate_play(db, request.app, user.tenant_id, payload)


@router.post("/simulate/topup", response_model=RechargeOut, status_code=status.HTTP_201_CREATED)
async def simulate_reader_topup(
    payload: ReaderTopupRequest, db: Db, user: FloorStaff
) -> RechargeOut:
    """MOCK pay-at-the-game: start a UPI top-up for the scanned band (shown as a QR)."""
    return await ArcadeService().reader_topup_mock(db, user.tenant_id, user, payload)


@router.post("/simulate/topup/{recharge_id}/mock-mark-paid", response_model=RechargeOut)
async def simulate_reader_topup_paid(recharge_id: UUID, db: Db, user: FloorStaff) -> RechargeOut:
    """MOCK: the guest paid the reader's UPI QR."""
    return await ArcadeService().reader_topup_settle_mock(
        db, user.tenant_id, recharge_id, paid=True
    )


@router.post("/simulate/topup/{recharge_id}/cancel", response_model=RechargeOut)
async def simulate_reader_topup_cancel(recharge_id: UUID, db: Db, user: FloorStaff) -> RechargeOut:
    return await ArcadeService().reader_topup_settle_mock(
        db, user.tenant_id, recharge_id, paid=False
    )


@router.get("/plays", response_model=PlayListOut)
async def list_plays(
    db: Db,
    user: AnyStaff,
    limit: int = Query(30, ge=1, le=200),
    since: datetime | None = Query(None),
    game_id: UUID | None = Query(None),
    customer_id: UUID | None = Query(None),
) -> PlayListOut:
    items = await ArcadeService().list_plays(
        db, user.tenant_id, limit=limit, since=since, game_id=game_id, customer_id=customer_id
    )
    return PlayListOut(items=items)


@router.post("/plays/{play_id}/refund", response_model=PlayOut)
async def refund_play(play_id: UUID, payload: PlayRefundRequest, db: Db, user: PosStaff) -> PlayOut:
    """Credit a play back to the guest's balance through a ledger refund."""
    return await ArcadeService().refund_play(db, user.tenant_id, play_id, payload)


# ---------- Reports ----------


@router.get("/reports/dashboard", response_model=DashboardOut)
async def dashboard(db: Db, user: Reporter, days: int = Query(7, ge=2, le=90)) -> DashboardOut:
    return await reports.dashboard(db, user.tenant_id, days)


def _default_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    end = date_to or venue_today()
    return (date_from or end - timedelta(days=29)), end


@router.get("/reports/sales", response_model=ArcadeSalesReportOut)
async def sales_report(
    db: Db,
    user: Reporter,
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
) -> ArcadeSalesReportOut:
    start, end = _default_range(date_from, date_to)
    return await reports.sales_report(db, user.tenant_id, start, end)


@router.get(
    "/reports/sales.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
async def sales_report_csv(
    db: Db,
    user: Reporter,
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    kind: Literal["daily", "games"] = Query("daily"),
) -> Response:
    start, end = _default_range(date_from, date_to)
    report = await reports.sales_report(db, user.tenant_id, start, end)
    filename = f"arcade-{kind}-{start.isoformat()}-to-{end.isoformat()}.csv"
    return Response(
        content=reports.sales_csv(report, kind),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

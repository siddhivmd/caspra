# tests/arcade/test_arcade_api.py
"""Arcade layer: games, guests, recharges, the mock reader simulator, RBAC, reports."""

import re
from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.arcade.models import ArcadeGamePlay
from app.core.config import Settings, settings, validate_runtime_settings
from app.core.security import create_access_token, hash_password
from app.models.device.device import Device
from app.models.identity.user import Permission, Role, RolePermission, User
from app.models.ledger.wallet import LedgerAccount, LedgerEntry, Transaction, Wallet
from app.models.tenant.organization import Membership, MembershipStatus

BASE = "/admin/api/v1/arcade"


@pytest.fixture(autouse=True)
def simulator_on(monkeypatch):
    monkeypatch.setattr(settings, "arcade_simulator_enabled", True)


async def _game(client, headers, **overrides) -> dict:
    payload = {"name": "Turbo Racer", "category": "racing", "price_minor": 8000} | overrides
    resp = await client.post(f"{BASE}/games", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _guest(client, headers, phone: str = "9876500001") -> dict:
    resp = await client.post(
        f"{BASE}/guests",
        json={"full_name": "Priya Sharma", "phone": phone, "child_name": "Aarav"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _recharge(client, headers, customer_id: str, method: str = "cash", **amount) -> dict:
    body = {"customer_id": customer_id, "payment_method": method} | (
        amount or {"amount_minor": 50_000}
    )
    resp = await client.post(f"{BASE}/recharges", json=body, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _play(client, headers, game_id: str, card_uid: str) -> dict:
    resp = await client.post(
        f"{BASE}/simulate/play", json={"game_id": game_id, "card_uid": card_uid}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _staff_headers(db_engine, tenant_id: str, codes: list[str]) -> dict[str, str]:
    """A non-admin role holding only the given permission codes."""
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as session:
        role = Role(name=f"staff-{'-'.join(codes)}", description="test staff")
        session.add(role)
        await session.flush()
        for code in codes:
            perm = Permission(code=code)
            session.add(perm)
            await session.flush()
            session.add(RolePermission(role_id=role.id, permission_id=perm.id))
        user = User(
            tenant_id=UUID(tenant_id),
            email=f"{role.name}@primary.test",
            hashed_password=hash_password("staffpassword"),
            role_id=role.id,
        )
        session.add(user)
        await session.flush()
        session.add(
            Membership(
                tenant_id=UUID(tenant_id),
                user_id=user.id,
                role_id=role.id,
                status=MembershipStatus.ACTIVE.value,
            )
        )
        await session.commit()
        return {"Authorization": f"Bearer {create_access_token(str(user.id))}"}


class TestGamesAndGuests:
    async def test_create_game_provisions_mock_reader_without_leaking_secret(
        self, client, auth_headers_admin, db_session
    ):
        game = await _game(client, auth_headers_admin)
        assert game["reader_status"] == "active"
        assert game["currency"] == "USD"
        device = await db_session.get(Device, UUID(game["device_id"]))
        assert device is not None
        assert device.hmac_secret_encrypted

        listed = await client.get(f"{BASE}/games", headers=auth_headers_admin)
        assert listed.status_code == 200
        assert [g["id"] for g in listed.json()] == [game["id"]]
        assert "secret" not in listed.text.lower()

    async def test_guest_gets_wallet_and_qr_wristband(self, client, auth_headers_admin):
        guest = await _guest(client, auth_headers_admin)
        assert guest["child_name"] == "Aarav"
        assert guest["balance_minor"] == 0
        assert guest["wristband"]["uid"].startswith("AOS-")

        assert guest["phone"] == "+919876500001"  # stored in one normalized format

        # The same number typed any other way is still a duplicate.
        for typed in ("9876500001", "+91 98765 00001", "098765-00001", "919876500001"):
            dup = await client.post(
                f"{BASE}/guests",
                json={"full_name": "Someone Else", "phone": typed},
                headers=auth_headers_admin,
            )
            assert dup.status_code == 409, typed

        found = await client.get(
            f"{BASE}/guests", params={"q": "aarav"}, headers=auth_headers_admin
        )
        assert found.json()["total"] == 1
        by_band = await client.get(
            f"{BASE}/guests",
            params={"q": guest["wristband"]["uid"].lower()},
            headers=auth_headers_admin,
        )
        assert by_band.json()["items"][0]["customer_id"] == guest["customer_id"]

    async def test_lost_band_swap_marks_old_band_lost(self, client, auth_headers_admin):
        guest = await _guest(client, auth_headers_admin)
        old_uid = guest["wristband"]["uid"]
        resp = await client.post(
            f"{BASE}/guests/{guest['customer_id']}/wristbands",
            json={"block_existing": True},
            headers=auth_headers_admin,
        )
        assert resp.status_code == 201
        detail = resp.json()
        assert detail["wristband"]["uid"] != old_uid
        statuses = {band["uid"]: band["status"] for band in detail["wristbands"]}
        assert statuses[old_uid] == "lost"

    async def test_phone_rules_on_create_and_edit(self, client, auth_headers_admin):
        bad = await client.post(
            f"{BASE}/guests",
            json={"full_name": "Short Number", "phone": "12345678"},
            headers=auth_headers_admin,
        )
        assert bad.status_code == 422

        first = await _guest(client, auth_headers_admin, phone="9876500011")
        second = await _guest(client, auth_headers_admin, phone="+44 7700 900123")
        assert second["phone"] == "+447700900123"

        url = f"{BASE}/guests/{second['customer_id']}"
        taken = await client.patch(url, json={"phone": "98765 00011"}, headers=auth_headers_admin)
        assert taken.status_code == 409
        # Saving a guest with their own number is not a clash.
        own = f"{BASE}/guests/{first['customer_id']}"
        same = await client.patch(own, json={"phone": "9876500011"}, headers=auth_headers_admin)
        assert same.status_code == 200, same.text


class TestRecharges:
    async def test_pack_recharge_books_paid_and_bonus_separately(
        self, client, auth_headers_admin, db_session
    ):
        guest = await _guest(client, auth_headers_admin)
        pack = await client.post(
            f"{BASE}/packs",
            json={"name": "Gold 500", "price_minor": 50_000, "bonus_minor": 7_500},
            headers=auth_headers_admin,
        )
        assert pack.status_code == 201
        receipt = await _recharge(
            client, auth_headers_admin, guest["customer_id"], "card", pack_id=pack.json()["id"]
        )
        assert receipt["status"] == "paid"
        assert receipt["total_credit_minor"] == 57_500
        assert receipt["balance_after_minor"] == 57_500
        assert re.fullmatch(r"R\d{6}-[0-9A-F]{8}", receipt["receipt_no"])

        wallet = await db_session.get(Wallet, UUID(guest["wallet_id"]))
        assert wallet.balance_minor == 57_500
        # Every arcade transaction is a balanced double entry; bonus hits ADJUSTMENT.
        txns = (
            (
                await db_session.execute(
                    select(Transaction).where(Transaction.wallet_id == wallet.id)
                )
            )
            .scalars()
            .all()
        )
        assert sorted(t.amount_minor for t in txns) == [7_500, 50_000]
        for txn in txns:
            entries = (
                (
                    await db_session.execute(
                        select(LedgerEntry).where(LedgerEntry.transaction_id == txn.id)
                    )
                )
                .scalars()
                .all()
            )
            debit = sum(e.amount_minor for e in entries if e.direction == "debit")
            credit = sum(e.amount_minor for e in entries if e.direction == "credit")
            assert debit == credit == txn.amount_minor
        adjustment = (
            await db_session.execute(
                select(LedgerAccount).where(LedgerAccount.type == "adjustment")
            )
        ).scalar_one()
        bonus_debit = (
            await db_session.execute(
                select(func.sum(LedgerEntry.amount_minor)).where(
                    LedgerEntry.account_id == adjustment.id
                )
            )
        ).scalar_one()
        assert bonus_debit == 7_500

    async def test_upi_waits_for_mock_confirmation_and_is_idempotent(
        self, client, auth_headers_admin
    ):
        guest = await _guest(client, auth_headers_admin)
        pending = await _recharge(client, auth_headers_admin, guest["customer_id"], "upi")
        assert pending["status"] == "pending"
        assert pending["mock_upi_payload"].startswith("upi://pay?")
        assert pending["balance_after_minor"] == 0

        url = f"{BASE}/recharges/{pending['id']}/mock-mark-paid"
        first = await client.post(url, headers=auth_headers_admin)
        second = await client.post(url, headers=auth_headers_admin)
        assert first.json()["status"] == second.json()["status"] == "paid"
        assert second.json()["balance_after_minor"] == 50_000

        cancel = await client.post(
            f"{BASE}/recharges/{pending['id']}/cancel", headers=auth_headers_admin
        )
        assert cancel.status_code == 409

    async def test_recharge_requires_exactly_one_amount_source(self, client, auth_headers_admin):
        guest = await _guest(client, auth_headers_admin)
        resp = await client.post(
            f"{BASE}/recharges",
            json={"customer_id": guest["customer_id"], "payment_method": "cash"},
            headers=auth_headers_admin,
        )
        assert resp.status_code == 422


class TestSimulatedPlay:
    async def test_play_charges_through_signed_device_api(
        self, client, auth_headers_admin, db_session
    ):
        game = await _game(client, auth_headers_admin)
        guest = await _guest(client, auth_headers_admin)
        await _recharge(client, auth_headers_admin, guest["customer_id"], amount_minor=10_000)

        result = await _play(client, auth_headers_admin, game["id"], guest["wristband"]["uid"])
        assert result["status"] == "started"
        assert result["balance_after_minor"] == 2_000
        assert result["child_name"] == "Aarav"

        txn = await db_session.get(Transaction, UUID(result["transaction_id"]))
        assert txn.type == "debit"
        assert str(txn.device_id) == game["device_id"]  # posted by the game's own reader

        feed = await client.get(f"{BASE}/plays", headers=auth_headers_admin)
        assert feed.json()["items"][0]["id"] == result["id"]

    async def test_double_tap_within_cooldown_is_not_charged_twice(
        self, client, auth_headers_admin, monkeypatch
    ):
        monkeypatch.setattr(settings, "arcade_play_cooldown_seconds", 5)
        game = await _game(client, auth_headers_admin, price_minor=5_000)
        other = await _game(client, auth_headers_admin, name="Hoop Shot", price_minor=5_000)
        guest = await _guest(client, auth_headers_admin)
        await _recharge(client, auth_headers_admin, guest["customer_id"], amount_minor=20_000)
        uid = guest["wristband"]["uid"]

        assert (await _play(client, auth_headers_admin, game["id"], uid))["status"] == "started"
        again = await _play(client, auth_headers_admin, game["id"], uid)
        assert again["status"] == "declined"
        assert again["decline_reason"] == "duplicate_scan"
        assert again["transaction_id"] is None
        assert again["balance_after_minor"] == 15_000  # charged once

        # Another game is a separate play, and once the window has passed the same game plays.
        assert (await _play(client, auth_headers_admin, other["id"], uid))["status"] == "started"
        monkeypatch.setattr(settings, "arcade_play_cooldown_seconds", 0)
        replay = await _play(client, auth_headers_admin, game["id"], uid)
        assert replay["status"] == "started"
        assert replay["balance_after_minor"] == 5_000

    async def test_low_balance_is_declined_without_charging(self, client, auth_headers_admin):
        game = await _game(client, auth_headers_admin)
        guest = await _guest(client, auth_headers_admin)
        await _recharge(client, auth_headers_admin, guest["customer_id"], amount_minor=5_000)

        result = await _play(client, auth_headers_admin, game["id"], guest["wristband"]["uid"])
        assert result["status"] == "declined"
        assert result["decline_reason"] == "insufficient_funds"
        assert result["balance_after_minor"] == 5_000
        assert result["transaction_id"] is None

    async def test_blocked_band_unknown_band_and_disabled_game(self, client, auth_headers_admin):
        game = await _game(client, auth_headers_admin)
        guest = await _guest(client, auth_headers_admin)
        await _recharge(client, auth_headers_admin, guest["customer_id"])
        uid = guest["wristband"]["uid"]

        unknown = await _play(client, auth_headers_admin, game["id"], "AOS-NOPE0000")
        assert unknown["decline_reason"] == "card_unknown"

        block = await client.post(
            f"/admin/api/v1/cards/{guest['wristband']['card_id']}/block",
            headers=auth_headers_admin,
        )
        assert block.status_code == 200, block.text
        blocked = await _play(client, auth_headers_admin, game["id"], uid)
        assert blocked["decline_reason"] == "card_blocked"

        await client.patch(
            f"{BASE}/games/{game['id']}", json={"enabled": False}, headers=auth_headers_admin
        )
        disabled = await _play(client, auth_headers_admin, game["id"], uid)
        assert disabled["decline_reason"] == "game_disabled"

    async def test_simulator_switch_off_refuses_plays(
        self, client, auth_headers_admin, monkeypatch
    ):
        game = await _game(client, auth_headers_admin)
        guest = await _guest(client, auth_headers_admin)
        monkeypatch.setattr(settings, "arcade_simulator_enabled", False)
        resp = await client.post(
            f"{BASE}/simulate/play",
            json={"game_id": game["id"], "card_uid": guest["wristband"]["uid"]},
            headers=auth_headers_admin,
        )
        assert resp.status_code == 503

    def test_production_refuses_simulator(self):
        unsafe = Settings(
            environment="production",
            testing=False,
            secret_key="x" * 40,
            device_hmac_secret="y" * 40,
            device_secret_encryption_key="z" * 40,
            firmware_signing_secret="w" * 40,
            device_hmac_v1_enabled=False,
            arcade_simulator_enabled=True,
        )
        with pytest.raises(RuntimeError, match="ARCADE_SIMULATOR_ENABLED"):
            validate_runtime_settings(unsafe)


class TestTenantIsolationAndRbac:
    async def test_other_tenant_cannot_play_or_see_games(
        self, client, auth_headers_admin, auth_headers_admin_other
    ):
        game = await _game(client, auth_headers_admin)
        guest = await _guest(client, auth_headers_admin)
        listed = await client.get(f"{BASE}/games", headers=auth_headers_admin_other)
        assert listed.json() == []
        resp = await client.post(
            f"{BASE}/simulate/play",
            json={"game_id": game["id"], "card_uid": guest["wristband"]["uid"]},
            headers=auth_headers_admin_other,
        )
        assert resp.status_code == 404

    async def test_floor_staff_can_scan_but_not_sell_or_manage(
        self, client, db_engine, seeded_admin, auth_headers_admin, db_session
    ):
        game = await _game(client, auth_headers_admin)
        guest = await _guest(client, auth_headers_admin)
        await _recharge(client, auth_headers_admin, guest["customer_id"])
        floor = await _staff_headers(db_engine, seeded_admin["tenant_id"], ["arcade:play"])

        played = await _play(client, floor, game["id"], guest["wristband"]["uid"])
        assert played["status"] == "started"
        assert (
            await client.post(
                f"{BASE}/games",
                json={"name": "Nope", "category": "vr", "price_minor": 100},
                headers=floor,
            )
        ).status_code == 403
        assert (
            await client.post(
                f"{BASE}/recharges",
                json={
                    "customer_id": guest["customer_id"],
                    "payment_method": "cash",
                    "amount_minor": 100,
                },
                headers=floor,
            )
        ).status_code == 403
        assert (await client.get(f"{BASE}/reports/dashboard", headers=floor)).status_code == 403
        plays = (await db_session.execute(select(func.count(ArcadeGamePlay.id)))).scalar_one()
        assert plays == 1


class TestReports:
    async def test_dashboard_sales_and_csv_reflect_activity(
        self, client, auth_headers_admin, monkeypatch
    ):
        monkeypatch.setattr(settings, "arcade_play_cooldown_seconds", 0)  # two plays in a row
        game = await _game(client, auth_headers_admin)
        guest = await _guest(client, auth_headers_admin)
        await _recharge(client, auth_headers_admin, guest["customer_id"], "cash")
        await _play(client, auth_headers_admin, game["id"], guest["wristband"]["uid"])
        await _play(client, auth_headers_admin, game["id"], guest["wristband"]["uid"])

        dash = await client.get(
            f"{BASE}/reports/dashboard", params={"days": 7}, headers=auth_headers_admin
        )
        assert dash.status_code == 200, dash.text
        body = dash.json()
        assert body["today"]["recharge_revenue_minor"] == 50_000
        assert body["today"]["plays_count"] == 2
        assert body["today"]["active_wristbands"] == 1
        assert body["top_games"][0]["plays"] == 2
        assert len(body["daily"]) == 7
        assert sum(h["plays"] for h in body["busiest_hours"]) == 2

        sales = await client.get(f"{BASE}/reports/sales", headers=auth_headers_admin)
        assert sales.json()["total_paid_minor"] == 50_000
        assert sales.json()["total_play_value_minor"] == 16_000

        csv_resp = await client.get(
            f"{BASE}/reports/sales.csv", params={"kind": "games"}, headers=auth_headers_admin
        )
        assert csv_resp.headers["content-type"].startswith("text/csv")
        assert "Turbo Racer,racing,2,160.00" in csv_resp.text


class TestReaderTopup:
    """MOCK pay-at-the-game top-up, available to floor staff without counter rights."""

    async def _setup(self, client, db_engine, seeded_admin, auth_headers_admin):
        pack = await client.post(
            f"{BASE}/packs",
            json={"name": "Starter", "price_minor": 20_000, "bonus_minor": 2_000},
            headers=auth_headers_admin,
        )
        assert pack.status_code == 201, pack.text
        guest = await _guest(client, auth_headers_admin)
        floor = await _staff_headers(db_engine, seeded_admin["tenant_id"], ["arcade:play"])
        return pack.json(), guest, floor

    async def test_floor_staff_tops_up_a_low_band_then_plays(
        self, client, db_engine, seeded_admin, auth_headers_admin
    ):
        pack, guest, floor = await self._setup(client, db_engine, seeded_admin, auth_headers_admin)
        game = await _game(client, auth_headers_admin, price_minor=10_000)
        uid = guest["wristband"]["uid"]
        assert (await _play(client, floor, game["id"], uid))["status"] == "declined"

        started = await client.post(
            f"{BASE}/simulate/topup", json={"card_uid": uid, "pack_id": pack["id"]}, headers=floor
        )
        assert started.status_code == 201, started.text
        topup = started.json()
        assert topup["status"] == "pending"
        assert topup["mock_upi_payload"].startswith("upi://pay?")

        paid = await client.post(
            f"{BASE}/simulate/topup/{topup['id']}/mock-mark-paid", headers=floor
        )
        assert paid.status_code == 200, paid.text
        assert paid.json()["status"] == "paid"
        assert paid.json()["balance_after_minor"] == 22_000

        played = await _play(client, floor, game["id"], uid)
        assert played["status"] == "started"
        assert played["balance_after_minor"] == 12_000

    async def test_lost_band_cannot_top_up_at_a_game(
        self, client, db_engine, seeded_admin, auth_headers_admin
    ):
        pack, guest, floor = await self._setup(client, db_engine, seeded_admin, auth_headers_admin)
        old_uid = guest["wristband"]["uid"]
        swapped = await client.post(
            f"{BASE}/guests/{guest['customer_id']}/wristbands",
            json={"block_existing": True},
            headers=auth_headers_admin,
        )
        assert swapped.status_code == 201, swapped.text
        resp = await client.post(
            f"{BASE}/simulate/topup",
            json={"card_uid": old_uid, "pack_id": pack["id"]},
            headers=floor,
        )
        assert resp.status_code == 409

    async def test_reader_cannot_settle_a_counter_cash_sale(
        self, client, db_engine, seeded_admin, auth_headers_admin
    ):
        _pack, guest, floor = await self._setup(client, db_engine, seeded_admin, auth_headers_admin)
        cash = await _recharge(client, auth_headers_admin, guest["customer_id"], method="cash")
        resp = await client.post(f"{BASE}/simulate/topup/{cash['id']}/cancel", headers=floor)
        assert resp.status_code == 409


class TestBandControlAndRefunds:
    async def test_blocked_band_is_refused_until_unblocked(self, client, auth_headers_admin):
        game = await _game(client, auth_headers_admin)
        guest = await _guest(client, auth_headers_admin)
        await _recharge(client, auth_headers_admin, guest["customer_id"])
        uid, cid = guest["wristband"]["uid"], guest["customer_id"]

        blocked = await client.post(
            f"{BASE}/guests/{cid}/wristband/block", headers=auth_headers_admin
        )
        assert blocked.status_code == 200, blocked.text
        assert blocked.json()["wristband"]["status"] == "blocked"
        declined = await _play(client, auth_headers_admin, game["id"], uid)
        assert declined["decline_reason"] == "card_blocked"
        again = await client.post(
            f"{BASE}/guests/{cid}/wristband/block", headers=auth_headers_admin
        )
        assert again.status_code == 409

        unblocked = await client.post(
            f"{BASE}/guests/{cid}/wristband/unblock", headers=auth_headers_admin
        )
        assert unblocked.json()["wristband"]["status"] == "active"
        assert (await _play(client, auth_headers_admin, game["id"], uid))["status"] == "started"

    async def test_refunded_play_restores_balance_and_leaves_reports(
        self, client, db_engine, seeded_admin, auth_headers_admin
    ):
        game = await _game(client, auth_headers_admin, price_minor=8_000)
        guest = await _guest(client, auth_headers_admin)
        await _recharge(client, auth_headers_admin, guest["customer_id"])
        played = await _play(client, auth_headers_admin, game["id"], guest["wristband"]["uid"])
        assert played["balance_after_minor"] == 42_000

        floor = await _staff_headers(db_engine, seeded_admin["tenant_id"], ["arcade:play"])
        url = f"{BASE}/plays/{played['id']}/refund"
        body = {"reason": "Machine did not start"}
        assert (await client.post(url, json=body, headers=floor)).status_code == 403

        refunded = await client.post(url, json=body, headers=auth_headers_admin)
        assert refunded.status_code == 200, refunded.text
        assert refunded.json()["status"] == "refunded"
        detail = await client.get(
            f"{BASE}/guests/{guest['customer_id']}", headers=auth_headers_admin
        )
        assert detail.json()["balance_minor"] == 50_000
        assert (await client.post(url, json=body, headers=auth_headers_admin)).status_code == 409

        sales = await client.get(f"{BASE}/reports/sales", headers=auth_headers_admin)
        assert sales.json()["total_plays"] == 0
        assert sales.json()["total_play_value_minor"] == 0

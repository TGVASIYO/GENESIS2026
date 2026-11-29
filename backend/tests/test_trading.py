import asyncio
from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi import HTTPException

from app.services import trading
from app.services.trading import (
    net_worth,
    check_squeeze,
    place_order,
    preview_order,
    place_order_v1,
    forced_cover_scan,
)
from app.state import app_state


@pytest.fixture(autouse=True)
def reset_trading_state():
    trading._in_flight.clear()
    trading._idempotency_store.clear()
    trading._user_order_timestamps.clear()
    prev_open = app_state.market_open
    app_state.market_open = True
    app_state.prices["TMND"] = 100.0
    app_state.symbol_by_company["comp-1"] = "TMND"
    yield
    app_state.market_open = prev_open


def _mock_conn(balance=25000.0, collateral=0.0, long_pos=None, short_pos=None, status="ACTIVE", holdings_rows=None):
    conn = MagicMock()
    tx = MagicMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    conn.transaction.return_value = tx

    async def fetchrow(query, *args):
        if "FROM profiles" in query:
            return {"status": status}
        if "FROM wallets" in query:
            return {"balance": balance, "collateral_locked": collateral}
        if "FROM holdings" in query and "side=$3" in query:
            side = args[2]
            return long_pos if side == "LONG" else short_pos
        return None

    conn.fetchrow = AsyncMock(side_effect=fetchrow)
    conn.fetch = AsyncMock(return_value=holdings_rows or [])
    conn.execute = AsyncMock(return_value=None)
    return conn


def test_net_worth_no_positions():
    assert net_worth(25000, 0, [], []) == 25000


def test_short_profit_when_price_falls():
    # short 10 @ 100 -> cash 24000, collateral 1000; price->60, liability 600
    assert net_worth(24000, 1000, [], [(10, 60)]) == 24400


def test_squeeze_trigger():
    assert check_squeeze(100, 180) and not check_squeeze(100, 179.99)


def test_place_order_buy_sell_short_cover():
    conn_buy = _mock_conn(balance=25000.0)
    res = asyncio.run(place_order(conn_buy, "u1", "comp-1", "BUY", 10))
    assert res["status"] == "FILLED" and res["total"] == 1000.0

    conn_sell = _mock_conn(balance=24000.0, long_pos={"id": "h1", "quantity": 10, "avg_entry_price": 100.0})
    res_sell = asyncio.run(place_order(conn_sell, "u1", "comp-1", "SELL", 10))
    assert res_sell["realized_pnl"] == 0.0

    conn_short = _mock_conn(balance=25000.0)
    res_short = asyncio.run(place_order(conn_short, "u1", "comp-1", "SHORT", 10))
    assert res_short["action"] == "SHORT"

    app_state.prices["TMND"] = 80.0
    conn_cover = _mock_conn(balance=24000.0, collateral=2000.0, short_pos={"id": "h2", "quantity": 10, "avg_entry_price": 100.0})
    res_cover = asyncio.run(place_order(conn_cover, "u1", "comp-1", "COVER", 10))
    assert res_cover["realized_pnl"] == 200.0


def test_place_order_guardrails():
    # 40-share cap
    conn = _mock_conn(balance=25000.0, long_pos={"id": "h1", "quantity": 35, "avg_entry_price": 100.0})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(place_order(conn, "u1", "comp-1", "BUY", 6))
    assert exc.value.status_code == 422

    # 35% concentration cap (35% of 25000 = 8750; buying 90 shares @ 100 -> 9000 > 8750, but >40 shares so test with price 1000)
    app_state.prices["TMND"] = 1000.0
    conn_cap = _mock_conn(balance=25000.0)
    with pytest.raises(HTTPException) as exc_cap:
        asyncio.run(place_order(conn_cap, "u1", "comp-1", "BUY", 9))
    assert exc_cap.value.status_code == 422

    # Market paused on legacy place_order -> 423
    app_state.market_open = False
    with pytest.raises(HTTPException) as exc_paused:
        asyncio.run(place_order(conn_cap, "u1", "comp-1", "BUY", 1))
    assert exc_paused.value.status_code == 423


def test_preview_order_buy_and_sell():
    conn = _mock_conn(balance=25000.0)
    res_buy = asyncio.run(preview_order(conn, "u1", "TMND", "BUY", 10))
    assert res_buy == {
        "est_exec_price": 100.0,
        "impact_pct": 0.0,
        "required_margin": 1000.0,
        "buying_power": 25000.0,
    }
    res_sell = asyncio.run(preview_order(conn, "u1", "TMND", "SELL", 10))
    assert res_sell["required_margin"] == 0.0


def test_place_order_v1_frozen_paused_inflight_ratelimit_replay():
    # Frozen user -> 403
    conn_frozen = _mock_conn(status="SUSPENDED")
    with pytest.raises(HTTPException) as exc_frozen:
        asyncio.run(place_order_v1(conn_frozen, "u1", "cid-frozen", "TMND", "BUY", 1))
    assert exc_frozen.value.status_code == 403

    # Market paused -> 503
    app_state.market_open = False
    conn = _mock_conn()
    with pytest.raises(HTTPException) as exc_paused:
        asyncio.run(place_order_v1(conn, "u1", "cid-paused", "TMND", "BUY", 1))
    assert exc_paused.value.status_code == 503
    app_state.market_open = True

    # In-flight -> 409
    trading._in_flight.add(("u1", "cid-inflight"))
    with pytest.raises(HTTPException) as exc_inflight:
        asyncio.run(place_order_v1(conn, "u1", "cid-inflight", "TMND", "BUY", 1))
    assert exc_inflight.value.status_code == 409
    trading._in_flight.discard(("u1", "cid-inflight"))

    # Idempotent replay -> replayed: True, same order_id
    first = asyncio.run(place_order_v1(conn, "u1", "cid-1", "TMND", "BUY", 5))
    assert first["status"] == "FILLED" and first["replayed"] is False
    second = asyncio.run(place_order_v1(conn, "u1", "cid-1", "TMND", "BUY", 5))
    assert second["replayed"] is True and second["order_id"] == first["order_id"]

    # Rate limit (>2 new orders/s for u1) -> 429
    asyncio.run(place_order_v1(conn, "u1", "cid-2", "TMND", "BUY", 1))
    with pytest.raises(HTTPException) as exc_rl:
        asyncio.run(place_order_v1(conn, "u1", "cid-3", "TMND", "BUY", 1))
    assert exc_rl.value.status_code == 429


def test_forced_cover_scan_executes_at_180_pct():
    app_state.prices["TMND"] = 185.0
    conn = _mock_conn(
        balance=24000.0,
        collateral=2000.0,
        holdings_rows=[{
            "id": "h-short",
            "user_id": "u1",
            "company_id": "comp-1",
            "symbol": "TMND",
            "side": "SHORT",
            "quantity": 10,
            "avg_entry_price": 100.0,
        }],
    )
    pool = MagicMock()
    acq = MagicMock()
    acq.__aenter__ = AsyncMock(return_value=conn)
    acq.__aexit__ = AsyncMock(return_value=None)
    pool.acquire.return_value = acq

    asyncio.run(forced_cover_scan(pool))
    assert conn.execute.call_count == 3

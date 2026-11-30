
"""M3 participant bootstrap endpoint."""

from fastapi import APIRouter, Depends

from ..core import db
from ..core.security import require_participant
from ..services.trading import _wallet_snapshot
from ..state import app_state

router = APIRouter(prefix="/api/v1", tags=["M3 Wallet"])


@router.get("/bootstrap")
async def bootstrap(user=Depends(require_participant)):
    async with db.pool.acquire() as conn:
        wallet = await _wallet_snapshot(conn, user["sub"])

        holdings = await conn.fetch(
            """
            SELECT
                h.side,
                h.quantity,
                h.avg_entry_price,
                c.symbol
            FROM holdings h
            JOIN companies c ON c.id = h.company_id
            WHERE h.user_id = $1
            ORDER BY c.symbol
            """,
            user["sub"],
        )

        profile = await conn.fetchrow(
            """
            SELECT id, full_name, reg_number, email, role, status
            FROM profiles
            WHERE id = $1
            """,
            user["sub"],
        )

        market = await conn.fetchrow(
            """
            SELECT is_market_open, is_leaderboard_frozen
            FROM market_settings
            WHERE id = 1
            """
        )

    positions = []

    for holding in holdings:
        symbol = holding["symbol"]
        market_price = app_state.prices.get(
            symbol, float(holding["avg_entry_price"])
        )

        positions.append({
            "symbol": symbol,
            "type": holding["side"],
            "qty": float(holding["quantity"]),
            "avg_entry_price": float(holding["avg_entry_price"]),
            "market_price": market_price,
        })

    return {
        "user": dict(profile) if profile else None,
        "wallet": wallet,
        "holdings": positions,
        "tick": {
            "enabled": app_state.ticks_enabled,
            "prices": app_state.prices,
        },
        "candles": {
            "5s": [],
            "15s": [],
            "1m": [],
        },
        "market": {
            "paused": not (
                market["is_market_open"] if market else app_state.market_open
            ),
        },
        "news": [],
        "server_time": __import__("time").time(),
    }

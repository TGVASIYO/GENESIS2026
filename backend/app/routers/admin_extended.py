
"""M7 extended admin read endpoints."""

import hmac
import os
from uuid import UUID
from fastapi import APIRouter, Depends, Header, HTTPException, Query

from ..services import scenarios
from ..schemas.admin import WhaleRequest
import json
from pydantic import BaseModel, Field, field_validator

from ..core import db
from ..core.security import require_admin
from ..services.trading import _wallet_snapshot
from ..services.ws_manager import ws_manager
from ..state import app_state


class AdminAlertRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    severity: str = Field(default="INFO")

    @field_validator("severity")
    @classmethod
    def validate_severity(cls, value):
        value = value.upper()
        if value not in {"INFO", "WARNING", "CRITICAL"}:
            raise ValueError("Severity must be INFO, WARNING, or CRITICAL")
        return value


class JitterRequest(BaseModel):
    enabled: bool

class PriceOverrideRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=20)
    price: float = Field(gt=0)
class WhaleRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=20)
    side: str
    qty: int = Field(gt=0)

    @field_validator("side")
    @classmethod
    def validate_side(cls, value):
        value = value.upper()
        if value not in {"BUY", "SELL"}:
            raise ValueError("Side must be BUY or SELL")
        return value

router = APIRouter(
    prefix="/api/v1/admin",
    tags=["M7 Admin"],
)


async def require_m7_admin(
    x_admin_secret: str | None = Header(default=None, alias="X-Admin-Secret"),
    admin=Depends(require_admin),
):
    expected = os.getenv("ADMIN_SECRET")

    if not expected:
        raise HTTPException(
            status_code=503,
            detail="ADMIN_SECRET is not configured on the server",
        )

    if not x_admin_secret or not hmac.compare_digest(x_admin_secret, expected):
        raise HTTPException(status_code=403, detail="Invalid admin secret")

    return admin


@router.get("/telemetry", dependencies=[Depends(require_m7_admin)])
async def telemetry():
    pool = db.pool

    if pool is None:
        raise HTTPException(status_code=503, detail="Database unavailable")

    async with pool.acquire() as conn:
        market = await conn.fetchrow(
            "SELECT is_market_open FROM market_settings WHERE id=1"
        )

    pool_size = pool.get_size()
    idle_connections = pool.get_idle_size()

    return {
        "active_ws": len(ws_manager.clients),
        "orders_per_sec": None,
        "db_pool": {
            "size": pool_size,
            "in_use": pool_size - idle_connections,
        },
        "paused": not market["is_market_open"] if market else not app_state.market_open,
        "jitter_enabled": app_state.jitter_enabled,
    }


@router.get("/exposure", dependencies=[Depends(require_m7_admin)])
async def exposure():
    async with db.pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT h.side, h.quantity, c.symbol, c.name
            FROM holdings h
            JOIN companies c ON c.id = h.company_id
            """
        )

        total_cash = await conn.fetchval(
            "SELECT COALESCE(SUM(balance), 0) FROM wallets"
        )

    bought = {}
    shorted = {}

    for row in rows:
        symbol = row["symbol"]
        item = bought if row["side"] == "LONG" else shorted

        if symbol not in item:
            item[symbol] = {
                "symbol": symbol,
                "company": row["name"],
                "quantity": 0,
                "market_value": 0.0,
            }

        quantity = int(row["quantity"])
        price = float(app_state.prices.get(symbol, 0))

        item[symbol]["quantity"] += quantity
        item[symbol]["market_value"] += quantity * price

    def top_five(items):
        result = sorted(
            items.values(),
            key=lambda item: item["market_value"],
            reverse=True,
        )[:5]

        for item in result:
            item["market_value"] = round(item["market_value"], 2)

        return result

    return {
        "top5_bought": top_five(bought),
        "top5_shorted": top_five(shorted),
        "total_virtual_cash": round(float(total_cash), 2),
    }


@router.get("/leaderboard/overview", dependencies=[Depends(require_m7_admin)])
async def leaderboard_overview():
    rankings = app_state.admin_live

    return {
        "total_participants": len(rankings),
        "top20": rankings[:20],
        "bottom20": rankings[-20:],
    }


@router.get("/users/{reg_no}", dependencies=[Depends(require_m7_admin)])
async def get_user(reg_no: str):
    async with db.pool.acquire() as conn:
        profile = await conn.fetchrow(
            """
            SELECT id, full_name, reg_number, email, role, status, created_at
            FROM profiles
            WHERE reg_number = $1
            """,
            reg_no,
        )

        if not profile:
            raise HTTPException(status_code=404, detail="User not found")

        wallet = await _wallet_snapshot(conn, profile["id"])

        holdings = await conn.fetch(
            """
            SELECT h.side, h.quantity, h.avg_entry_price, c.name, c.symbol
            FROM holdings h
            JOIN companies c ON c.id = h.company_id
            WHERE h.user_id = $1
            ORDER BY c.symbol
            """,
            profile["id"],
        )

    positions = []

    for row in holdings:
        symbol = row["symbol"]
        price = float(
            app_state.prices.get(symbol, float(row["avg_entry_price"]))
        )

        positions.append({
            "company": row["name"],
            "symbol": symbol,
            "side": row["side"],
            "quantity": int(row["quantity"]),
            "avg_entry_price": float(row["avg_entry_price"]),
            "current_price": price,
        })

    return {
        "profile": dict(profile),
        "wallet": wallet,
        "positions": positions,
    }


@router.get("/trades", dependencies=[Depends(require_m7_admin)])
async def get_trades(
    reg_no: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
):
    async with db.pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT
                t.id, t.user_id, p.full_name, p.reg_number,
                t.side, t.quantity, t.price, t.realized_pnl,
                t.forced, t.created_at, c.symbol
            FROM transactions t
            JOIN profiles p ON p.id = t.user_id
            JOIN companies c ON c.id = t.company_id
            WHERE ($1::text IS NULL OR p.reg_number = $1)
            ORDER BY t.created_at DESC, t.id DESC
            LIMIT $2
            """,
            reg_no,
            limit,
        )

    return [dict(row) for row in rows]




@router.get("/audit/search", dependencies=[Depends(require_m7_admin)])
async def search_audit_logs(
    action: str | None = None,
    actor_id: UUID | None = None,
    before_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
):
    async with db.pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, actor_id, action, detail, created_at
            FROM audit_log
            WHERE ($1::text IS NULL OR action = $1)
              AND ($2::uuid IS NULL OR actor_id = $2)
              AND ($3::bigint IS NULL OR id < $3)
            ORDER BY id DESC
            LIMIT $4
            """,
            action,
            actor_id,
            before_id,
            limit,
        )

    return [dict(row) for row in rows]
@router.post("/whale", dependencies=[Depends(require_m7_admin)])
async def inject_whale(
    request: WhaleRequest,
    admin=Depends(require_m7_admin),
):
    symbol = str(request.symbol).strip().upper()

    if symbol not in app_state.prices:
        raise HTTPException(status_code=404, detail="Unknown stock symbol")

    event = {
        "symbol": symbol,
        "side": request.side,
        "qty": request.qty,
        "actor": admin["sub"],
    }

    async with app_state.trade_lock:
        app_state.whale_events.append(event)

    async with db.pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO audit_log (actor_id, action, detail)
            VALUES ($1, $2, $3::jsonb)
            """,
            admin["sub"],
            "WHALE_INJECTION",
            json.dumps({
                "symbol": symbol,
                "side": request.side,
                "qty": request.qty,
            }),
        )

    await ws_manager.broadcast({
        "type": "WHALE_INJECTED",
        "symbol": symbol,
        "side": request.side,
        "qty": request.qty,
    })

    return {
        "success": True,
        "message": "Synthetic whale activity registered",
        "event": event,
    }
@router.post("/price-override", dependencies=[Depends(require_m7_admin)])
async def override_price(
    request: PriceOverrideRequest,
    admin=Depends(require_m7_admin),
):
    symbol = request.symbol.strip().upper()

    if symbol not in app_state.prices:
        raise HTTPException(status_code=404, detail="Unknown stock symbol")

    async with app_state.trade_lock:
        app_state.prices[symbol] = round(request.price, 2)

    async with db.pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO audit_log (actor_id, action, detail)
            VALUES ($1, $2, $3::jsonb)
            """,
            admin["sub"],
            "PRICE_OVERRIDE",
            json.dumps({"symbol": symbol, "price": app_state.prices[symbol]}),
        )

    await ws_manager.broadcast({
        "type": "PRICE_UPDATE",
        "prices": {symbol: app_state.prices[symbol]},
    })

    return {
        "success": True,
        "symbol": symbol,
        "price": app_state.prices[symbol],
    }
@router.post("/jitter", dependencies=[Depends(require_m7_admin)])
async def toggle_jitter(request: JitterRequest, admin=Depends(require_m7_admin)):
    app_state.jitter_enabled = request.enabled

    async with db.pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO audit_log (actor_id, action, detail)
            VALUES ($1, $2, $3::jsonb)
            """,
            admin["sub"],
            "JITTER_TOGGLE",
            json.dumps({"enabled": request.enabled}),
        )

    await ws_manager.broadcast({
        "type": "MARKET_STATUS",
        "jitter_enabled": app_state.jitter_enabled,
    })

    return {
        "success": True,
        "jitter_enabled": app_state.jitter_enabled,
    }
@router.post("/alert", dependencies=[Depends(require_m7_admin)])
@router.post("/alerts", dependencies=[Depends(require_m7_admin)])
async def create_admin_alert(
    request: AdminAlertRequest,
    admin=Depends(require_m7_admin),
):
    message = request.message.strip()

    if not message:
        raise HTTPException(
            status_code=422,
            detail="Alert message cannot be empty",
        )

    async with db.pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                """
                INSERT INTO audit_log (actor_id, action, detail)
                VALUES ($1, $2, $3::jsonb)
                """,
                admin["sub"],
                "ADMIN_ALERT",
                json.dumps({
                    "message": message,
                    "severity": request.severity,
                }),
            )

    await ws_manager.broadcast({
        "type": "ALERT",
        "message": message,
        "severity": request.severity,
    })

    return {
        "success": True,
        "message": message,
        "severity": request.severity,
        "notification_status": "broadcast_sent",
    }

@router.post("/pause", dependencies=[Depends(require_m7_admin)])
async def pause_market(admin=Depends(require_m7_admin)):
    app_state.market_open = False

    async with db.pool.acquire() as conn:
        await conn.execute(
            "UPDATE market_settings SET is_market_open=FALSE WHERE id=1"
        )
        await conn.execute(
            """
            INSERT INTO audit_log (actor_id, action, detail)
            VALUES ($1, $2, $3::jsonb)
            """,
            admin["sub"],
            "MARKET_PAUSED",
            json.dumps({"market_open": False}),
        )

    await ws_manager.broadcast({
        "type": "MARKET_STATUS",
        "open": False,
    })

    return {"success": True, "paused": True}


@router.post("/resume", dependencies=[Depends(require_m7_admin)])
async def resume_market(admin=Depends(require_m7_admin)):
    app_state.market_open = True

    async with db.pool.acquire() as conn:
        await conn.execute(
            "UPDATE market_settings SET is_market_open=TRUE WHERE id=1"
        )
        await conn.execute(
            """
            INSERT INTO audit_log (actor_id, action, detail)
            VALUES ($1, $2, $3::jsonb)
            """,
            admin["sub"],
            "MARKET_RESUMED",
            json.dumps({"market_open": True}),
        )

    await ws_manager.broadcast({
        "type": "MARKET_STATUS",
        "open": True,
    })

    return {"success": True, "paused": False}

class EraTriggerRequest(BaseModel):
    era_id: str = Field(min_length=1)


@router.post("/era", dependencies=[Depends(require_m7_admin)])
async def trigger_era(request: EraTriggerRequest, admin=Depends(require_m7_admin)):
    async with db.pool.acquire() as conn:
        await scenarios.execute_era(
            conn,
            request.era_id,
            admin["sub"],
            db.pool,
        )

        await conn.execute(
            """
            INSERT INTO audit_log (actor_id, action, detail)
            VALUES ($1, $2, $3::jsonb)
            """,
            admin["sub"],
            "ERA_TRIGGERED",
            json.dumps({"era_id": request.era_id}),
        )

    return {
        "success": True,
        "era_id": request.era_id,
    }
"""Atomic dealer execution and portfolio accounting."""
from collections import deque
import time
import hashlib
import json
...
from asyncpg.exceptions import UniqueViolationError
from fastapi import HTTPException
from ..state import app_state
from ..core.config import settings

# Single-process guards (mandatory uvicorn --workers 1)
_in_flight: set[tuple[str, str]] = set()
_idempotency_store: dict[tuple[str, str], dict] = {}
_user_order_timestamps: dict[str, deque[float]] = {}
_MAX_ORDERS_PER_SEC = 2


def net_worth(cash, collateral, longs, shorts) -> float:
    return float(cash) + sum(q * p for q, p in longs) + float(collateral) - sum(q * p for q, p in shorts)


def check_squeeze(entry_price: float, current_price: float) -> bool:
    return current_price >= settings.short_squeeze_mult * entry_price


async def _position(conn, user_id, company_id, side):
    return await conn.fetchrow("SELECT * FROM holdings WHERE user_id=$1 AND company_id=$2 AND side=$3 FOR UPDATE", user_id, company_id, side)


async def _portfolio_value(conn, user_id):
    wallet = await conn.fetchrow("SELECT * FROM wallets WHERE user_id=$1", user_id)
    rows = await conn.fetch("SELECT h.side,h.quantity,h.avg_entry_price,c.symbol FROM holdings h JOIN companies c ON c.id=h.company_id WHERE h.user_id=$1", user_id)
    longs, shorts = [], []
    for r in rows:
        price = app_state.prices.get(r["symbol"], 0)
        (longs if r["side"] == "LONG" else shorts).append((r["quantity"], price))
    return wallet, net_worth(wallet["balance"], wallet["collateral_locked"], longs, shorts)


async def place_order(conn, user_id: str, company_id: str, action: str, qty: int, client_order_id: str | None = None, request_hash: str | None = None) -> dict:
    if not app_state.market_open:
        raise HTTPException(423, "Market is paused")
    if qty <= 0:
        raise HTTPException(422, "Quantity must be greater than zero")
    symbol = app_state.symbol_by_company.get(str(company_id))
    if symbol is None:
        raise HTTPException(404, "Company not found")
    price = round(float(app_state.prices[symbol]), 2)
    async with app_state.trade_lock:
        async with conn.transaction():
            wallet = await conn.fetchrow("SELECT * FROM wallets WHERE user_id=$1 FOR UPDATE", user_id)
            if client_order_id is not None:
                existing = await conn.fetchrow(
                    "SELECT request_hash, response FROM transactions WHERE user_id=$1 AND client_order_id=$2",
                    user_id, client_order_id,
                )
                if existing is not None:
                    if existing["request_hash"] != request_hash:
                        raise HTTPException(409, "ORDER_PAYLOAD_MISMATCH")
                    if existing["response"] is not None:
                        cached = dict(existing["response"])
                        cached["replayed"] = True
                        return cached
            if not wallet:
                raise HTTPException(409, "Wallet has not been created")
            long_pos = await _position(conn, user_id, company_id, "LONG")
            short_pos = await _position(conn, user_id, company_id, "SHORT")
            total_symbol_qty = (long_pos["quantity"] if long_pos else 0) + (short_pos["quantity"] if short_pos else 0)
            realized = 0.0
            amount = round(qty * price, 2)

            if action in ("BUY", "SHORT") and total_symbol_qty + qty > settings.max_shares_per_user:
                raise HTTPException(422, f"Maximum {settings.max_shares_per_user} shares per company")
            if action == "BUY":
                if short_pos:
                    raise HTTPException(422, "Cover the short position before opening a long position")
                if wallet["balance"] < amount:
                    raise HTTPException(422, "Insufficient free cash")
                _, worth = await _portfolio_value(conn, user_id)
                current_value = (long_pos["quantity"] * price if long_pos else 0) + amount
                if worth <= 0 or current_value > worth * settings.max_concentration_pct:
                    raise HTTPException(422, "Order exceeds the 35% single-stock concentration limit")
                if long_pos:
                    total_qty = long_pos["quantity"] + qty
                    avg = (long_pos["quantity"] * float(long_pos["avg_entry_price"]) + amount) / total_qty
                    await conn.execute("UPDATE holdings SET quantity=$1,avg_entry_price=$2,updated_at=NOW() WHERE id=$3", total_qty, avg, long_pos["id"])
                else:
                    await conn.execute("INSERT INTO holdings(user_id,company_id,side,quantity,avg_entry_price) VALUES($1,$2,'LONG',$3,$4)", user_id, company_id, qty, price)
                await conn.execute("UPDATE wallets SET balance=balance-$1,updated_at=NOW() WHERE user_id=$2", amount, user_id)
            elif action == "SELL":
                if not long_pos or long_pos["quantity"] < qty:
                    raise HTTPException(422, "Not enough shares to sell")
                realized = round(qty * (price - float(long_pos["avg_entry_price"])), 2)
                if long_pos["quantity"] == qty:
                    await conn.execute("DELETE FROM holdings WHERE id=$1", long_pos["id"])
                else:
                    await conn.execute("UPDATE holdings SET quantity=quantity-$1,updated_at=NOW() WHERE id=$2", qty, long_pos["id"])
                await conn.execute("UPDATE wallets SET balance=balance+$1,updated_at=NOW() WHERE user_id=$2", amount, user_id)
            elif action == "SHORT":
                if long_pos:
                    raise HTTPException(422, "Sell the long position before opening a short position")
                if wallet["balance"] < amount:
                    raise HTTPException(422, "Insufficient free cash for 100% short collateral")
                _, worth = await _portfolio_value(conn, user_id)
                current_value = (short_pos["quantity"] * price if short_pos else 0) + amount
                if worth <= 0 or current_value > worth * settings.max_concentration_pct:
                    raise HTTPException(422, "Order exceeds the 35% single-stock concentration limit")
                if short_pos:
                    total_qty = short_pos["quantity"] + qty
                    avg = (short_pos["quantity"] * float(short_pos["avg_entry_price"]) + amount) / total_qty
                    await conn.execute("UPDATE holdings SET quantity=$1,avg_entry_price=$2,updated_at=NOW() WHERE id=$3", total_qty, avg, short_pos["id"])
                else:
                    await conn.execute("INSERT INTO holdings(user_id,company_id,side,quantity,avg_entry_price) VALUES($1,$2,'SHORT',$3,$4)", user_id, company_id, qty, price)
                # Reserve the trader's 100% margin and hold the short-sale proceeds.
                await conn.execute("UPDATE wallets SET balance=balance-$1,collateral_locked=collateral_locked+$2,updated_at=NOW() WHERE user_id=$3", amount, amount * 2, user_id)
            elif action == "COVER":
                if not short_pos or short_pos["quantity"] < qty:
                    raise HTTPException(422, "Not enough short shares to cover")
                entry = float(short_pos["avg_entry_price"])
                released = round(qty * entry * 2, 2)
                realized = round(qty * (entry - price), 2)
                payout = max(0.0, round(released - amount, 2))
                if short_pos["quantity"] == qty:
                    await conn.execute("DELETE FROM holdings WHERE id=$1", short_pos["id"])
                else:
                    await conn.execute("UPDATE holdings SET quantity=quantity-$1,updated_at=NOW() WHERE id=$2", qty, short_pos["id"])
                await conn.execute("UPDATE wallets SET balance=balance+$1,collateral_locked=collateral_locked-$2,updated_at=NOW() WHERE user_id=$3", payout, released, user_id)
            else:
                raise HTTPException(422, "Invalid order action")

            wallet_snapshot = await _wallet_snapshot(conn, user_id)
            pos_side = "LONG" if action in ("BUY", "SELL") else "SHORT"
            pos_row = await conn.fetchrow(
                "SELECT quantity, avg_entry_price FROM holdings WHERE user_id=$1 AND company_id=$2 AND side=$3",
                user_id, company_id, pos_side,
            )
            holding = None
            if pos_row:
                h_qty = int(pos_row["quantity"])
                entry = float(pos_row["avg_entry_price"])
                upnl = round(h_qty * (price - entry if pos_side == "LONG" else entry - price), 2)
                upnl_pct = round((upnl / (h_qty * entry)) * 100, 2) if entry > 0 else 0.0
                holding = {
                    "symbol": symbol,
                    "type": pos_side,
                    "qty": h_qty,
                    "avg_entry_price": entry,
                    "market_price": price,
                    "unrealized_pnl": upnl,
                    "unrealized_pnl_pct": upnl_pct,
                }
            result = {
                "order_id": str(uuid.uuid4()),
                "client_order_id": str(client_order_id) if client_order_id is not None else None,
                "status": "FILLED",
                "replayed": False,
                "symbol": symbol,
                "action": action,
                "qty": qty,
                "exec_price": price,
                "impact_pct": 0.0,
                "ts": int(time.time() * 1000),
                "wallet": wallet_snapshot,
                "holding": holding,
                "realized_pnl": realized,
                "total": amount,
            }
            await conn.execute(
                "INSERT INTO transactions(user_id,company_id,side,quantity,price,realized_pnl,client_order_id,request_hash,response) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb)",
                user_id, company_id, action, qty, price, realized, client_order_id, request_hash, json.dumps(result),
            )
    return result


async def forced_cover_scan(pool):
    """Close shorts when price reaches 1.8x entry; run after price changes."""
    async with app_state.trade_lock:
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT h.*,c.symbol FROM holdings h JOIN companies c ON c.id=h.company_id WHERE h.side='SHORT'")
            for row in rows:
                price = app_state.prices.get(row["symbol"])
                if price is None or not check_squeeze(float(row["avg_entry_price"]), price):
                    continue
                async with conn.transaction():
                    wallet = await conn.fetchrow("SELECT * FROM wallets WHERE user_id=$1 FOR UPDATE", row["user_id"])
                    qty = row["quantity"]
                    released = round(qty * float(row["avg_entry_price"]) * 2, 2)
                    pnl = round(qty * (float(row["avg_entry_price"]) - price), 2)
                    payout = max(0.0, round(released - qty * price, 2))
                    await conn.execute("DELETE FROM holdings WHERE id=$1", row["id"])
                    await conn.execute("UPDATE wallets SET balance=balance+$1,collateral_locked=collateral_locked-$2,updated_at=NOW() WHERE user_id=$3", payout, released, row["user_id"])
                    await conn.execute("INSERT INTO transactions(user_id,company_id,side,quantity,price,realized_pnl,forced) VALUES($1,$2,'COVER',$3,$4,$5,TRUE)", row["user_id"], row["company_id"], qty, price, pnl)


def _company_id_by_symbol(symbol: str) -> str:
    for cid, sym in app_state.symbol_by_company.items():
        if sym == symbol:
            return cid
    raise HTTPException(404, f"Unknown symbol: {symbol}")


def _enforce_rate_limit(user_id: str) -> None:
    """Allow at most 2 orders/s per user_id."""
    now = time.monotonic()
    uid = str(user_id)
    window = _user_order_timestamps.setdefault(uid, deque())
    while window and now - window[0] >= 1.0:
        window.popleft()
    if len(window) >= _MAX_ORDERS_PER_SEC:
        retry_after_ms = max(1, int((1.0 - (now - window[0])) * 1000))
        raise HTTPException(
            status_code=429,
            detail="RATE_LIMITED",
            headers={"Retry-After": str(max(1, (retry_after_ms + 999) // 1000))},
        )
    window.append(now)


async def preview_order(conn, user_id: str, symbol: str, action: str, qty: int) -> dict:
    """Return SlipPreview without mutating DB or RAM state."""
    if qty <= 0:
        raise HTTPException(422, "Quantity must be greater than zero")
    if symbol not in app_state.prices:
        raise HTTPException(404, f"Unknown symbol: {symbol}")
    price = round(float(app_state.prices[symbol]), 2)
    wallet = await conn.fetchrow("SELECT balance FROM wallets WHERE user_id=$1", user_id)
    if not wallet:
        raise HTTPException(409, "Wallet has not been created")
    required_margin = round(qty * price, 2) if action in ("BUY", "SHORT") else 0.0
    return {
        "est_exec_price": price,
        "impact_pct": 0.0,
        "required_margin": required_margin,
        "buying_power": round(float(wallet["balance"]), 2),
    }


async def _wallet_snapshot(conn, user_id) -> dict:
    """Compute server-authoritative wallet snapshot including total unrealized P&L."""
    wallet_row = await conn.fetchrow("SELECT * FROM wallets WHERE user_id=$1", user_id)
    rows = await conn.fetch(
        "SELECT h.side,h.quantity,h.avg_entry_price,c.symbol "
        "FROM holdings h JOIN companies c ON c.id=h.company_id WHERE h.user_id=$1",
        user_id,
    )
    longs, shorts = [], []
    unrealized = 0.0
    for r in rows:
        price = float(app_state.prices.get(r["symbol"], float(r["avg_entry_price"])))
        qty = int(r["quantity"])
        entry = float(r["avg_entry_price"])
        if r["side"] == "LONG":
            longs.append((qty, price))
            unrealized += qty * (price - entry)
        else:
            shorts.append((qty, price))
            unrealized += qty * (entry - price)
    cash = round(float(wallet_row["balance"]), 2)
    locked = round(float(wallet_row["collateral_locked"]), 2)
    worth = round(net_worth(cash, locked, longs, shorts), 2)
    return {
        "cash": cash,
        "locked_collateral": locked,
        "unrealized_pnl": round(unrealized, 2),
        "net_worth": worth,
        "buying_power": cash,
    }


async def place_order_v1(conn, user_id: str, client_order_id: str, symbol: str, action: str, qty: int) -> dict:
    """Gate, idempotency, atomic execution and fresh wallet snapshot for POST /api/v1/orders."""
    profile = await conn.fetchrow("SELECT status FROM profiles WHERE id=$1", user_id)
    if profile is not None and profile["status"] != "ACTIVE":
        raise HTTPException(403, "USER_FROZEN")

    if not app_state.market_open:
        raise HTTPException(503, "Market Temporarily Paused")

    uid = str(user_id)
    cid = str(client_order_id)

    request_hash = hashlib.sha256(
        json.dumps({"symbol": symbol, "action": action, "qty": qty}, sort_keys=True).encode()
    ).hexdigest()

    existing = None  # idempotency is checked after wallet lock in place_order
    key = (uid, cid)

    if key in _in_flight:
        raise HTTPException(409, "ORDER_IN_PROGRESS")
    if key in _idempotency_store:
        cached = dict(_idempotency_store[key])
        cached["replayed"] = True
        return cached

    _enforce_rate_limit(uid)

    _in_flight.add(key)
    try:
        company_id = _company_id_by_symbol(symbol)
        try:
            fill = await place_order(conn, user_id, company_id, action, qty, client_order_id=cid, request_hash=request_hash)
        except UniqueViolationError:
            existing = await conn.fetchrow(
                "SELECT request_hash, response FROM transactions WHERE user_id=$1 AND client_order_id=$2",
                user_id, cid,
            )
            if existing is None or existing["request_hash"] != request_hash:
                raise HTTPException(409, "ORDER_PAYLOAD_MISMATCH")
            if existing["response"] is not None:
                cached = dict(existing["response"])
                cached["replayed"] = True
                return cached
            raise HTTPException(409, "ORDER_IN_PROGRESS")
        _idempotency_store[key] = result
        return result
    finally:
        _in_flight.discard(key)

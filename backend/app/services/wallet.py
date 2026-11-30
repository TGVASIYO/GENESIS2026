
"""M3 WalletService.

Handles admin wallet operations using atomic database transactions.
"""

import json

from fastapi import HTTPException

from ..state import app_state
from .trading import _wallet_snapshot


async def _find_participant(conn, reg_no: str):
    """Find a participant using their registration number."""
    user = await conn.fetchrow(
        """
        SELECT id, status
        FROM profiles
        WHERE reg_number = $1 AND role = 'PARTICIPANT'
        FOR UPDATE
        """,
        reg_no,
    )

    if not user:
        raise HTTPException(status_code=404, detail="Participant not found")

    return user


async def _write_audit(conn, admin_id, action: str, details: dict):
    """Write an audit entry inside the current transaction."""
    await conn.execute(
        """
        INSERT INTO audit_log (actor_id, action, detail)
        VALUES ($1, $2, $3::jsonb)
        """,
        admin_id,
        action,
        json.dumps(details),
    )


async def top_up(conn, admin_id, reg_no: str, amount: float):
    """Add virtual cash to a participant's wallet."""
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Amount must be positive")

    async with app_state.trade_lock:
        async with conn.transaction():
            user = await _find_participant(conn, reg_no)

            if user["status"] != "ACTIVE":
                raise HTTPException(
                    status_code=409,
                    detail="Participant is not active",
                )

            wallet = await conn.fetchrow(
                "SELECT user_id FROM wallets WHERE user_id = $1 FOR UPDATE",
                user["id"],
            )

            if not wallet:
                raise HTTPException(status_code=404, detail="Wallet not found")

            await conn.execute(
                """
                UPDATE wallets
                SET balance = balance + $1,
                    total_credited = total_credited + $1,
                    updated_at = NOW()
                WHERE user_id = $2
                """,
                amount,
                user["id"],
            )

            await _write_audit(
                conn,
                admin_id,
                "CASH_TOPUP",
                {"reg_no": reg_no, "amount": amount},
            )

            snapshot = await _wallet_snapshot(conn, user["id"])

    return {
        "reg_no": reg_no,
        "amount": amount,
        "wallet": snapshot,
    }


async def correct_balance(
    conn,
    admin_id,
    reg_no: str,
    reason: str,
    new_cash: float | None = None,
    delta: float | None = None,
):
    """Correct a participant's available cash balance."""
    if (new_cash is None) == (delta is None):
        raise HTTPException(
            status_code=422,
            detail="Provide exactly one of new_cash or delta",
        )

    if not reason.strip():
        raise HTTPException(status_code=422, detail="Reason is required")

    async with app_state.trade_lock:
        async with conn.transaction():
            user = await _find_participant(conn, reg_no)

            wallet = await conn.fetchrow(
                "SELECT balance FROM wallets WHERE user_id = $1 FOR UPDATE",
                user["id"],
            )

            if not wallet:
                raise HTTPException(status_code=404, detail="Wallet not found")

            old_cash = float(wallet["balance"])
            updated_cash = (
                float(new_cash)
                if new_cash is not None
                else old_cash + float(delta)
            )

            if updated_cash < 0:
                raise HTTPException(
                    status_code=422,
                    detail="Cash balance cannot be negative",
                )

            await conn.execute(
                """
                UPDATE wallets
                SET balance = $1, updated_at = NOW()
                WHERE user_id = $2
                """,
                updated_cash,
                user["id"],
            )

            await _write_audit(
                conn,
                admin_id,
                "BALANCE_CORRECTION",
                {
                    "reg_no": reg_no,
                    "old_cash": old_cash,
                    "new_cash": updated_cash,
                    "reason": reason,
                },
            )

            snapshot = await _wallet_snapshot(conn, user["id"])

    return {
        "reg_no": reg_no,
        "old_cash": old_cash,
        "new_cash": updated_cash,
        "wallet": snapshot,
    }


async def set_frozen(conn, admin_id, reg_no: str, frozen: bool):
    """Freeze or unfreeze an active/suspended participant."""
    async with app_state.trade_lock:
        async with conn.transaction():
            user = await _find_participant(conn, reg_no)

            current_status = user["status"]

            if frozen:
                if current_status != "ACTIVE":
                    raise HTTPException(
                        status_code=409,
                        detail="Only active participants can be frozen",
                    )
                new_status = "SUSPENDED"
            else:
                if current_status != "SUSPENDED":
                    raise HTTPException(
                        status_code=409,
                        detail="Participant is not frozen",
                    )
                new_status = "ACTIVE"

            await conn.execute(
                "UPDATE profiles SET status = $1 WHERE id = $2",
                new_status,
                user["id"],
            )

            await _write_audit(
                conn,
                admin_id,
                "USER_FROZEN" if frozen else "USER_UNFROZEN",
                {"reg_no": reg_no, "frozen": frozen},
            )

            snapshot = await _wallet_snapshot(conn, user["id"])

    return {
        "reg_no": reg_no,
        "is_frozen": frozen,
        "wallet": snapshot,
    }

class WalletService:
    """Public M3 wallet interface for other backend modules."""

    @staticmethod
    async def top_up(conn, admin_id, reg_no: str, amount: float):
        return await top_up(conn, admin_id, reg_no, amount)

    @staticmethod
    async def correct_balance(
        conn,
        admin_id,
        reg_no: str,
        reason: str,
        new_cash: float | None = None,
        delta: float | None = None,
    ):
        return await correct_balance(
            conn,
            admin_id,
            reg_no,
            reason,
            new_cash=new_cash,
            delta=delta,
        )

    @staticmethod
    async def set_frozen(conn, admin_id, reg_no: str, frozen: bool):
        return await set_frozen(conn, admin_id, reg_no, frozen)

    @staticmethod
    async def snapshot(conn, user_id):
        return await _wallet_snapshot(conn, user_id)

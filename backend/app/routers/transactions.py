
"""M3 paginated transaction history."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from ..core import db
from ..core.security import require_participant

router = APIRouter(prefix="/api/v1", tags=["M3 Wallet"])


@router.get("/transactions")
async def get_transactions(
    limit: int = Query(default=50, ge=1, le=100),
    before: UUID | None = None,
    user=Depends(require_participant),
):
    async with db.pool.acquire() as conn:

        if before is not None:
            cursor = await conn.fetchrow(
                """
                SELECT created_at, id
                FROM transactions
                WHERE id = $1 AND user_id = $2
                """,
                before,
                user["sub"],
            )

            if not cursor:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid transaction cursor",
                )

            rows = await conn.fetch(
                """
                SELECT
                    t.id,
                    t.side,
                    t.quantity,
                    t.price,
                    t.realized_pnl,
                    t.forced,
                    t.created_at,
                    c.symbol
                FROM transactions t
                JOIN companies c ON c.id = t.company_id
                WHERE t.user_id = $1
                  AND (t.created_at, t.id) < ($2, $3)
                ORDER BY t.created_at DESC, t.id DESC
                LIMIT $4
                """,
                user["sub"],
                cursor["created_at"],
                cursor["id"],
                limit,
            )
        else:
            rows = await conn.fetch(
                """
                SELECT
                    t.id,
                    t.side,
                    t.quantity,
                    t.price,
                    t.realized_pnl,
                    t.forced,
                    t.created_at,
                    c.symbol
                FROM transactions t
                JOIN companies c ON c.id = t.company_id
                WHERE t.user_id = $1
                ORDER BY t.created_at DESC, t.id DESC
                LIMIT $2
                """,
                user["sub"],
                limit,
            )

    return [dict(row) for row in rows]

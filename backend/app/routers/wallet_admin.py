
"""M3 admin wallet routes."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..core import db
from ..core.security import require_admin
from ..schemas.admin import TopUpRequest, UserFreezeRequest
from ..services import wallet


router = APIRouter(
    prefix="/api/v1/admin",
    tags=["M3 Wallet Admin"],
    dependencies=[Depends(require_admin)],
)


class BalanceCorrectionRequest(BaseModel):
    reg_no: str
    reason: str
    new_cash: float | None = None
    delta: float | None = None


@router.post("/topup")
async def admin_topup(
    request: TopUpRequest,
    admin: dict = Depends(require_admin),
):
    async with db.pool.acquire() as conn:
        return await wallet.top_up(
            conn,
            admin["sub"],
            request.reg_no,
            request.amount,
        )


@router.post("/users/balance")
async def admin_balance_correction(
    request: BalanceCorrectionRequest,
    admin: dict = Depends(require_admin),
):
    async with db.pool.acquire() as conn:
        return await wallet.correct_balance(
            conn,
            admin["sub"],
            request.reg_no,
            request.reason,
            new_cash=request.new_cash,
            delta=request.delta,
        )


@router.post("/users/freeze")
async def admin_freeze_user(
    request: UserFreezeRequest,
    admin: dict = Depends(require_admin),
):
    async with db.pool.acquire() as conn:
        return await wallet.set_frozen(
            conn,
            admin["sub"],
            request.reg_no,
            request.frozen,
        )

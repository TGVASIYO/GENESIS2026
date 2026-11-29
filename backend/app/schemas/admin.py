"""Stage 2 admin request-body schemas.

The canonical admin API prefix is `/api/v1/admin`, but no endpoints are created
or modified here. No X-Admin-Secret validation, JWT authorization, admin
runtime behavior, or users/balance schema is implemented.
"""

from typing import Literal

from pydantic import BaseModel

from .common import Money, Sym

__all__ = [
    "AdminAlertRequest",
    "EraRequest",
    "JitterRequest",
    "PriceOverrideRequest",
    "TopUpRequest",
    "TradingPauseRequest",
    "TradingResumeRequest",
    "UserFreezeRequest",
    "WhaleRequest",
]


class TopUpRequest(BaseModel):
    reg_no: str
    amount: Money


class TradingPauseRequest(BaseModel):
    message: str | None = None


class TradingResumeRequest(BaseModel):
    message: str | None = None


class JitterRequest(BaseModel):
    enabled: bool


class EraRequest(BaseModel):
    era_id: str


class PriceOverrideRequest(BaseModel):
    symbol: Sym
    price: Money


class WhaleRequest(BaseModel):
    symbol: Sym
    side: Literal["BUY", "SELL"]
    qty: float  # JSON number; no additional validation specified


class UserFreezeRequest(BaseModel):
    reg_no: str
    frozen: bool


class AdminAlertRequest(BaseModel):
    message: str
    severity: Literal["info", "warn", "critical"]

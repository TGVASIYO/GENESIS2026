"""Order contracts from Section 8.2."""

from typing import Literal

from pydantic import BaseModel, Field

from .account import Holding, Wallet
from .common import Action, ClientOrderId, Money, Ms, Sym

__all__ = ["OrderRequest", "OrderResult", "SlipPreview"]


class OrderRequest(BaseModel):
    client_order_id: ClientOrderId
    symbol: Sym
    action: Action
    qty: int = Field(gt=0)  # positive integer, explicitly specified


class OrderResult(BaseModel):
    order_id: str
    client_order_id: ClientOrderId
    status: Literal["FILLED"]
    replayed: bool
    symbol: Sym
    action: Action
    qty: float  # number; no integer validation specified
    exec_price: Money
    impact_pct: float
    ts: Ms
    wallet: Wallet
    holding: Holding | None


class SlipPreview(BaseModel):
    est_exec_price: Money
    impact_pct: float
    required_margin: Money
    buying_power: Money

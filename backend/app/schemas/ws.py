"""Stage 2 WebSocket payload schemas.

Event names preserve exact wire casing. `tick` reuses TickFrame and `ALERT`
reuses Alert directly. No discriminated union is defined because not every
payload carries a `type` field. Unknown-event ignoring, ping intervals, tick
cadence, and connection behavior are runtime concerns, not validators here.
"""

from typing import Literal

from pydantic import BaseModel

from .account import Wallet
from .alerts import Alert
from .common import Money, Ms
from .market import TickFrame

__all__ = [
    "AccountUpdatePayload",
    "Alert",
    "CashTopUpPayload",
    "EraShockPayload",
    "MarketStatusPayload",
    "PingPayload",
    "PongPayload",
    "TickFrame",
]


class PingPayload(BaseModel):
    type: Literal["ping"]


class PongPayload(BaseModel):
    type: Literal["pong"]


class CashTopUpPayload(BaseModel):
    type: Literal["CASH_TOPUP"]
    amount: Money
    wallet: Wallet


class MarketStatusPayload(BaseModel):
    type: Literal["MARKET_STATUS"]
    paused: bool
    message: str | None = None


class EraShockPayload(BaseModel):
    type: Literal["ERA_SHOCK"]
    era_id: str
    name: str
    headline: str
    ts: Ms


class AccountUpdatePayload(BaseModel):
    type: Literal["ACCOUNT_UPDATE"]
    wallet: Wallet
    is_frozen: bool

"""BootstrapResponse contract from Section 8.2."""

from pydantic import BaseModel

from .account import Holding, Wallet
from .alerts import Alert
from .common import Ms, Sym, TF
from .market import Candle, TickFrame

__all__ = ["BootstrapResponse", "BootstrapUser"]


class BootstrapUser(BaseModel):
    """Nested user object defined inline by Section 8.2."""

    user_id: str
    reg_no: str
    is_frozen: bool


class BootstrapResponse(BaseModel):
    server_time: Ms
    user: BootstrapUser
    wallet: Wallet
    holdings: list[Holding]
    tick: TickFrame
    candles: dict[Sym, dict[TF, list[Candle]]]
    news: list[Alert]

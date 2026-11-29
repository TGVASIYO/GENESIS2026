"""Market data contracts from Section 8.2.

Cadence is a WebSocket runtime requirement, not a model field or validator.
"""

from typing import Literal

from pydantic import BaseModel

from .common import EpochSeconds, Money, Ms, Sym

__all__ = ["Candle", "StockTick", "TickFrame"]


class Candle(BaseModel):
    t: EpochSeconds  # epoch seconds, bar open
    o: Money
    h: Money
    l: Money
    c: Money
    v: float


class StockTick(BaseModel):
    p: Money
    chg_pct: float
    vol: float
    buy_vol_30s: float
    sell_vol_30s: float
    impact_pct: float


class TickFrame(BaseModel):
    type: Literal["tick"]
    seq: int
    ts: Ms  # UTC epoch milliseconds
    paused: bool
    stocks: dict[Sym, StockTick]

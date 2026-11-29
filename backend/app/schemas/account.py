"""Wallet and Holding contracts from Section 8.2."""

from pydantic import BaseModel

from .common import Money, Side, Sym

__all__ = ["Holding", "Wallet"]


class Wallet(BaseModel):
    cash: Money
    locked_collateral: Money
    unrealized_pnl: Money
    net_worth: Money
    buying_power: Money


class Holding(BaseModel):
    symbol: Sym
    type: Side
    qty: float
    avg_entry_price: Money
    market_price: Money
    unrealized_pnl: Money
    unrealized_pnl_pct: float

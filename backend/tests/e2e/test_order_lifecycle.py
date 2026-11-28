import asyncio
from contextlib import asynccontextmanager
import uuid

from app.services import trading
from app.services.trading import place_order_v1
from app.state import app_state


class FakeStatefulConn:
    """In-memory PostgreSQL transaction fake verifying wallet + holding invariants across actions."""

    def __init__(self, user_id: str, cash: float = 25000.0):
        self.user_id = user_id
        self.wallet = {"balance": cash, "collateral_locked": 0.0}
        self.holdings: dict[tuple[str, str], dict] = {}
        self.transactions: list[dict] = []

    @asynccontextmanager
    async def transaction(self):
        yield

    async def fetchrow(self, query, *args):
        if "FROM profiles" in query:
            return {"status": "ACTIVE"}
        if "FROM wallets" in query:
            return dict(self.wallet)
        if "FROM holdings" in query and "side=$3" in query:
            pos = self.holdings.get((args[1], args[2]))
            return dict(pos) if pos else None
        return None

    async def fetch(self, query, *args):
        rows = []
        for (company_id, side), pos in self.holdings.items():
            sym = app_state.symbol_by_company[company_id]
            rows.append({
                "side": side,
                "quantity": pos["quantity"],
                "avg_entry_price": pos["avg_entry_price"],
                "symbol": sym,
            })
        return rows

    async def execute(self, query, *args):
        if "INSERT INTO holdings" in query:
            _, company_id, qty, price = args
            side = "LONG" if "'LONG'" in query else "SHORT"
            self.holdings[(company_id, side)] = {
                "id": f"{company_id}:{side}",
                "quantity": qty,
                "avg_entry_price": price,
            }
        elif "UPDATE holdings SET quantity=$1,avg_entry_price=$2" in query:
            qty, avg, hid = args
            cid, side = hid.split(":")
            self.holdings[(cid, side)]["quantity"] = qty
            self.holdings[(cid, side)]["avg_entry_price"] = avg
        elif "UPDATE holdings SET quantity=quantity-$1" in query:
            qty, hid = args
            cid, side = hid.split(":")
            self.holdings[(cid, side)]["quantity"] -= qty
        elif "DELETE FROM holdings" in query:
            hid = args[0]
            cid, side = hid.split(":")
            self.holdings.pop((cid, side), None)
        elif "UPDATE wallets SET balance=balance-$1,collateral_locked=collateral_locked+$2" in query:
            amt, lock, _ = args
            self.wallet["balance"] = round(self.wallet["balance"] - amt, 2)
            self.wallet["collateral_locked"] = round(self.wallet["collateral_locked"] + lock, 2)
        elif "UPDATE wallets SET balance=balance+$1,collateral_locked=collateral_locked-$2" in query:
            payout, rel, _ = args
            self.wallet["balance"] = round(self.wallet["balance"] + payout, 2)
            self.wallet["collateral_locked"] = round(self.wallet["collateral_locked"] - rel, 2)
        elif "UPDATE wallets SET balance=balance-$1" in query:
            amt, _ = args
            self.wallet["balance"] = round(self.wallet["balance"] - amt, 2)
        elif "UPDATE wallets SET balance=balance+$1" in query:
            amt, _ = args
            self.wallet["balance"] = round(self.wallet["balance"] + amt, 2)
        elif "INSERT INTO transactions" in query:
            self.transactions.append({"args": args})


def test_e2e_buy_sell_and_short_cover_accounting():
    trading._in_flight.clear()
    trading._idempotency_store.clear()
    trading._user_order_timestamps.clear()
    app_state.market_open = True
    app_state.prices["TMND"] = 100.0
    app_state.symbol_by_company["comp-1"] = "TMND"

    uid = str(uuid.uuid4())
    conn = FakeStatefulConn(uid, 25000.0)

    # 1. BUY 20 @ 100 -> cash 23000, net_worth 25000, unrealized_pnl 0
    r1 = asyncio.run(place_order_v1(conn, uid, str(uuid.uuid4()), "TMND", "BUY", 20))
    assert r1["wallet"]["cash"] == 23000.0
    assert r1["wallet"]["unrealized_pnl"] == 0.0
    assert r1["wallet"]["net_worth"] == 25000.0
    assert r1["holding"]["qty"] == 20

    # Price rises to 120 -> SELL 10 -> realized +200, remaining 10 unrealized +200 -> net_worth 25400
    app_state.prices["TMND"] = 120.0
    r2_partial = asyncio.run(place_order_v1(conn, uid, str(uuid.uuid4()), "TMND", "SELL", 10))
    assert r2_partial["wallet"]["cash"] == 24200.0
    assert r2_partial["wallet"]["unrealized_pnl"] == 200.0
    assert r2_partial["wallet"]["net_worth"] == 25400.0
    assert r2_partial["holding"]["qty"] == 10

    trading._user_order_timestamps.clear()

    # SELL remaining 10 @ 120 -> realized +200 -> cash 25400, unrealized_pnl 0
    r2 = asyncio.run(place_order_v1(conn, uid, str(uuid.uuid4()), "TMND", "SELL", 10))
    assert r2["wallet"]["cash"] == 25400.0
    assert r2["wallet"]["unrealized_pnl"] == 0.0
    assert r2["wallet"]["net_worth"] == 25400.0
    assert r2["holding"] is None

    # Clear rate limit window for next two actions in same sub-second test
    trading._user_order_timestamps.clear()

    # 2. SHORT 10 @ 120 -> cash 24200, collateral 2400, unrealized_pnl 0, net_worth 25400
    r3 = asyncio.run(place_order_v1(conn, uid, str(uuid.uuid4()), "TMND", "SHORT", 10))
    assert r3["wallet"]["cash"] == 24200.0
    assert r3["wallet"]["locked_collateral"] == 2400.0
    assert r3["wallet"]["unrealized_pnl"] == 0.0
    assert r3["wallet"]["net_worth"] == 25400.0

    # Price drops to 90 -> COVER 10 -> +300 profit -> cash 25700, collateral 0, unrealized_pnl 0
    app_state.prices["TMND"] = 90.0
    r4 = asyncio.run(place_order_v1(conn, uid, str(uuid.uuid4()), "TMND", "COVER", 10))
    assert r4["wallet"]["cash"] == 25700.0
    assert r4["wallet"]["locked_collateral"] == 0.0
    assert r4["wallet"]["unrealized_pnl"] == 0.0
    assert r4["wallet"]["net_worth"] == 25700.0
    assert len(conn.transactions) == 5

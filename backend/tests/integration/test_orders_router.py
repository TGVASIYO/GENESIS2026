from unittest.mock import AsyncMock, MagicMock
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core import db
from app.core.security import make_token
from app.services import trading
from app.state import app_state


@pytest.fixture(autouse=True)
def setup_router_env(monkeypatch):
    trading._in_flight.clear()
    trading._idempotency_store.clear()
    trading._user_order_timestamps.clear()
    prev_open = app_state.market_open
    app_state.market_open = True
    app_state.prices["TMND"] = 100.0
    app_state.symbol_by_company["comp-1"] = "TMND"

    conn = MagicMock()
    tx = MagicMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    conn.transaction.return_value = tx

    async def fetchrow(query, *args):
        if "FROM profiles" in query:
            return {"status": "ACTIVE"}
        if "FROM wallets" in query:
            return {"balance": 25000.0, "collateral_locked": 0.0}
        return None

    conn.fetchrow = AsyncMock(side_effect=fetchrow)
    conn.fetch = AsyncMock(return_value=[])
    conn.execute = AsyncMock(return_value=None)

    acq = MagicMock()
    acq.__aenter__ = AsyncMock(return_value=conn)
    acq.__aexit__ = AsyncMock(return_value=None)
    fake_pool = MagicMock()
    fake_pool.acquire.return_value = acq
    monkeypatch.setattr(db, "pool", fake_pool)

    yield
    app_state.market_open = prev_open


def test_orders_requires_participant_jwt():
    client = TestClient(app)
    payload = {"client_order_id": str(uuid.uuid4()), "symbol": "TMND", "action": "BUY", "qty": 1}

    # Unauthenticated -> 403/401 from HTTPBearer
    r_no_auth = client.post("/api/v1/orders", json=payload)
    assert r_no_auth.status_code in (401, 403)

    # Admin token rejected on participant endpoint -> 403
    admin_tok = make_token(str(uuid.uuid4()), "ADMIN")
    r_admin = client.post("/api/v1/orders", json=payload, headers={"Authorization": f"Bearer {admin_tok}"})
    assert r_admin.status_code == 403


def test_orders_and_preview_roundtrip():
    client = TestClient(app)
    tok = make_token(str(uuid.uuid4()), "PARTICIPANT")
    headers = {"Authorization": f"Bearer {tok}"}

    r_prev = client.post("/api/v1/orders/preview", json={"symbol": "TMND", "action": "BUY", "qty": 5}, headers=headers)
    assert r_prev.status_code == 200
    assert r_prev.json()["required_margin"] == 500.0

    cid = str(uuid.uuid4())
    r_order = client.post("/api/v1/orders", json={"client_order_id": cid, "symbol": "TMND", "action": "BUY", "qty": 5}, headers=headers)
    assert r_order.status_code == 200
    body = r_order.json()
    assert body["status"] == "FILLED" and body["replayed"] is False

    r_replay = client.post("/api/v1/orders", json={"client_order_id": cid, "symbol": "TMND", "action": "BUY", "qty": 5}, headers=headers)
    assert r_replay.status_code == 200
    assert r_replay.json()["replayed"] is True
    assert r_replay.json()["order_id"] == body["order_id"]


def test_orders_invalid_uuid_returns_422():
    client = TestClient(app)
    tok = make_token(str(uuid.uuid4()), "PARTICIPANT")
    r = client.post(
        "/api/v1/orders",
        json={"client_order_id": "not-a-uuid", "symbol": "TMND", "action": "BUY", "qty": 1},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert r.status_code == 422

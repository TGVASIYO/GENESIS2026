"""Focused Stage 1 model contract tests for Section 8.2 schemas.

These tests verify field names, types, and the explicitly specified validations
only. They do not assert financial behavior, rounding, omit-vs-null error
serialization, REST/WS runtime behavior, or anything from later M0 stages.
"""

from typing import get_args
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.schemas import (
    Action,
    Alert,
    ApiError,
    ApiErrorBody,
    BootstrapResponse,
    Candle,
    Holding,
    Money,
    Ms,
    OrderRequest,
    OrderResult,
    Side,
    SlipPreview,
    StockTick,
    Sym,
    TF,
    TickFrame,
    Wallet,
)


def _wallet(**overrides):
    data = {
        "cash": 25000.0,
        "locked_collateral": 0.0,
        "unrealized_pnl": 0.0,
        "net_worth": 25000.0,
        "buying_power": 25000.0,
    }
    data.update(overrides)
    return data


def _holding(**overrides):
    data = {
        "symbol": "TMND",
        "type": "LONG",
        "qty": 10,
        "avg_entry_price": 100.0,
        "market_price": 110.0,
        "unrealized_pnl": 100.0,
        "unrealized_pnl_pct": 10.0,
    }
    data.update(overrides)
    return data


def _candle(**overrides):
    data = {"t": 1_700_000_000, "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 10}
    data.update(overrides)
    return data


def _tick(**overrides):
    data = {
        "p": 100.25,
        "chg_pct": 1.5,
        "vol": 1000,
        "buy_vol_30s": 600,
        "sell_vol_30s": 400,
        "impact_pct": 0.25,
    }
    data.update(overrides)
    return data


def _tick_frame(**overrides):
    data = {
        "type": "tick",
        "seq": 7,
        "ts": 1_700_000_000_123,
        "paused": False,
        "stocks": {"TMND": _tick()},
    }
    data.update(overrides)
    return data


def test_common_primitives_match_section_8_2():
    assert Money is float
    assert Ms is int
    assert Sym is str
    assert get_args(Side) == ("LONG", "SHORT")
    assert get_args(Action) == ("BUY", "SELL", "SHORT", "COVER")
    assert get_args(TF) == ("5s", "15s", "1m")


def test_wallet_fields_and_json_number_without_rounding():
    assert set(Wallet.model_fields) == {
        "cash",
        "locked_collateral",
        "unrealized_pnl",
        "net_worth",
        "buying_power",
    }
    wallet = Wallet(**_wallet(cash=100.123))
    assert wallet.cash == 100.123
    assert wallet.model_dump(mode="json")["cash"] == 100.123


def test_holding_fields_and_number_qty_is_not_forced_to_integer():
    assert set(Holding.model_fields) == {
        "symbol",
        "type",
        "qty",
        "avg_entry_price",
        "market_price",
        "unrealized_pnl",
        "unrealized_pnl_pct",
    }
    holding = Holding(**_holding(qty=1.5))
    assert holding.qty == 1.5


def test_candle_epoch_seconds_and_money_fields():
    assert set(Candle.model_fields) == {"t", "o", "h", "l", "c", "v"}
    candle = Candle(**_candle())
    assert candle.t == 1_700_000_000
    assert candle.o == 1
    assert candle.c == 1.5


def test_stock_tick_fields():
    assert set(StockTick.model_fields) == {
        "p",
        "chg_pct",
        "vol",
        "buy_vol_30s",
        "sell_vol_30s",
        "impact_pct",
    }
    tick = StockTick(**_tick())
    assert tick.model_dump() == _tick()


def test_tick_frame_fields_and_ms_timestamp():
    assert set(TickFrame.model_fields) == {"type", "seq", "ts", "paused", "stocks"}
    frame = TickFrame(**_tick_frame())
    assert frame.type == "tick"
    assert frame.ts == 1_700_000_000_123
    assert frame.stocks["TMND"].p == 100.25
    with pytest.raises(ValidationError):
        TickFrame(**_tick_frame(type="TICK"))


def test_alert_has_no_type_field():
    assert set(Alert.model_fields) == {"id", "message", "severity", "ts"}
    alert = Alert(id="a1", message="Market paused", severity="warn", ts=1_700_000_000_456)
    assert "type" not in Alert.model_fields
    assert alert.severity == "warn"
    with pytest.raises(ValidationError):
        Alert(id="a2", message="bad", severity="error", ts=1)


def test_bootstrap_response_nested_fields():
    assert set(BootstrapResponse.model_fields) == {
        "server_time",
        "user",
        "wallet",
        "holdings",
        "tick",
        "candles",
        "news",
    }
    bootstrap = BootstrapResponse(
        server_time=1_700_000_000_999,
        user={"user_id": "u1", "reg_no": "REG1", "is_frozen": False},
        wallet=_wallet(),
        holdings=[_holding()],
        tick=_tick_frame(),
        candles={"TMND": {"5s": [_candle()]}},
        news=[Alert(id="a1", message="hello", severity="info", ts=1)],
    )
    assert bootstrap.user.reg_no == "REG1"
    assert bootstrap.wallet.cash == 25000.0
    assert bootstrap.candles["TMND"]["5s"][0].c == 1.5
    assert bootstrap.news[0].severity == "info"


def test_order_request_required_fields_uuid4_and_positive_integer_qty():
    assert set(OrderRequest.model_fields) == {
        "client_order_id",
        "symbol",
        "action",
        "qty",
    }
    cid = uuid4()
    request = OrderRequest(client_order_id=cid, symbol="TMND", action="BUY", qty=2)
    assert request.qty == 2
    assert request.model_dump(mode="json")["client_order_id"] == str(cid)
    assert OrderRequest.model_json_schema()["properties"]["client_order_id"]["format"] == "uuid"

    with pytest.raises(ValidationError):
        OrderRequest(client_order_id=cid, symbol="TMND", action="BUY", qty=0)
    with pytest.raises(ValidationError):
        OrderRequest(client_order_id=cid, symbol="TMND", action="BUY", qty=1.5)
    with pytest.raises(ValidationError):
        OrderRequest(client_order_id=UUID(int=0), symbol="TMND", action="BUY", qty=1)
    with pytest.raises(ValidationError):
        OrderRequest(client_order_id=cid, symbol="TMND", action="HOLD", qty=1)


def test_order_result_fields_nullable_holding_and_number_qty():
    assert set(OrderResult.model_fields) == {
        "order_id",
        "client_order_id",
        "status",
        "replayed",
        "symbol",
        "action",
        "qty",
        "exec_price",
        "impact_pct",
        "ts",
        "wallet",
        "holding",
    }
    result = OrderResult(
        order_id="o1",
        client_order_id=str(uuid4()),
        status="FILLED",
        replayed=False,
        symbol="TMND",
        action="BUY",
        qty=2.5,
        exec_price=100.0,
        impact_pct=0.0,
        ts=1_700_000_000_777,
        wallet=_wallet(),
        holding=_holding(qty=2.5),
    )
    assert result.qty == 2.5
    assert result.holding is not None
    with pytest.raises(ValidationError):
        OrderResult(
            order_id="o2",
            client_order_id=str(uuid4()),
            status="REJECTED",
            replayed=False,
            symbol="TMND",
            action="BUY",
            qty=1,
            exec_price=100.0,
            impact_pct=0.0,
            ts=1,
            wallet=_wallet(),
            holding=None,
        )


def test_order_result_client_order_id_uuid4_validation_and_schema():
    """OrderResult mirrors OrderRequest: UUIDv4 validated, schema format uuid."""
    cid = uuid4()

    def _result(**overrides):
        data = {
            "order_id": "o1",
            "client_order_id": cid,
            "status": "FILLED",
            "replayed": False,
            "symbol": "TMND",
            "action": "BUY",
            "qty": 2,
            "exec_price": 100.0,
            "impact_pct": 0.0,
            "ts": 1_700_000_000_777,
            "wallet": _wallet(),
            "holding": _holding(),
        }
        data.update(overrides)
        return OrderResult(**data)

    result = _result()
    assert result.client_order_id == cid
    assert result.model_dump(mode="json")["client_order_id"] == str(cid)
    assert OrderResult.model_json_schema()["properties"]["client_order_id"]["format"] == "uuid"

    with pytest.raises(ValidationError):
        _result(client_order_id="not-a-uuid")
    with pytest.raises(ValidationError):
        _result(client_order_id=UUID("00000000-0000-1000-8000-000000000000"))


def test_slip_preview_fields():
    assert set(SlipPreview.model_fields) == {
        "est_exec_price",
        "impact_pct",
        "required_margin",
        "buying_power",
    }
    preview = SlipPreview(
        est_exec_price=100.0,
        impact_pct=0.0,
        required_margin=500.0,
        buying_power=25000.0,
    )
    assert preview.required_margin == 500.0


def test_api_error_shape_and_optional_retry_after_ms():
    """Validation shape only; omit-vs-null wire behavior is UNRESOLVED.

    No serialization assertion is made: Pydantic's current default may emit
    null when the field is absent, but that is incidental, not a chosen
    contract.
    """
    assert set(ApiError.model_fields) == {"error"}
    assert set(ApiErrorBody.model_fields) == {"code", "message", "retry_after_ms"}
    assert ApiErrorBody.model_fields["retry_after_ms"].is_required() is False

    ApiError(error={"code": "RATE_LIMITED", "message": "slow down"})
    with_retry = ApiError(
        error={"code": "RATE_LIMITED", "message": "slow down", "retry_after_ms": 250}
    )
    assert with_retry.error.retry_after_ms == 250

"""Focused Stage 2 M0 contract tests.

Definitions only. These tests do not exercise endpoints, authentication,
admin runtime behavior, WebSocket runtime behavior, OpenAPI export, TypeScript
generation, drift checks, or schema registration.
"""

from typing import get_args

import pytest
from pydantic import ValidationError

from app.schemas import (
    AccountUpdatePayload,
    AdminAlertRequest,
    Alert,
    CashTopUpPayload,
    EraRequest,
    EraShockPayload,
    JitterRequest,
    LoginRequest,
    LoginResponse,
    MarketStatusPayload,
    Money,
    Ms,
    PingPayload,
    PongPayload,
    PriceOverrideRequest,
    Sym,
    TickFrame,
    TopUpRequest,
    TradingPauseRequest,
    TradingResumeRequest,
    UserFreezeRequest,
    Wallet,
    WhaleRequest,
)
from app.schemas import admin, common, ws


def _wallet():
    return {
        "cash": 100.0,
        "locked_collateral": 0.0,
        "unrealized_pnl": 0.0,
        "net_worth": 100.0,
        "buying_power": 100.0,
    }


def _schema_literal_values(model, field):
    prop = model.model_json_schema()["properties"][field]
    return prop["enum"] if "enum" in prop else [prop["const"]]


def test_login_schemas_fields_and_opaque_credential():
    assert set(LoginRequest.model_fields) == {"reg_no", "credential"}
    assert set(LoginResponse.model_fields) == {"access_token", "token_type"}
    assert LoginRequest.model_fields["reg_no"].annotation is str
    assert LoginRequest.model_fields["credential"].annotation is str
    assert LoginRequest.model_fields["credential"].metadata == []
    assert "password" not in LoginRequest.model_fields
    assert LoginRequest(reg_no="REG1", credential="opaque").credential == "opaque"

    assert get_args(LoginResponse.model_fields["token_type"].annotation) == ("bearer",)
    assert _schema_literal_values(LoginResponse, "token_type") == ["bearer"]
    assert LoginResponse(access_token="t", token_type="bearer").token_type == "bearer"


def test_admin_request_exact_field_names_and_types():
    assert set(TopUpRequest.model_fields) == {"reg_no", "amount"}
    assert set(TradingPauseRequest.model_fields) == {"message"}
    assert set(TradingResumeRequest.model_fields) == {"message"}
    assert set(JitterRequest.model_fields) == {"enabled"}
    assert set(EraRequest.model_fields) == {"era_id"}
    assert set(PriceOverrideRequest.model_fields) == {"symbol", "price"}
    assert set(WhaleRequest.model_fields) == {"symbol", "side", "qty"}
    assert set(UserFreezeRequest.model_fields) == {"reg_no", "frozen"}

    assert TopUpRequest.model_fields["reg_no"].annotation is str
    assert TopUpRequest.model_fields["amount"].annotation is Money
    assert JitterRequest.model_fields["enabled"].annotation is bool
    assert EraRequest.model_fields["era_id"].annotation is str
    assert PriceOverrideRequest.model_fields["symbol"].annotation is Sym
    assert PriceOverrideRequest.model_fields["price"].annotation is Money
    assert UserFreezeRequest.model_fields["reg_no"].annotation is str
    assert UserFreezeRequest.model_fields["frozen"].annotation is bool

    assert get_args(WhaleRequest.model_fields["side"].annotation) == ("BUY", "SELL")
    assert WhaleRequest.model_json_schema()["properties"]["side"]["enum"] == ["BUY", "SELL"]


def test_admin_alert_request_exact_fields_string_message_and_severity_values():
    assert set(AdminAlertRequest.model_fields) == {"message", "severity"}
    assert set(AdminAlertRequest.model_json_schema()["properties"]) == {"message", "severity"}

    message_field = AdminAlertRequest.model_fields["message"]
    assert message_field.annotation is str
    assert message_field.metadata == []
    assert message_field.is_required() is True

    severity_field = AdminAlertRequest.model_fields["severity"]
    assert get_args(severity_field.annotation) == ("info", "warn", "critical")
    assert severity_field.metadata == []
    assert severity_field.is_required() is True
    assert AdminAlertRequest.model_json_schema()["properties"]["severity"]["enum"] == [
        "info",
        "warn",
        "critical",
    ]

    for severity in ("info", "warn", "critical"):
        request = AdminAlertRequest(message="Market paused", severity=severity)
        assert request.message == "Market paused"
        assert request.severity == severity


@pytest.mark.parametrize("severity", ["INFO", "error", "", "warn "])
def test_admin_alert_request_rejects_other_severity_values(severity):
    with pytest.raises(ValidationError):
        AdminAlertRequest(message="Market paused", severity=severity)


def test_whale_qty_is_plain_json_number_without_invented_validation():
    assert WhaleRequest.model_fields["qty"].annotation is float
    assert WhaleRequest.model_fields["qty"].metadata == []
    assert WhaleRequest.model_json_schema()["properties"]["qty"]["type"] == "number"
    assert WhaleRequest(symbol="TMND", side="SELL", qty=1.5).qty == 1.5


def test_optional_admin_and_ws_message_fields_are_optional():
    for model in (TradingPauseRequest, TradingResumeRequest, MarketStatusPayload):
        field = model.model_fields["message"]
        assert field.is_required() is False
        assert set(get_args(field.annotation)) == {str, type(None)}

    assert TradingPauseRequest().message is None
    assert TradingResumeRequest().message is None
    assert MarketStatusPayload(type="MARKET_STATUS", paused=True).message is None
    assert TradingPauseRequest(message="halted").message == "halted"
    assert TradingResumeRequest(message=None).message is None
    assert (
        MarketStatusPayload(type="MARKET_STATUS", paused=False, message="resumed").message
        == "resumed"
    )


def test_no_users_balance_schema_was_added():
    assert not hasattr(admin, "UserBalanceRequest")
    assert not hasattr(admin, "UsersBalanceRequest")
    for name in admin.__all__:
        model = getattr(admin, name)
        assert "new_cash" not in model.model_fields
        assert "delta" not in model.model_fields


def test_ws_payload_exact_field_names_and_event_names():
    assert set(PingPayload.model_fields) == {"type"}
    assert set(PongPayload.model_fields) == {"type"}
    assert set(CashTopUpPayload.model_fields) == {"type", "amount", "wallet"}
    assert set(MarketStatusPayload.model_fields) == {"type", "paused", "message"}
    assert set(EraShockPayload.model_fields) == {
        "type",
        "era_id",
        "name",
        "headline",
        "ts",
    }
    assert set(AccountUpdatePayload.model_fields) == {"type", "wallet", "is_frozen"}

    expected_events = {
        PingPayload: "ping",
        PongPayload: "pong",
        CashTopUpPayload: "CASH_TOPUP",
        MarketStatusPayload: "MARKET_STATUS",
        EraShockPayload: "ERA_SHOCK",
        AccountUpdatePayload: "ACCOUNT_UPDATE",
    }
    for model, event in expected_events.items():
        assert get_args(model.model_fields["type"].annotation) == (event,)
        assert _schema_literal_values(model, "type") == [event]


def test_ws_reuses_stage1_models_without_duplicate_type_fields():
    assert common.Money is Money
    assert common.Sym is Sym
    assert common.Ms is Ms
    assert ws.Alert is Alert
    assert ws.TickFrame is TickFrame

    assert "type" not in Alert.model_fields
    assert "type" not in Alert.model_json_schema().get("properties", {})
    assert get_args(TickFrame.model_fields["type"].annotation) == ("tick",)
    assert not hasattr(ws, "AlertPayload")
    assert not hasattr(ws, "TickPayload")
    assert not hasattr(ws, "WebSocketEvent")

    frame = ws.TickFrame(type="tick", seq=1, ts=1, paused=False, stocks={})
    assert isinstance(frame, TickFrame)


def test_ws_and_admin_reuse_stage1_primitives_and_models():
    assert CashTopUpPayload.model_fields["amount"].annotation is Money
    assert CashTopUpPayload.model_fields["wallet"].annotation is Wallet
    assert AccountUpdatePayload.model_fields["wallet"].annotation is Wallet
    assert AccountUpdatePayload.model_fields["is_frozen"].annotation is bool
    assert EraShockPayload.model_fields["ts"].annotation is Ms
    assert WhaleRequest.model_fields["symbol"].annotation is Sym


@pytest.mark.parametrize(
    "model, payload",
    [
        (LoginResponse, {"access_token": "t", "token_type": "Bearer"}),
        (WhaleRequest, {"symbol": "TMND", "side": "HOLD", "qty": 1}),
        (PingPayload, {"type": "PING"}),
        (PongPayload, {"type": "PONG"}),
        (CashTopUpPayload, {"type": "cash_topup", "amount": 1.0, "wallet": _wallet()}),
        (MarketStatusPayload, {"type": "market_status", "paused": True}),
        (
            EraShockPayload,
            {
                "type": "era_shock",
                "era_id": "ERA_1",
                "name": "n",
                "headline": "h",
                "ts": 1,
            },
        ),
        (
            AccountUpdatePayload,
            {"type": "account_update", "wallet": _wallet(), "is_frozen": False},
        ),
    ],
)
def test_invalid_literal_values_are_rejected(model, payload):
    with pytest.raises(ValidationError):
        model(**payload)


@pytest.mark.parametrize(
    "model",
    [
        LoginRequest,
        LoginResponse,
        TopUpRequest,
        TradingPauseRequest,
        TradingResumeRequest,
        JitterRequest,
        EraRequest,
        PriceOverrideRequest,
        WhaleRequest,
        UserFreezeRequest,
        PingPayload,
        PongPayload,
        CashTopUpPayload,
        MarketStatusPayload,
        EraShockPayload,
        AccountUpdatePayload,
    ],
)
def test_no_invented_field_validator_metadata(model):
    assert all(field.metadata == [] for field in model.model_fields.values())

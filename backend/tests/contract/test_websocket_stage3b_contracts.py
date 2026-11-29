"""Focused Stage 3B WebSocket event manifest tests.

The manifest is separate from the OpenAPI artifact and does not import or
exercise the runtime WebSocket manager.
"""

import json

from app.contracts.openapi import DEFAULT_OUTPUT_PATH as OPENAPI_OUTPUT_PATH
from app.contracts.websocket import (
    DEFAULT_OUTPUT_PATH as WEBSOCKET_OUTPUT_PATH,
    OPENAPI_ARTIFACT,
    build_websocket_event_manifest,
    export_websocket_event_manifest,
    payload_ref,
    serialize_websocket_event_manifest,
)

EXPECTED_EVENTS = (
    ("ping", "client_to_server", "PingPayload"),
    ("pong", "server_to_client", "PongPayload"),
    ("tick", "server_to_client", "TickFrame"),
    ("CASH_TOPUP", "server_to_client", "CashTopUpPayload"),
    ("ALERT", "server_to_client", "Alert"),
    ("MARKET_STATUS", "server_to_client", "MarketStatusPayload"),
    ("ERA_SHOCK", "server_to_client", "EraShockPayload"),
    ("ACCOUNT_UPDATE", "server_to_client", "AccountUpdatePayload"),
)

REF_PREFIX = f"{OPENAPI_ARTIFACT}#/components/schemas/"


def _schema_name(event):
    ref = event["payload"]["$ref"]
    assert ref.startswith(REF_PREFIX)
    return ref[len(REF_PREFIX) :]


def _openapi_schemas():
    document = json.loads(OPENAPI_OUTPUT_PATH.read_text(encoding="utf-8"))
    return document["components"]["schemas"]


def test_manifest_has_exactly_eight_events_in_specified_order():
    manifest = build_websocket_event_manifest()
    assert set(manifest) == {"events"}

    events = manifest["events"]
    assert len(events) == 8
    assert [(event["name"], event["direction"], _schema_name(event)) for event in events] == list(
        EXPECTED_EVENTS
    )


def test_event_entries_contain_only_declared_manifest_fields():
    manifest = build_websocket_event_manifest()
    assert set(manifest) == {"events"}

    for event in manifest["events"]:
        assert set(event) == {"name", "direction", "payload"}
        assert set(event["payload"]) == {"$ref"}
        assert isinstance(event["name"], str)
        assert event["direction"] in {"client_to_server", "server_to_client"}


def test_every_payload_reference_resolves_to_openapi_component():
    schemas = _openapi_schemas()
    events = build_websocket_event_manifest()["events"]

    for event in events:
        assert _schema_name(event) in schemas


def test_alert_directly_references_alert_without_type_field():
    schemas = _openapi_schemas()
    event = next(
        event
        for event in build_websocket_event_manifest()["events"]
        if event["name"] == "ALERT"
    )

    assert event["payload"]["$ref"] == payload_ref("Alert")
    assert "type" not in schemas["Alert"].get("properties", {})
    assert "type" not in schemas["Alert"].get("required", [])


def test_tick_directly_references_tickframe():
    event = next(
        event
        for event in build_websocket_event_manifest()["events"]
        if event["name"] == "tick"
    )
    assert event["payload"]["$ref"] == payload_ref("TickFrame")


def test_no_timing_or_discriminated_union_fields():
    serialized = serialize_websocket_event_manifest(build_websocket_event_manifest()).lower()
    for forbidden in ("cadence", "interval", "discriminator", "oneof", "anyof"):
        assert forbidden not in serialized


def test_artifact_matches_fresh_serialization():
    expected = serialize_websocket_event_manifest(build_websocket_event_manifest()).encode(
        "utf-8"
    )
    assert WEBSOCKET_OUTPUT_PATH.read_bytes() == expected


def test_repeated_exports_are_byte_identical(tmp_path):
    first = export_websocket_event_manifest(tmp_path / "first.json")
    second = export_websocket_event_manifest(tmp_path / "second.json")

    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes() == WEBSOCKET_OUTPUT_PATH.read_bytes()


def test_default_output_path_is_absolute_and_sibling_of_openapi_artifact():
    assert WEBSOCKET_OUTPUT_PATH.is_absolute()
    assert WEBSOCKET_OUTPUT_PATH.name == "websocket-events.json"
    assert WEBSOCKET_OUTPUT_PATH.parent == OPENAPI_OUTPUT_PATH.parent

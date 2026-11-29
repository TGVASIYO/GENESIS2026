"""Deterministic Stage 3B WebSocket event manifest export.

This module maps exact wire event names to component schemas in the Stage 3A
OpenAPI artifact. It does not import runtime WebSocket code, define payload
models, add cadence/interval fields, or infer timing behavior.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, NamedTuple

OPENAPI_ARTIFACT = "openapi.json"
CLIENT_TO_SERVER = "client_to_server"
SERVER_TO_CLIENT = "server_to_client"

DEFAULT_OUTPUT_PATH = (
    Path(__file__).resolve().parents[2] / "contracts" / "websocket-events.json"
)


class EventMapping(NamedTuple):
    name: str
    direction: str
    schema_name: str


# Ordered exactly as specified. Event casing is preserved verbatim.
WEBSOCKET_EVENTS: tuple[EventMapping, ...] = (
    EventMapping("ping", CLIENT_TO_SERVER, "PingPayload"),
    EventMapping("pong", SERVER_TO_CLIENT, "PongPayload"),
    EventMapping("tick", SERVER_TO_CLIENT, "TickFrame"),
    EventMapping("CASH_TOPUP", SERVER_TO_CLIENT, "CashTopUpPayload"),
    EventMapping("ALERT", SERVER_TO_CLIENT, "Alert"),
    EventMapping("MARKET_STATUS", SERVER_TO_CLIENT, "MarketStatusPayload"),
    EventMapping("ERA_SHOCK", SERVER_TO_CLIENT, "EraShockPayload"),
    EventMapping("ACCOUNT_UPDATE", SERVER_TO_CLIENT, "AccountUpdatePayload"),
)


def payload_ref(schema_name: str) -> str:
    """Return a relative JSON reference into the Stage 3A OpenAPI artifact."""
    return f"{OPENAPI_ARTIFACT}#/components/schemas/{schema_name}"


def build_websocket_event_manifest() -> dict[str, Any]:
    """Build the isolated WebSocket event manifest."""
    return {
        "events": [
            {
                "name": event.name,
                "direction": event.direction,
                "payload": {"$ref": payload_ref(event.schema_name)},
            }
            for event in WEBSOCKET_EVENTS
        ]
    }


def serialize_websocket_event_manifest(manifest: dict[str, Any]) -> str:
    """Serialize deterministically: stable key order, fixed indentation, LF ending."""
    return json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def export_websocket_event_manifest(output_path: Path | str = DEFAULT_OUTPUT_PATH) -> Path:
    """Write the deterministic WebSocket event manifest to ``output_path``."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(serialize_websocket_event_manifest(build_websocket_event_manifest()))
    return path


def main() -> None:
    path = export_websocket_event_manifest()
    print(f"wrote {path}")


if __name__ == "__main__":
    main()

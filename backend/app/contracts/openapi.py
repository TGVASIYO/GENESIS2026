"""Deterministic Stage 3A OpenAPI contract export.

This module builds a standalone OpenAPI 3.1 document from the approved M0
Pydantic models. It deliberately does not import the live FastAPI application,
register routes, or alter runtime OpenAPI generation. No API paths or
operations are emitted; only ``components.schemas`` is populated.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from pydantic.json_schema import models_json_schema

from ..schemas import (
    AccountUpdatePayload,
    AdminAlertRequest,
    Alert,
    ApiError,
    ApiErrorBody,
    BootstrapResponse,
    BootstrapUser,
    Candle,
    CashTopUpPayload,
    EraRequest,
    EraShockPayload,
    Holding,
    JitterRequest,
    LoginRequest,
    LoginResponse,
    MarketStatusPayload,
    OrderRequest,
    OrderResult,
    PingPayload,
    PongPayload,
    PriceOverrideRequest,
    SlipPreview,
    StockTick,
    TickFrame,
    TopUpRequest,
    TradingPauseRequest,
    TradingResumeRequest,
    UserFreezeRequest,
    Wallet,
    WhaleRequest,
)

OPENAPI_VERSION = "3.1.0"
CONTRACT_TITLE = "GENESIS 2026 M0 Contracts"
CONTRACT_VERSION = "0.1.0"

# Explicit, ordered list of the approved public M0 Pydantic models. Aliases
# such as Money, Sym, Action, and TF are intentionally not standalone schemas.
M0_MODELS: tuple[type[BaseModel], ...] = (
    AccountUpdatePayload,
    AdminAlertRequest,
    Alert,
    ApiError,
    ApiErrorBody,
    BootstrapResponse,
    BootstrapUser,
    Candle,
    CashTopUpPayload,
    EraRequest,
    EraShockPayload,
    Holding,
    JitterRequest,
    LoginRequest,
    LoginResponse,
    MarketStatusPayload,
    OrderRequest,
    OrderResult,
    PingPayload,
    PongPayload,
    PriceOverrideRequest,
    SlipPreview,
    StockTick,
    TickFrame,
    TopUpRequest,
    TradingPauseRequest,
    TradingResumeRequest,
    UserFreezeRequest,
    Wallet,
    WhaleRequest,
)

M0_MODEL_NAMES: tuple[str, ...] = tuple(model.__name__ for model in M0_MODELS)

DEFAULT_OUTPUT_PATH = Path(__file__).resolve().parents[2] / "contracts" / "openapi.json"


def build_openapi_document() -> dict[str, Any]:
    """Build an isolated OpenAPI document containing only M0 schemas."""
    _, definitions = models_json_schema(
        [(model, "validation") for model in M0_MODELS],
        ref_template="#/components/schemas/{model}",
    )
    schemas = definitions.get("$defs", {})
    missing = sorted(set(M0_MODEL_NAMES) - set(schemas))
    if missing:
        raise RuntimeError(f"M0 models missing from OpenAPI components: {missing}")

    return {
        "openapi": OPENAPI_VERSION,
        "info": {"title": CONTRACT_TITLE, "version": CONTRACT_VERSION},
        "paths": {},
        "components": {"schemas": schemas},
    }


def serialize_openapi_document(document: dict[str, Any]) -> str:
    """Serialize deterministically: stable key order, fixed indentation, LF ending."""
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def export_openapi_document(output_path: Path | str = DEFAULT_OUTPUT_PATH) -> Path:
    """Write the deterministic M0 contract artifact to ``output_path``."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(serialize_openapi_document(build_openapi_document()))
    return path


def main() -> None:
    path = export_openapi_document()
    print(f"wrote {path}")


if __name__ == "__main__":
    main()

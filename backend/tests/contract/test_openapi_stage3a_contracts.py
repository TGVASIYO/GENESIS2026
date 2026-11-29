"""Focused Stage 3A OpenAPI contract-export tests.

The exported artifact is separate from the live FastAPI application. These
tests do not import ``app.main`` and do not register or assert any API paths.
"""

from app.contracts.openapi import (
    CONTRACT_TITLE,
    CONTRACT_VERSION,
    DEFAULT_OUTPUT_PATH,
    M0_MODEL_NAMES,
    OPENAPI_VERSION,
    build_openapi_document,
    export_openapi_document,
    serialize_openapi_document,
)


def _collect_refs(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield value
            else:
                yield from _collect_refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _collect_refs(item)


def test_stage3a_document_has_valid_openapi_structure():
    document = build_openapi_document()
    assert set(document) == {"openapi", "info", "paths", "components"}
    assert document["openapi"].startswith("3.")
    assert document["openapi"] == OPENAPI_VERSION
    assert document["info"] == {"title": CONTRACT_TITLE, "version": CONTRACT_VERSION}
    assert document["paths"] == {}
    assert isinstance(document["components"]["schemas"], dict)


def test_all_approved_m0_models_are_exported():
    schemas = build_openapi_document()["components"]["schemas"]
    assert set(schemas) == set(M0_MODEL_NAMES)
    assert len(schemas) == len(M0_MODEL_NAMES)


def test_non_model_aliases_are_not_standalone_components():
    schemas = build_openapi_document()["components"]["schemas"]
    aliases = {
        "Action",
        "ClientOrderId",
        "EpochSeconds",
        "Money",
        "Ms",
        "Side",
        "Sym",
        "TF",
    }
    assert aliases.isdisjoint(schemas)


def test_nested_references_resolve_to_exported_components():
    document = build_openapi_document()
    schemas = document["components"]["schemas"]

    refs = set(_collect_refs(document))
    assert refs
    for ref in refs:
        assert ref.startswith("#/components/schemas/")
        assert ref.rsplit("/", 1)[1] in schemas

    assert schemas["ApiError"]["properties"]["error"] == {
        "$ref": "#/components/schemas/ApiErrorBody"
    }

    bootstrap = schemas["BootstrapResponse"]["properties"]
    assert bootstrap["user"] == {"$ref": "#/components/schemas/BootstrapUser"}
    assert bootstrap["wallet"] == {"$ref": "#/components/schemas/Wallet"}
    assert bootstrap["tick"] == {"$ref": "#/components/schemas/TickFrame"}
    assert bootstrap["holdings"]["items"] == {"$ref": "#/components/schemas/Holding"}
    assert bootstrap["news"]["items"] == {"$ref": "#/components/schemas/Alert"}
    assert bootstrap["candles"]["additionalProperties"]["additionalProperties"]["items"] == {
        "$ref": "#/components/schemas/Candle"
    }

    order_result = schemas["OrderResult"]["properties"]
    assert order_result["wallet"] == {"$ref": "#/components/schemas/Wallet"}
    assert {"$ref": "#/components/schemas/Holding"} in order_result["holding"]["anyOf"]

    assert schemas["CashTopUpPayload"]["properties"]["wallet"] == {
        "$ref": "#/components/schemas/Wallet"
    }
    assert schemas["AccountUpdatePayload"]["properties"]["wallet"] == {
        "$ref": "#/components/schemas/Wallet"
    }
    assert schemas["TickFrame"]["properties"]["stocks"]["additionalProperties"] == {
        "$ref": "#/components/schemas/StockTick"
    }


def test_uuid_format_is_preserved_for_both_order_models():
    schemas = build_openapi_document()["components"]["schemas"]
    assert schemas["OrderRequest"]["properties"]["client_order_id"]["format"] == "uuid"
    assert schemas["OrderResult"]["properties"]["client_order_id"]["format"] == "uuid"


def test_no_fake_paths_or_unresolved_balance_fields():
    document = build_openapi_document()
    assert document["paths"] == {}

    schemas = document["components"]["schemas"]
    for schema in schemas.values():
        properties = schema.get("properties", {})
        assert "new_cash" not in properties
        assert "delta" not in properties


def test_artifact_matches_generated_document_bytes():
    expected = serialize_openapi_document(build_openapi_document()).encode("utf-8")
    assert DEFAULT_OUTPUT_PATH.read_bytes() == expected


def test_repeated_export_is_byte_identical(tmp_path):
    first = export_openapi_document(tmp_path / "first.json")
    second = export_openapi_document(tmp_path / "second.json")
    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes() == DEFAULT_OUTPUT_PATH.read_bytes()

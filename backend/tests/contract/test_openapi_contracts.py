from app.main import app


def test_openapi_routes_and_schemas_present():
    schema = app.openapi()
    paths = schema["paths"]

    expected_paths = [
        "/api/health",
        "/api/v1/auth/login",
        "/api/v1/trade/order",
        "/api/v1/orders",
        "/api/v1/orders/preview",
        "/api/v1/portfolio/me",
        "/api/v1/stocks",
    ]
    for path in expected_paths:
        assert path in paths, f"Missing route in OpenAPI schema: {path}"

    order_req = schema["components"]["schemas"]["OrderRequest"]
    assert set(order_req["required"]) == {"client_order_id", "symbol", "action", "qty"}
    assert order_req["properties"]["client_order_id"]["format"] == "uuid"

    preview_req = schema["components"]["schemas"]["OrderPreviewRequest"]
    assert set(preview_req["required"]) == {"symbol", "action", "qty"}

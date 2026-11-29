"""The night-order tools: edit / remove / cancel a line, recent orders, repeat an order, balance, check_product.

The ERP is faked with httpx.MockTransport: we check which routes each tool calls and what the model gets back.
"""

import json

import httpx
import pytest

from app.tools import TOOLS
from app.tools.erp import ErpClient
from app.tools.orders import summarize_order
from app.tools.registry import ToolContext, json_schema

ORDER = {
    "id": "ord_9",
    "number": "CMD-2026-000009",
    "clientId": "cli_1",
    "status": "draft",
    "deliveryDate": "2026-11-26",
    "totalHt": 100.0,
    "client": {"name": "Chez Toinou"},
    "warnings": [],
    "lines": [
        {"id": "lin_a", "productId": "prd_1", "productName": "Rascasse", "qty": 3.5, "unit": "kg", "unitPrice": 30.0, "available": 10.0},
        {"id": "lin_b", "productId": "prd_2", "productName": "Vive", "qty": 2.0, "unit": "kg", "unitPrice": 20.0, "available": 4.0, "note": "écaillée"},
    ],
}


class FakeErp:
    """Routes (method, path) → JSON, or a callable(request) → JSON. Records every request."""

    def __init__(self, routes: dict):
        self.routes = routes
        self.seen: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        route = self.routes.get((request.method, request.url.path))
        if route is None:
            return httpx.Response(404, json={"error": {"message": f"route inconnue {request.method} {request.url.path}"}})
        result = route(request) if callable(route) else route
        if isinstance(result, httpx.Response):
            return result
        return httpx.Response(200, json=result)

    def ctx(self) -> ToolContext:
        http = httpx.AsyncClient(transport=httpx.MockTransport(self.handle))
        return ToolContext(erp=ErpClient("voice_agent", base_url="http://erp", http=http), actor="voice_agent")

    def calls(self) -> list[str]:
        return [f"{r.method} {r.url.path}" for r in self.seen]


def body(request: httpx.Request) -> dict:
    return json.loads(request.content)


def test_new_tools_are_registered_with_camelcase_schemas():
    names = ["update_order_line", "remove_order_line", "cancel_order", "get_recent_orders", "repeat_order", "get_client_balance", "check_product"]
    for name in names:
        assert name in TOOLS
        assert TOOLS[name].description, name
    props = json_schema(TOOLS["update_order_line"].args_model)["properties"]
    assert set(props) == {"orderId", "lineId", "quantity", "note"}
    assert json_schema(TOOLS["update_order_line"].args_model)["required"] == ["orderId", "lineId"]
    assert json_schema(TOOLS["check_product"].args_model)["required"] == ["query"]
    assert json_schema(TOOLS["repeat_order"].args_model)["required"] == ["orderId"]


def test_summarize_order_gives_line_ids():
    summary = summarize_order(ORDER)
    assert [line["lineId"] for line in summary["lines"]] == ["lin_a", "lin_b"]
    assert summary["lines"][1]["note"] == "écaillée"


async def test_update_order_line_patches_quantity():
    erp = FakeErp({("PATCH", "/api/orders/ord_9/lines/lin_a"): ORDER})
    result = await TOOLS["update_order_line"].run({"orderId": "ord_9", "lineId": "lin_a", "quantity": 3}, erp.ctx())
    assert body(erp.seen[0]) == {"qty": 3}  # snake_case → the ERP's field names, no None sent
    assert erp.seen[0].headers["x-actor"] == "voice_agent"
    assert result["lines"][0]["lineId"] == "lin_a"


async def test_update_order_line_note_only_and_empty_call():
    erp = FakeErp({("PATCH", "/api/orders/ord_9/lines/lin_b"): ORDER})
    await TOOLS["update_order_line"].run({"orderId": "ord_9", "lineId": "lin_b", "note": "sans arêtes"}, erp.ctx())
    assert body(erp.seen[0]) == {"note": "sans arêtes"}
    with pytest.raises(ValueError, match="quantité"):
        await TOOLS["update_order_line"].run({"orderId": "ord_9", "lineId": "lin_b"}, erp.ctx())
    assert len(erp.seen) == 1  # nothing was sent for the empty call


async def test_remove_order_line_and_cancel_order():
    erp = FakeErp({
        ("DELETE", "/api/orders/ord_9/lines/lin_b"): {**ORDER, "lines": ORDER["lines"][:1]},
        ("POST", "/api/orders/ord_9/cancel"): {**ORDER, "status": "cancelled"},
    })
    removed = await TOOLS["remove_order_line"].run({"orderId": "ord_9", "lineId": "lin_b"}, erp.ctx())
    assert [line["lineId"] for line in removed["lines"]] == ["lin_a"]
    cancelled = await TOOLS["cancel_order"].run({"orderId": "ord_9"}, erp.ctx())
    assert cancelled["status"] == "cancelled"


async def test_erp_refusal_becomes_an_error_the_model_can_read():
    refuse = httpx.Response(409, json={"error": {"message": "Impossible de modifier une ligne de la commande CMD-9 : elle est annulée"}})
    erp = FakeErp({("PATCH", "/api/orders/ord_9/lines/lin_a"): refuse})
    with pytest.raises(Exception, match="annulée"):
        await TOOLS["update_order_line"].run({"orderId": "ord_9", "lineId": "lin_a", "quantity": 1}, erp.ctx())


async def test_get_recent_orders_summarises_lines_and_clamps_limit():
    summaries = [{"id": "ord_9"}, {"id": "ord_8"}]
    erp = FakeErp({
        ("GET", "/api/orders"): summaries,
        ("GET", "/api/orders/ord_9"): ORDER,
        ("GET", "/api/orders/ord_8"): {**ORDER, "id": "ord_8", "number": "CMD-8", "status": "delivered"},
    })
    result = await TOOLS["get_recent_orders"].run({"clientId": "cli_1", "limit": 99}, erp.ctx())
    assert erp.seen[0].url.params["clientId"] == "cli_1"
    assert erp.seen[0].url.params["limit"] == "10"  # clamped
    assert [o["id"] for o in result] == ["ord_9", "ord_8"]
    assert result[0]["lines"] == ["Rascasse 3.5 kg", "Vive 2 kg"]
    assert result[1]["status"] == "delivered"
    assert "clientId" not in result[0]  # compact


async def test_get_recent_orders_default_limit():
    erp = FakeErp({("GET", "/api/orders"): []})
    assert await TOOLS["get_recent_orders"].run({"clientId": "cli_1"}, erp.ctx()) == []
    assert erp.seen[0].url.params["limit"] == "5"


async def test_repeat_order_creates_a_draft_with_the_same_lines():
    source = {**ORDER, "id": "ord_1", "number": "CMD-2026-000001", "status": "invoiced"}
    created = {**ORDER, "id": "ord_10", "number": "CMD-2026-000010"}
    erp = FakeErp({("GET", "/api/orders/ord_1"): source, ("POST", "/api/orders"): created})
    result = await TOOLS["repeat_order"].run({"orderId": "ord_1", "deliveryDate": "2026-11-26"}, erp.ctx())
    sent = body(erp.seen[1])
    assert sent["clientId"] == "cli_1"
    assert sent["deliveryDate"] == "2026-11-26"
    assert sent["source"] == "voice_agent"
    assert [(line["productId"], line["qty"]) for line in sent["lines"]] == [("prd_1", 3.5), ("prd_2", 2.0)]
    assert sent["lines"][1]["note"] == "écaillée"
    assert result["id"] == "ord_10"
    assert result["repeatedFrom"] == "CMD-2026-000001"
    assert "skipped" not in result


async def test_repeat_order_skips_a_product_the_erp_refuses():
    source = {**ORDER, "id": "ord_1", "number": "CMD-2026-000001", "status": "invoiced"}
    created: list[httpx.Request] = []

    def create(request: httpx.Request):
        created.append(request)
        if body(request).get("lines"):  # the bulk creation fails: one product is inactive
            return httpx.Response(400, json={"error": {"message": "Le produit Vive n'est plus actif"}})
        return {**ORDER, "lines": []}

    def add_line(request: httpx.Request):
        if body(request)["productId"] == "prd_2":
            return httpx.Response(400, json={"error": {"message": "Le produit Vive n'est plus actif"}})
        return {**ORDER, "lines": ORDER["lines"][:1]}

    erp = FakeErp({("GET", "/api/orders/ord_1"): source, ("POST", "/api/orders"): create, ("POST", "/api/orders/ord_9/lines"): add_line})
    result = await TOOLS["repeat_order"].run({"orderId": "ord_1"}, erp.ctx())
    assert [line["productName"] for line in result["lines"]] == ["Rascasse"]
    assert result["skipped"] == [{"product": "Vive", "reason": "Le produit Vive n'est plus actif"}]


async def test_get_client_balance_reports_blocked_and_overdue():
    client = {"id": "cli_7", "name": "Le Fanal", "status": "blocked", "paymentTermsDays": 30, "creditLimit": 23000.0, "outstanding": 43996.01, "overdue": 34450.91, "openIssues": 4}
    invoices = {"total": 10, "items": [{"number": "FAC-1", "dueDate": "2026-09-16", "balance": 3518.16, "daysOverdue": 69, "clientName": "x"}]}
    erp = FakeErp({("GET", "/api/clients/cli_7"): client, ("GET", "/api/invoices"): invoices})
    result = await TOOLS["get_client_balance"].run({"clientId": "cli_7"}, erp.ctx())
    assert result["blocked"] is True
    assert result["outstanding"] == 43996.01
    assert result["overdueInvoiceCount"] == 10
    assert result["overdueInvoices"] == [{"number": "FAC-1", "dueDate": "2026-09-16", "balance": 3518.16, "daysOverdue": 69}]
    params = erp.seen[-1].url.params if erp.seen[-1].url.path == "/api/invoices" else erp.seen[0].url.params
    assert params["clientId"] == "cli_7" and params["status"] == "overdue"


async def test_get_client_balance_active_client_is_not_blocked():
    client = {"id": "cli_1", "name": "Toinou", "status": "active", "creditLimit": 5000.0, "outstanding": 3775.53, "overdue": 0.0}
    erp = FakeErp({("GET", "/api/clients/cli_1"): client, ("GET", "/api/invoices"): {"total": 0, "items": []}})
    result = await TOOLS["get_client_balance"].run({"clientId": "cli_1"}, erp.ctx())
    assert result["blocked"] is False
    assert result["overdueInvoices"] == []


def product(pid: str, name: str, available: float, price: float = 10.0) -> dict:
    return {"id": pid, "name": name, "unit": "kg", "available": available, "price": price, "stock": {"incoming": 0.0}}


def price_for(pid: str):
    def route(request: httpx.Request):
        assert request.url.params["clientId"] == "cli_1"
        return {"price": 9.5, "listPrice": 10.0, "source": "client", "explanation": "Prix négocié", "candidates": []}

    return route


async def test_check_product_one_clear_match_short_stock_gets_alternatives_and_client_price():
    erp = FakeErp({
        ("GET", "/api/search"): [{"type": "product", "id": "prd_1", "label": "Rascasse", "score": 95}, {"type": "product", "id": "prd_9", "label": "Autre", "score": 40}],
        ("GET", "/api/products/prd_1"): product("prd_1", "Rascasse", -4.0),
        ("GET", "/api/prices/resolve"): price_for("prd_1"),
        ("GET", "/api/products/prd_1/offer"): {"productId": "prd_1", "requested": 3, "deliverable": 0.5, "requiresCallback": False, "alternatives": [{"id": "prd_3", "name": "Grondin", "unit": "kg", "quotedPrice": 14.0, "deliverable": 20.0, "reason": "Même famille", "x": 1}]},
    })
    result = await TOOLS["check_product"].run({"query": "rascasse", "clientId": "cli_1", "quantity": 3.5}, erp.ctx())
    assert result["ambiguous"] is False
    [p] = result["products"]
    assert p["short"] is True
    assert p["available"] == 0  # negative stock is reported as none
    assert p["clientPrice"]["price"] == 9.5
    assert "listPrice" not in p
    assert p["alternatives"] == [{"id": "prd_3", "name": "Grondin", "unit": "kg", "quotedPrice": 14.0, "deliverable": 20.0, "reason": "Même famille"}]
    assert erp.seen[0].url.params["types"] == "product"


async def test_check_product_in_stock_without_client_has_no_alternatives_call():
    erp = FakeErp({
        ("GET", "/api/search"): [{"type": "product", "id": "prd_2", "label": "Vive", "score": 95}],
        ("GET", "/api/products/prd_2"): product("prd_2", "Vive", 12.0, price=22.0),
    })
    result = await TOOLS["check_product"].run({"query": "vive", "quantity": 5}, erp.ctx())
    [p] = result["products"]
    assert p["short"] is False
    assert p["listPrice"] == 22.0 and "clientPrice" not in p
    assert "alternatives" not in p
    assert erp.calls() == ["GET /api/search", "GET /api/products/prd_2"]  # no price, no alternatives call


async def test_check_product_ambiguous_returns_every_plausible_candidate():
    erp = FakeErp({
        ("GET", "/api/search"): [
            {"id": "prd_9", "label": "Loup de ligne", "score": 95},
            {"id": "prd_10", "label": "Loup d'élevage", "score": 90},
            {"id": "prd_24", "label": "Filet de loup", "score": 80},
            {"id": "prd_7", "label": "Poissons de soupe", "score": 67},  # too far from the best
        ],
        ("GET", "/api/products/prd_9"): product("prd_9", "Loup de ligne", 50.0, 38.0),
        ("GET", "/api/products/prd_10"): product("prd_10", "Loup d'élevage", 100.0, 13.2),
        ("GET", "/api/products/prd_24"): product("prd_24", "Filet de loup", 3.0, 24.5),
        ("GET", "/api/prices/resolve"): price_for("x"),
    })
    result = await TOOLS["check_product"].run({"query": "le loup", "clientId": "cli_1", "quantity": 8}, erp.ctx())
    assert result["ambiguous"] is True
    assert [p["id"] for p in result["products"]] == ["prd_9", "prd_10", "prd_24"]
    assert [p["short"] for p in result["products"]] == [False, False, True]
    assert all("alternatives" not in p for p in result["products"])  # the question comes first
    assert not any(c.endswith(("/alternatives", "/offer")) for c in erp.calls())


async def test_check_product_unknown_product():
    erp = FakeErp({("GET", "/api/search"): []})
    result = await TOOLS["check_product"].run({"query": "xyzzy"}, erp.ctx())
    assert result == {"query": "xyzzy", "ambiguous": False, "products": [], "message": "Aucun produit ne correspond"}


async def test_check_product_fetches_stock_and_price_concurrently():
    """Stock and price of all candidates start before any of them finishes (asyncio.gather, not one after the other)."""
    import asyncio

    in_flight = 0
    peak = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, peak
        path = request.url.path
        if path == "/api/search":
            return httpx.Response(200, json=[{"id": "prd_9", "label": "a", "score": 95}, {"id": "prd_10", "label": "b", "score": 90}])
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0.05)
        in_flight -= 1
        if path == "/api/prices/resolve":
            return httpx.Response(200, json={"price": 1, "listPrice": 1, "source": "list", "explanation": "", "candidates": []})
        return httpx.Response(200, json=product(path.rsplit("/", 1)[1], "p", 10.0))

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    ctx = ToolContext(erp=ErpClient("voice_agent", base_url="http://erp", http=http), actor="voice_agent")
    result = await TOOLS["check_product"].run({"query": "x", "clientId": "cli_1"}, ctx)
    assert len(result["products"]) == 2
    assert peak == 4  # 2 products × (stock + price) in flight together

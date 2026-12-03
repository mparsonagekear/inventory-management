"""
Tests for restocking API endpoints.
"""
import pytest


class TestRestockRecommendations:
    """Test suite for the restocking recommendations endpoint."""

    def test_zero_budget_returns_no_items(self, client):
        """Test that a zero budget recommends nothing."""
        response = client.get("/api/restocking/recommendations?budget=0")
        assert response.status_code == 200

        data = response.json()
        assert data["items"] == []
        assert data["total_cost"] == 0
        assert data["remaining_budget"] == 0
        assert data["lead_time_days"] == 0

    def test_recommendation_structure(self, client):
        """Test the structure of recommended items."""
        response = client.get("/api/restocking/recommendations?budget=100000")
        assert response.status_code == 200

        data = response.json()
        for key in ["budget", "total_cost", "remaining_budget", "lead_time_days", "items"]:
            assert key in data
        assert len(data["items"]) > 0

        for item in data["items"]:
            for key in ["sku", "name", "category", "current_demand", "forecasted_demand",
                        "quantity", "unit_cost", "line_total", "lead_time_days"]:
                assert key in item
            assert isinstance(item["quantity"], int)
            assert item["quantity"] > 0

    @pytest.mark.parametrize("budget", [500, 5000, 20000, 100000, 500000])
    def test_total_never_exceeds_budget(self, client, budget):
        """Test that recommended spend stays within budget and sums correctly."""
        data = client.get(f"/api/restocking/recommendations?budget={budget}").json()

        assert data["total_cost"] <= budget
        assert abs(data["total_cost"] + data["remaining_budget"] - budget) < 0.01
        assert abs(sum(i["line_total"] for i in data["items"]) - data["total_cost"]) < 0.01

    def test_items_ordered_by_demand_gap(self, client):
        """Test that items are ranked by forecasted minus current demand, descending."""
        data = client.get("/api/restocking/recommendations?budget=500000").json()

        gaps = [i["forecasted_demand"] - i["current_demand"] for i in data["items"]]
        assert gaps == sorted(gaps, reverse=True)

    def test_decreasing_demand_items_excluded(self, client):
        """Test that items with no demand growth are never recommended."""
        data = client.get("/api/restocking/recommendations?budget=500000").json()

        for item in data["items"]:
            assert item["forecasted_demand"] > item["current_demand"]

    def test_quantity_never_exceeds_demand_gap(self, client):
        """Test that quantity is capped at the demand gap."""
        data = client.get("/api/restocking/recommendations?budget=500000").json()

        for item in data["items"]:
            assert item["quantity"] <= item["forecasted_demand"] - item["current_demand"]

    def test_order_lead_time_is_max_item_lead_time(self, client):
        """Test that the overall lead time is the longest item lead time."""
        data = client.get("/api/restocking/recommendations?budget=100000").json()

        assert data["lead_time_days"] == max(i["lead_time_days"] for i in data["items"])

    def test_negative_budget_rejected(self, client):
        """Test that a negative budget is a validation error."""
        response = client.get("/api/restocking/recommendations?budget=-1")
        assert response.status_code == 422

    def test_missing_budget_rejected(self, client):
        """Test that the budget parameter is required."""
        response = client.get("/api/restocking/recommendations")
        assert response.status_code == 422


class TestRestockOrders:
    """Test suite for submitting and listing restocking orders."""

    def test_create_order(self, client, clean_restock_orders):
        """Test creating an order from recommendations."""
        rec = client.get("/api/restocking/recommendations?budget=50000").json()
        payload = {
            "budget": 50000,
            "items": [{"sku": i["sku"], "quantity": i["quantity"]} for i in rec["items"]],
        }

        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        for key in ["id", "order_number", "items", "total_value", "budget", "order_date",
                    "lead_time_days", "expected_delivery", "status"]:
            assert key in order
        assert order["status"] == "Submitted"
        assert order["order_number"].startswith("RST-")
        assert abs(order["total_value"] - rec["total_cost"]) < 0.01
        assert order["lead_time_days"] == rec["lead_time_days"]

    def test_total_computed_from_server_prices(self, client, clean_restock_orders):
        """Test that the order total uses forecast prices, not client input."""
        response = client.post(
            "/api/restocking/orders",
            json={"budget": 10000, "items": [{"sku": "WDG-001", "quantity": 10}]},
        )
        assert response.status_code == 201
        assert abs(response.json()["total_value"] - 425.0) < 0.01

    def test_lead_time_is_max_across_items(self, client, clean_restock_orders):
        """Test that the order lead time is the longest item lead time."""
        response = client.post(
            "/api/restocking/orders",
            json={"budget": 10000, "items": [
                {"sku": "PSU-501", "quantity": 1},   # Power Supplies, 10 days
                {"sku": "CTL-330", "quantity": 1},   # Controllers, 18 days
            ]},
        )
        assert response.status_code == 201
        order = response.json()
        assert order["lead_time_days"] == 18
        assert order["expected_delivery"] > order["order_date"]

    def test_over_budget_rejected(self, client, clean_restock_orders):
        """Test that an order above the budget is rejected and not stored."""
        response = client.post(
            "/api/restocking/orders",
            json={"budget": 1, "items": [{"sku": "WDG-001", "quantity": 5}]},
        )
        assert response.status_code == 400
        assert "budget" in response.json()["detail"].lower()
        assert client.get("/api/restocking/orders").json() == []

    def test_unknown_sku_rejected(self, client, clean_restock_orders):
        """Test that an unknown SKU is rejected."""
        response = client.post(
            "/api/restocking/orders",
            json={"budget": 10000, "items": [{"sku": "NOPE-999", "quantity": 1}]},
        )
        assert response.status_code == 400
        assert "unknown sku" in response.json()["detail"].lower()

    @pytest.mark.parametrize("quantity", [0, -5])
    def test_non_positive_quantity_rejected(self, client, clean_restock_orders, quantity):
        """Test that zero or negative quantities are rejected."""
        response = client.post(
            "/api/restocking/orders",
            json={"budget": 10000, "items": [{"sku": "WDG-001", "quantity": quantity}]},
        )
        assert response.status_code == 400

    def test_empty_order_rejected(self, client, clean_restock_orders):
        """Test that an order with no items is rejected."""
        response = client.post("/api/restocking/orders", json={"budget": 10000, "items": []})
        assert response.status_code == 400

    def test_malformed_body_rejected(self, client, clean_restock_orders):
        """Test that a malformed body is a validation error."""
        response = client.post("/api/restocking/orders", json={"items": []})
        assert response.status_code == 422

    def test_list_orders_newest_first(self, client, clean_restock_orders):
        """Test that submitted orders are listed newest first."""
        assert client.get("/api/restocking/orders").json() == []

        first = client.post(
            "/api/restocking/orders",
            json={"budget": 10000, "items": [{"sku": "WDG-001", "quantity": 1}]},
        ).json()
        second = client.post(
            "/api/restocking/orders",
            json={"budget": 10000, "items": [{"sku": "FLT-405", "quantity": 1}]},
        ).json()

        listed = client.get("/api/restocking/orders").json()
        assert [o["id"] for o in listed] == [second["id"], first["id"]]

    def test_submitted_orders_not_in_orders_endpoint(self, client, clean_restock_orders):
        """Test that restock orders do not leak into the main orders list."""
        before = len(client.get("/api/orders").json())
        client.post(
            "/api/restocking/orders",
            json={"budget": 10000, "items": [{"sku": "WDG-001", "quantity": 1}]},
        )
        assert len(client.get("/api/orders").json()) == before

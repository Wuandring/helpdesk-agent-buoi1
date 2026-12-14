import json

from src.tools import check_inventory, execute_tool, lookup_order


def test_lookup_order_by_id():
    res = lookup_order(order_id="ord-1001")
    assert res["found"] is True
    assert res["count"] == 1
    assert res["orders"][0]["order_id"] == "ORD-1001"
    assert res["orders"][0]["status"] == "Đang giao hàng"


def test_lookup_order_by_phone_multiple_matches():
    res = lookup_order(phone="0912-345 678")
    assert res["found"] is True
    assert res["count"] == 2
    order_ids = {o["order_id"] for o in res["orders"]}
    assert order_ids == {"ORD-1002", "ORD-1005"}


def test_lookup_order_not_found_and_missing_args():
    missing = lookup_order()
    assert missing["found"] is False
    assert "error" in missing

    not_found = lookup_order(order_id="ORD-9999")
    assert not_found["found"] is False
    assert not_found["count"] == 0


def test_check_inventory_by_sku_and_vietnamese_no_diacritics():
    by_sku = check_inventory("KB-KEYCHRON-K2")
    assert by_sku["found"] is True
    assert by_sku["items"][0]["in_stock"] is True
    assert by_sku["items"][0]["stock_qty"] == 14

    by_text = check_inventory("ban phim keychron")
    assert by_text["found"] is True
    assert by_text["items"][0]["sku"] == "KB-KEYCHRON-K2"


def test_check_inventory_out_of_stock_and_unknown():
    out_of_stock = check_inventory("Sony WH-1000XM5")
    assert out_of_stock["found"] is True
    assert out_of_stock["items"][0]["in_stock"] is False
    assert out_of_stock["items"][0]["status"] == "Hết hàng"
    assert out_of_stock["items"][0]["restock_date"] == "2026-12-20"

    unknown = check_inventory("MacBook Pro M4")
    assert unknown["found"] is False
    assert unknown["count"] == 0


def test_execute_tool_registry_and_error_handling():
    ok_raw = execute_tool("check_inventory", {"query": "Logitech MX Master 3S"})
    ok_data = json.loads(ok_raw)
    assert ok_data["found"] is True

    bad_name = json.loads(execute_tool("non_existent_tool", {}))
    assert bad_name["found"] is False
    assert "không tồn tại" in bad_name["error"]

    bad_args = json.loads(execute_tool("lookup_order", {"unexpected": 123}))
    assert bad_args["found"] is False
    assert "Tham số không hợp lệ" in bad_args["error"]

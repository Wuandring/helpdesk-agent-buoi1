import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable, Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _normalize_phone(phone: Optional[str]) -> str:
    if not phone:
        return ""
    compact = re.sub(r"[\s.\-()]+", "", str(phone).strip())
    if compact.startswith("+84"):
        compact = "0" + compact[3:]
    return re.sub(r"\D", "", compact)


def _normalize_text(text: str) -> str:
    """Chuẩn hóa chuỗi tiếng Việt không dấu, chữ thường để tìm kiếm linh hoạt."""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", replaced)
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def _load_json(filename: str) -> list[dict[str, Any]]:
    path = DATA_DIR / filename
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def lookup_order(
    order_id: Optional[str] = None,
    phone: Optional[str] = None,
) -> dict[str, Any]:
    """Tra cứu đơn hàng theo mã đơn (order_id) hoặc số điện thoại (phone)."""
    norm_order_id = order_id.strip().upper() if order_id and order_id.strip() else None
    norm_phone = _normalize_phone(phone) or None

    if not norm_order_id and not norm_phone:
        return {
            "found": False,
            "count": 0,
            "orders": [],
            "error": "Cần cung cấp order_id hoặc phone để tra cứu đơn hàng.",
        }

    orders = _load_json("orders.json")
    matches: list[dict[str, Any]] = []
    for order in orders:
        order_match = norm_order_id and order.get("order_id", "").upper() == norm_order_id
        phone_match = norm_phone and _normalize_phone(order.get("phone")) == norm_phone
        if norm_order_id and norm_phone:
            if order_match and phone_match:
                matches.append(order)
        elif order_match or phone_match:
            matches.append(order)

    if not matches:
        return {
            "found": False,
            "count": 0,
            "orders": [],
            "message": "Không tìm thấy đơn hàng phù hợp.",
        }

    return {
        "found": True,
        "count": len(matches),
        "orders": matches,
    }


def check_inventory(query: str) -> dict[str, Any]:
    """Tra cứu tồn kho sản phẩm theo mã SKU hoặc tên/danh mục sản phẩm."""
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        return {
            "found": False,
            "count": 0,
            "items": [],
            "error": "Cần cung cấp từ khóa tên sản phẩm hoặc mã SKU để tra tồn kho.",
        }

    inventory = _load_json("inventory.json")
    norm_query = _normalize_text(cleaned_query)
    query_tokens = [tok for tok in norm_query.split(" ") if tok]

    matches: list[dict[str, Any]] = []
    for item in inventory:
        sku = str(item.get("sku", ""))
        searchable = _normalize_text(
            f"{sku} {item.get('name', '')} {item.get('category', '')}"
        )
        exact_sku = sku.upper() == cleaned_query.upper()
        substring_hit = norm_query in searchable
        tokens_hit = bool(query_tokens) and all(tok in searchable for tok in query_tokens)

        if exact_sku or substring_hit or tokens_hit:
            enriched = dict(item)
            enriched["in_stock"] = int(item.get("stock_qty", 0)) > 0
            enriched["status"] = "Còn hàng" if enriched["in_stock"] else "Hết hàng"
            matches.append(enriched)

    if not matches:
        return {
            "found": False,
            "count": 0,
            "items": [],
            "message": f"Không tìm thấy sản phẩm khớp với '{cleaned_query}'.",
        }

    return {
        "found": True,
        "count": len(matches),
        "items": matches,
    }


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "lookup_order",
            "description": "Tra cứu thông tin và trạng thái đơn hàng TechGear VN từ dữ liệu JSON theo mã đơn (order_id) hoặc số điện thoại (phone).",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "Mã đơn hàng, ví dụ ORD-1001",
                    },
                    "phone": {
                        "type": "string",
                        "description": "Số điện thoại đặt hàng, ví dụ 0901234567",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_inventory",
            "description": "Tra cứu số lượng tồn kho, giá bán và ngày nhập lại hàng của sản phẩm TechGear VN theo tên sản phẩm hoặc mã SKU.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Tên sản phẩm hoặc mã SKU cần tra cứu, ví dụ 'Keychron K2' hoặc 'KB-KEYCHRON-K2'",
                    }
                },
                "required": ["query"],
            },
        },
    },
]

TOOL_REGISTRY: dict[str, Callable[..., dict[str, Any]]] = {
    "lookup_order": lookup_order,
    "check_inventory": check_inventory,
}


def execute_tool(tool_name: str, arguments: Optional[dict[str, Any]]) -> str:
    """Thực thi tool an toàn theo tên và trả về chuỗi JSON."""
    tool_fn = TOOL_REGISTRY.get(tool_name)
    if tool_fn is None:
        return json.dumps(
            {"found": False, "error": f"Tool không tồn tại: {tool_name}"},
            ensure_ascii=False,
        )

    args = arguments if isinstance(arguments, dict) else {}
    try:
        result = tool_fn(**args)
    except TypeError as exc:
        result = {
            "found": False,
            "error": f"Tham số không hợp lệ cho tool {tool_name}: {exc}",
        }
    return json.dumps(result, ensure_ascii=False)

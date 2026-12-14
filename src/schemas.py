import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

IntentType = Literal[
    "order_lookup",
    "inventory_check",
    "return_exchange",
    "warranty_support",
    "general_inquiry",
]


class IntentClassification(BaseModel):
    """Schema Pydantic cho phân loại ý định khách hàng (Tính năng 1)."""

    intent: IntentType = Field(
        ...,
        description="Loại yêu cầu của khách hàng thuộc 1 trong 5 nhóm của TechGear VN",
    )
    order_id: Optional[str] = Field(
        default=None,
        description="Mã đơn hàng nếu có, ví dụ: ORD-1001",
    )
    phone: Optional[str] = Field(
        default=None,
        description="Số điện thoại khách hàng nếu có (chỉ gồm chữ số)",
    )
    product_query: Optional[str] = Field(
        default=None,
        description="Tên hoặc mã sản phẩm khách hỏi nếu có",
    )
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Mức độ tự tin của phân loại ý định",
    )

    @field_validator("order_id", mode="before")
    @classmethod
    def normalize_order_id(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip().upper()
        return cleaned if cleaned else None

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        raw = str(value).strip()
        if not raw:
            return None
        compact = re.sub(r"[\s.\-()]+", "", raw)
        if compact.startswith("+84"):
            compact = "0" + compact[3:]
        digits = re.sub(r"\D", "", compact)
        return digits if digits else None

    @field_validator("product_query", mode="before")
    @classmethod
    def normalize_product_query(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned if cleaned else None

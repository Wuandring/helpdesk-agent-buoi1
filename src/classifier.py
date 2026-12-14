import re
from typing import Any

from src.schemas import IntentClassification

CLASSIFIER_SYSTEM_PROMPT = """Bạn là bộ phân loại ý định khách hàng cho cửa hàng phụ kiện công nghệ TechGear VN.
Hãy đọc câu hỏi của khách hàng và trả về DUY NHẤT một đối tượng JSON hợp lệ theo schema sau:
{
  "intent": "<một trong: order_lookup | inventory_check | return_exchange | warranty_support | general_inquiry>",
  "order_id": "<mã đơn hàng viết hoa nếu có, ví dụ ORD-1001, ngược lại null>",
  "phone": "<số điện thoại nếu có, ngược lại null>",
  "product_query": "<tên hoặc mã sản phẩm nếu khách nhắc tới, ngược lại null>",
  "confidence": <số thực từ 0.0 đến 1.0>
}

Quy ước phân loại:
- order_lookup: hỏi tình trạng đơn hàng, giao hàng, mã vận đơn theo mã đơn hoặc số điện thoại.
- inventory_check: hỏi còn hàng/hết hàng, giá bán, ngày nhập lại sản phẩm.
- return_exchange: hỏi đổi trả, hoàn tiền.
- warranty_support: hỏi bảo hành hoặc lỗi kỹ thuật/driver/kết nối.
- general_inquiry: hỏi thông tin chung (giờ mở cửa, địa chỉ, phí ship, khuyến mãi).
"""


def extract_json_text(raw: str) -> str:
    """Loại bỏ block <think>...</think> và markdown code fence để lấy JSON thuần."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end >= start:
        return cleaned[start : end + 1]
    return cleaned


def classify_intent(
    client: Any,
    user_message: str,
    model: str = "Qwen-27B",
) -> IntentClassification:
    """Phân loại ý định câu hỏi khách hàng và kiểm chứng bằng Pydantic."""
    messages = [
        {"role": "system", "content": CLASSIFIER_SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.0,
            max_tokens=300,
            response_format={"type": "json_object"},
        )
    except Exception:
        # Một số server OpenAI-compatible không bật response_format json_object
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.0,
            max_tokens=300,
        )

    content = response.choices[0].message.content or "{}"
    json_text = extract_json_text(content)
    return IntentClassification.model_validate_json(json_text)

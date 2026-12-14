from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from src.classifier import classify_intent, extract_json_text
from src.schemas import IntentClassification


def test_intent_classification_valid_all_intents():
    intents = [
        "order_lookup",
        "inventory_check",
        "return_exchange",
        "warranty_support",
        "general_inquiry",
    ]
    for intent in intents:
        item = IntentClassification(intent=intent)
        assert item.intent == intent
        assert item.order_id is None
        assert item.phone is None


def test_order_id_and_phone_normalization():
    item = IntentClassification(
        intent="order_lookup",
        order_id=" ord-1001 ",
        phone="+84 912-345.678",
        product_query="  Keychron K2 Pro  ",
    )
    assert item.order_id == "ORD-1001"
    assert item.phone == "0912345678"
    assert item.product_query == "Keychron K2 Pro"


def test_blank_optional_fields_become_none():
    item = IntentClassification(
        intent="general_inquiry",
        order_id="   ",
        phone=" --- ",
        product_query="",
    )
    assert item.order_id is None
    assert item.phone is None
    assert item.product_query is None


def test_invalid_intent_raises_validation_error():
    with pytest.raises(ValidationError):
        IntentClassification(intent="unknown_intent")


def test_extract_json_text_strips_think_and_fences():
    raw = """<think>Phân tích yêu cầu...</think>
```json
{"intent": "order_lookup", "order_id": "ord-1001", "phone": null}
```"""
    extracted = extract_json_text(raw)
    parsed = IntentClassification.model_validate_json(extracted)
    assert parsed.intent == "order_lookup"
    assert parsed.order_id == "ORD-1001"


def test_classify_intent_with_mock_client():
    fake_response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content='<think>Suy nghĩ</think>\n```json\n{"intent": "inventory_check", "order_id": "", "phone": "0901 234 567", "product_query": "Keychron K2", "confidence": 0.95}\n```'
                )
            )
        ]
    )

    class FakeCompletions:
        def create(self, **kwargs):
            return fake_response

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    result = classify_intent(fake_client, "Keychron K2 còn hàng không?")
    assert result.intent == "inventory_check"
    assert result.order_id is None
    assert result.phone == "0901234567"
    assert result.product_query == "Keychron K2"
    assert result.confidence == 0.95

import json
from types import SimpleNamespace

from src.agent import HelpdeskAgent


def _make_tool_call(call_id: str, name: str, arguments: dict):
    return SimpleNamespace(
        id=call_id,
        type="function",
        function=SimpleNamespace(
            name=name,
            arguments=json.dumps(arguments, ensure_ascii=False),
        ),
    )


def _make_response(content: str = "", tool_calls=None):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=content,
                    tool_calls=tool_calls or [],
                )
            )
        ]
    )


class ScriptedClient:
    """Fake OpenAI client phát lại danh sách response theo thứ tự."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if not self._responses:
            raise AssertionError("Hết response giả lập trong ScriptedClient")
        return self._responses.pop(0)


def test_agent_happy_path_lookup_order():
    responses = [
        _make_response(
            content='{"intent": "order_lookup", "order_id": "ORD-1001", "phone": null, "product_query": null, "confidence": 0.98}'
        ),
        _make_response(
            tool_calls=[
                _make_tool_call("tc_1", "lookup_order", {"order_id": "ORD-1001"})
            ]
        ),
        _make_response(
            content="Đơn hàng ORD-1001 của bạn hiện đang giao hàng qua mã vận đơn GHN-882910."
        ),
    ]
    client = ScriptedClient(responses)
    agent = HelpdeskAgent(client=client, max_steps=6, loop_repeat_threshold=2)

    result = agent.run("Kiểm tra đơn ORD-1001 giúp mình")
    assert result.stop_reason == "completed"
    assert result.loop_detected is False
    assert result.steps_used == 2
    assert len(result.tool_traces) == 1
    assert result.tool_traces[0].tool_name == "lookup_order"
    assert "ORD-1001" in result.final_answer


def test_agent_stops_on_step_budget_exceeded():
    responses = [
        _make_response(
            content='{"intent": "inventory_check", "order_id": null, "phone": null, "product_query": "Keychron", "confidence": 0.9}'
        ),
        _make_response(
            tool_calls=[_make_tool_call("tc_1", "check_inventory", {"query": "Keychron"})]
        ),
        _make_response(
            tool_calls=[_make_tool_call("tc_2", "check_inventory", {"query": "Logitech"})]
        ),
        _make_response(
            tool_calls=[_make_tool_call("tc_3", "check_inventory", {"query": "Sony"})]
        ),
    ]
    client = ScriptedClient(responses)
    agent = HelpdeskAgent(client=client, max_steps=3, loop_repeat_threshold=2)

    result = agent.run("Kiểm tra tồn kho nhiều sản phẩm")
    assert result.stop_reason == "step_budget_exceeded"
    assert result.loop_detected is False
    assert result.steps_used == 3
    assert len(result.tool_traces) == 3
    assert "step budget" in result.final_answer


def test_agent_detects_exact_duplicate_tool_loop():
    responses = [
        _make_response(
            content='{"intent": "order_lookup", "order_id": "ORD-1001", "phone": null, "product_query": null, "confidence": 0.99}'
        ),
        _make_response(
            tool_calls=[
                _make_tool_call("tc_1", "lookup_order", {"order_id": "ORD-1001"})
            ]
        ),
        _make_response(
            tool_calls=[
                _make_tool_call("tc_2", "lookup_order", {"order_id": "ORD-1001"})
            ]
        ),
        _make_response(
            content="Đơn hàng ORD-1001 hiện đang giao hàng (đã dừng lặp)."
        ),
    ]
    client = ScriptedClient(responses)
    agent = HelpdeskAgent(client=client, max_steps=6, loop_repeat_threshold=2)

    result = agent.run("Kiểm tra đơn ORD-1001")
    assert result.stop_reason == "loop_detected"
    assert result.loop_detected is True
    assert "giống hệt nhau" in (result.loop_reason or "")
    # Tool chỉ được thực thi 1 lần, lần lặp thứ 2 bị chặn trước khi thực thi
    assert len(result.tool_traces) == 1
    assert "ORD-1001" in result.final_answer


def test_agent_detects_ping_pong_loop():
    responses = [
        _make_response(
            content='{"intent": "order_lookup", "order_id": "ORD-1001", "phone": null, "product_query": "Keychron", "confidence": 0.9}'
        ),
        _make_response(
            tool_calls=[_make_tool_call("tc_1", "lookup_order", {"order_id": "ORD-1001"})]
        ),
        _make_response(
            tool_calls=[_make_tool_call("tc_2", "check_inventory", {"query": "Keychron"})]
        ),
        _make_response(
            tool_calls=[_make_tool_call("tc_3", "lookup_order", {"order_id": "ORD-1001"})]
        ),
        _make_response(
            tool_calls=[_make_tool_call("tc_4", "check_inventory", {"query": "Keychron"})]
        ),
        _make_response(content="Đã tổng hợp sau khi chặn ping-pong."),
    ]
    client = ScriptedClient(responses)
    # Đặt repeat_threshold=3 để kịch bản ping-pong A->B->A->B kích hoạt phát hiện xen kẽ trước
    agent = HelpdeskAgent(client=client, max_steps=6, loop_repeat_threshold=3)

    result = agent.run("Kiểm tra đơn và tồn kho")
    assert result.stop_reason == "loop_detected"
    assert result.loop_detected is True
    assert "ping-pong" in (result.loop_reason or "")
    assert len(result.tool_traces) == 3


def test_system_message_only_at_index_zero():
    normal_client = ScriptedClient(
        [
            _make_response(
                content='{"intent": "order_lookup", "order_id": "ORD-1001", "phone": null, "product_query": null, "confidence": 0.98}'
            ),
            _make_response(
                tool_calls=[
                    _make_tool_call("tc_1", "lookup_order", {"order_id": "ORD-1001"})
                ]
            ),
            _make_response(content="Đơn ORD-1001 đang giao hàng."),
        ]
    )
    HelpdeskAgent(client=normal_client, max_steps=6, loop_repeat_threshold=2).run(
        "Kiểm tra đơn ORD-1001"
    )

    loop_client = ScriptedClient(
        [
            _make_response(
                content='{"intent": "order_lookup", "order_id": "ORD-1001", "phone": null, "product_query": null, "confidence": 0.99}'
            ),
            _make_response(
                tool_calls=[
                    _make_tool_call("tc_1", "lookup_order", {"order_id": "ORD-1001"})
                ]
            ),
            _make_response(
                tool_calls=[
                    _make_tool_call("tc_2", "lookup_order", {"order_id": "ORD-1001"}),
                    _make_tool_call("tc_3", "check_inventory", {"query": "Keychron"}),
                ]
            ),
            _make_response(content="Đã dừng lặp và tổng hợp."),
        ]
    )
    HelpdeskAgent(client=loop_client, max_steps=6, loop_repeat_threshold=2).run(
        "Kiểm tra đơn ORD-1001"
    )

    for call in normal_client.calls + loop_client.calls:
        msgs = call["messages"]
        assert msgs[0]["role"] == "system"
        assert all(m["role"] != "system" for m in msgs[1:])


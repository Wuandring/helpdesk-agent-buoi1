import json
import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from src.classifier import classify_intent
from src.schemas import IntentClassification
from src.tools import TOOL_SCHEMAS, execute_tool

AGENT_SYSTEM_PROMPT = """Bạn là trợ lý CSKH (Helpdesk Agent) của cửa hàng phụ kiện công nghệ TechGear VN.
Nhiệm vụ của bạn:
1. Trả lời lịch sự, chính xác, ngắn gọn bằng tiếng Việt.
2. Khi cần thông tin đơn hàng (mã đơn hoặc số điện thoại), hãy gọi tool `lookup_order`.
3. Khi cần kiểm tra còn hàng, giá bán hoặc ngày nhập lại, hãy gọi tool `check_inventory`.
4. Tuyệt đối KHÔNG tự bịa mã đơn hàng, trạng thái giao hàng, số lượng tồn kho hoặc giá bán. Chỉ dùng dữ liệu trả về từ tool.
5. Nếu không tìm thấy dữ liệu, nói rõ cho khách hàng và gợi ý kiểm tra lại mã đơn/SĐT hoặc liên hệ nhân viên CSKH.
"""


def clean_model_text(text: str) -> str:
    """Loại bỏ block suy luận <think>...</think> nếu model sinh ra."""
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()


class StepBudget:
    """Ngân sách số bước cho vòng lặp agent (dựa trên s1_03)."""

    def __init__(self, max_steps: int = 6) -> None:
        if max_steps < 1:
            raise ValueError("max_steps phải >= 1")
        self.max_steps = max_steps
        self.steps_used = 0
        self.tool_calls_used = 0

    def has_budget(self) -> bool:
        return self.steps_used < self.max_steps

    def consume_step(self) -> int:
        if not self.has_budget():
            raise RuntimeError("Đã hết ngân sách bước (step budget).")
        self.steps_used += 1
        return self.steps_used

    def record_tool_call(self) -> None:
        self.tool_calls_used += 1

    def remaining(self) -> int:
        return max(0, self.max_steps - self.steps_used)


class LoopDetector:
    """Bộ phát hiện lặp lời gọi tool (dựa trên s1_04)."""

    def __init__(self, repeat_threshold: int = 2) -> None:
        if repeat_threshold < 2:
            raise ValueError("repeat_threshold phải >= 2")
        self.repeat_threshold = repeat_threshold
        self.history: list[tuple[str, str]] = []
        self.counts: dict[tuple[str, str], int] = {}

    @staticmethod
    def _canonicalize(tool_name: str, arguments: dict[str, Any]) -> tuple[str, str]:
        normalized_args = json.dumps(arguments, sort_keys=True, ensure_ascii=False)
        return (tool_name, normalized_args)

    def check_and_record(
        self, tool_name: str, arguments: dict[str, Any]
    ) -> tuple[bool, Optional[str]]:
        sig = self._canonicalize(tool_name, arguments)
        self.history.append(sig)
        self.counts[sig] = self.counts.get(sig, 0) + 1

        if self.counts[sig] >= self.repeat_threshold:
            return (
                True,
                f"Phát hiện lặp gọi cùng một tool với tham số giống hệt nhau ({self.counts[sig]} lần): {sig[0]}({sig[1]})",
            )

        if (
            len(self.history) >= 4
            and self.history[-4] == self.history[-2]
            and self.history[-3] == self.history[-1]
            and self.history[-2] != self.history[-1]
        ):
            return (
                True,
                f"Phát hiện vòng lặp xen kẽ (ping-pong) giữa {self.history[-2][0]} và {self.history[-1][0]}.",
            )

        return (False, None)


class ToolCallTrace(BaseModel):
    step: int
    tool_name: str
    arguments: dict[str, Any]
    output: str


class AgentRunResult(BaseModel):
    user_message: str
    classification: IntentClassification
    steps_used: int
    max_steps: int
    tool_traces: list[ToolCallTrace] = Field(default_factory=list)
    loop_detected: bool = False
    loop_reason: Optional[str] = None
    stop_reason: Literal["completed", "step_budget_exceeded", "loop_detected"]
    final_answer: str


def _parse_tool_args(raw_args: Optional[str]) -> dict[str, Any]:
    if not raw_args:
        return {}
    try:
        parsed = json.loads(raw_args)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _serialize_tool_calls(tool_calls: list[Any]) -> list[dict[str, Any]]:
    serialized: list[dict[str, Any]] = []
    for tc in tool_calls:
        serialized.append(
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments or "{}",
                },
            }
        )
    return serialized


class HelpdeskAgent:
    """Agent helpdesk tối thiểu có phân loại ý định, tool JSON, step budget và loop detector."""

    def __init__(
        self,
        client: Any,
        model: str = "Qwen-27B",
        max_steps: int = 6,
        loop_repeat_threshold: int = 2,
    ) -> None:
        self.client = client
        self.model = model
        self.max_steps = max_steps
        self.loop_repeat_threshold = loop_repeat_threshold

    def _synthesize_after_loop(
        self, messages: list[dict[str, Any]], reason: str
    ) -> str:
        fallback = (
            "Hệ thống đã dừng vòng lặp gọi công cụ tự động "
            f"({reason}). Dựa trên dữ liệu đã tra cứu ở các bước trước, "
            "nếu bạn cần kiểm tra thêm xin vui lòng liên hệ nhân viên CSKH TechGear VN."
        )
        synthesis_messages = list(messages) + [
            {
                "role": "user",
                "content": (
                    f"CẢNH BÁO HỆ THỐNG: {reason}. "
                    "KHÔNG gọi thêm tool nào nữa. Hãy tổng hợp ngay câu trả lời cuối cùng "
                    "bằng tiếng Việt dựa trên các kết quả tool đã có."
                ),
            }
        ]
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=synthesis_messages,
                temperature=0.2,
                max_tokens=512,
            )
            text = clean_model_text(resp.choices[0].message.content or "")
            return text if text else fallback
        except Exception:
            return fallback

    def run(self, user_message: str) -> AgentRunResult:
        classification = classify_intent(self.client, user_message, model=self.model)
        budget = StepBudget(max_steps=self.max_steps)
        detector = LoopDetector(repeat_threshold=self.loop_repeat_threshold)
        tool_traces: list[ToolCallTrace] = []

        classification_hint = classification.model_dump_json(ensure_ascii=False)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"{user_message}\n\n"
                    f"[Ngữ cảnh phân loại ý định Pydantic]: {classification_hint}"
                ),
            },
        ]

        while budget.has_budget():
            step_num = budget.consume_step()
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=TOOL_SCHEMAS,
                tool_choice="auto",
                temperature=0.2,
                max_tokens=1024,
            )
            msg = response.choices[0].message
            tool_calls = getattr(msg, "tool_calls", None) or []

            if not tool_calls:
                return AgentRunResult(
                    user_message=user_message,
                    classification=classification,
                    steps_used=budget.steps_used,
                    max_steps=budget.max_steps,
                    tool_traces=tool_traces,
                    loop_detected=False,
                    loop_reason=None,
                    stop_reason="completed",
                    final_answer=clean_model_text(msg.content or ""),
                )

            messages.append(
                {
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": _serialize_tool_calls(tool_calls),
                }
            )

            for idx, tc in enumerate(tool_calls):
                tool_name = tc.function.name
                args = _parse_tool_args(tc.function.arguments)

                is_loop, reason = detector.check_and_record(tool_name, args)
                if is_loop:
                    stop_note = json.dumps(
                        {
                            "stopped": True,
                            "reason": reason,
                        },
                        ensure_ascii=False,
                    )
                    for remaining_tc in tool_calls[idx:]:
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": remaining_tc.id,
                                "content": stop_note,
                            }
                        )
                    final_answer = self._synthesize_after_loop(
                        messages, reason or "Phát hiện vòng lặp tool."
                    )
                    return AgentRunResult(
                        user_message=user_message,
                        classification=classification,
                        steps_used=budget.steps_used,
                        max_steps=budget.max_steps,
                        tool_traces=tool_traces,
                        loop_detected=True,
                        loop_reason=reason,
                        stop_reason="loop_detected",
                        final_answer=final_answer,
                    )

                tool_output = execute_tool(tool_name, args)
                budget.record_tool_call()
                tool_traces.append(
                    ToolCallTrace(
                        step=step_num,
                        tool_name=tool_name,
                        arguments=args,
                        output=tool_output,
                    )
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_output,
                    }
                )

        return AgentRunResult(
            user_message=user_message,
            classification=classification,
            steps_used=budget.steps_used,
            max_steps=budget.max_steps,
            tool_traces=tool_traces,
            loop_detected=False,
            loop_reason=None,
            stop_reason="step_budget_exceeded",
            final_answer=(
                "Xin lỗi, hệ thống đã chạm giới hạn số bước xử lý (step budget). "
                "Vui lòng liên hệ nhân viên CSKH TechGear VN để được hỗ trợ trực tiếp."
            ),
        )

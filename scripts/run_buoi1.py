import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.agent import AgentRunResult, HelpdeskAgent  # noqa: E402
from src.config import Settings, create_client  # noqa: E402

SAMPLE_QUESTIONS = [
    "Chào shop, kiểm tra giúp mình tình trạng đơn hàng ORD-1001 với ạ.",
    "Shop ơi bên mình còn bàn phím cơ Keychron K2 và chuột Logitech MX Master 3S không, giá bao nhiêu?",
    "Mình quên mã đơn rồi, số điện thoại của mình là 0912 345 678. Kiểm tra giúp mình các đơn hàng đang ở đâu và xem tai nghe Sony WH-1000XM5 còn hàng không nhé.",
]


def format_run_report(index: int, result: AgentRunResult) -> str:
    lines = [
        f"============================================================",
        f"CÂU HỎI {index}: {result.user_message}",
        f"------------------------------------------------------------",
        f"[1] Phân loại ý định (Pydantic): {result.classification.model_dump_json(ensure_ascii=False)}",
        f"[2] Ngân sách bước: {result.steps_used}/{result.max_steps} bước | Trạng thái dừng: {result.stop_reason}",
        f"[3] Bộ phát hiện lặp: {'CÓ (' + (result.loop_reason or '') + ')' if result.loop_detected else 'Không phát hiện lặp'}",
        f"[4] Nhật ký gọi tool ({len(result.tool_traces)} lượt):",
    ]
    if not result.tool_traces:
        lines.append("    (Không gọi tool)")
    else:
        for trace in result.tool_traces:
            args_str = json.dumps(trace.arguments, ensure_ascii=False)
            lines.append(f"    - Bước {trace.step}: {trace.tool_name}({args_str})")
            lines.append(f"      Kết quả JSON: {trace.output}")
    lines.append("[5] Trả lời của Agent:")
    lines.append(result.final_answer)
    lines.append("")
    return "\n".join(lines)


def check_connection(settings: Settings) -> int:
    client = create_client(settings)
    resp = client.chat.completions.create(
        model=settings.model,
        messages=[
            {
                "role": "user",
                "content": "Chào bạn, hãy trả lời ngắn gọn đúng chữ 'OK' để xác nhận kết nối.",
            }
        ],
        temperature=0.0,
        max_tokens=32,
    )
    reply = (resp.choices[0].message.content or "").strip()
    print(f"Kết nối FIT-AI thành công! Model: {settings.model} | Base URL: {settings.base_url}")
    print(f"Phản hồi thử nghiệm: {reply}")
    return 0


def run_samples(settings: Settings, output_path: Path) -> int:
    client = create_client(settings)
    agent = HelpdeskAgent(
        client=client,
        model=settings.model,
        max_steps=settings.max_steps,
        loop_repeat_threshold=settings.loop_repeat_threshold,
    )

    sections = [
        "LAB BUỔI 1 · HELPDESK AGENT TỐI THIỂU (TECHGEAR VN)",
        f"Model: {settings.model} | Base URL: {settings.base_url}",
        f"Max steps: {settings.max_steps} | Loop threshold: {settings.loop_repeat_threshold}",
        "",
    ]

    for idx, question in enumerate(SAMPLE_QUESTIONS, start=1):
        result = agent.run(question)
        sections.append(format_run_report(idx, result))

    report = "\n".join(sections)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report, encoding="utf-8")
    print(report)
    print(f"Đã lưu kết quả vào: {output_path}")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        description="Chạy Lab Buổi 1 Helpdesk Agent với FIT-AI."
    )
    parser.add_argument(
        "--check-connection",
        action="store_true",
        help="Chỉ kiểm tra kết nối API FIT-AI với một prompt ngắn.",
    )
    parser.add_argument(
        "--output",
        default=str(PROJECT_ROOT / "runs" / "buoi1.txt"),
        help="Đường dẫn file lưu output (mặc định: runs/buoi1.txt).",
    )
    args = parser.parse_args()

    settings = Settings.from_env()
    try:
        if args.check_connection:
            return check_connection(settings)
        return run_samples(settings, Path(args.output))
    except ValueError as exc:
        print(f"Lỗi cấu hình: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

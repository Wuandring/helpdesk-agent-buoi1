import os
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv
from openai import OpenAI


@dataclass
class Settings:
    """Cấu hình kết nối FIT-AI và tham số vòng lặp agent."""

    api_key: str
    base_url: str = "https://api-fit.hcmus.edu.vn/v1"
    model: str = "Qwen-27B"
    max_steps: int = 6
    loop_repeat_threshold: int = 2

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            api_key=os.getenv("FIT_AI_API_KEY", "").strip(),
            base_url=os.getenv("FIT_AI_BASE_URL", "https://api-fit.hcmus.edu.vn/v1").strip(),
            model=os.getenv("FIT_AI_MODEL", "Qwen-27B").strip(),
            max_steps=int(os.getenv("AGENT_MAX_STEPS", "6")),
            loop_repeat_threshold=int(os.getenv("AGENT_LOOP_THRESHOLD", "2")),
        )


def create_client(settings: Optional[Settings] = None) -> OpenAI:
    """Khởi tạo OpenAI SDK client trỏ tới FIT-AI gateway."""
    cfg = settings or Settings.from_env()
    if not cfg.api_key or cfg.api_key == "your_fit_ai_api_key_here":
        raise ValueError(
            "Chưa cấu hình FIT_AI_API_KEY. Hãy sao chép .env.example thành .env "
            "và dán API key lấy từ khối FIT-AI trên trang khóa học."
        )
    return OpenAI(api_key=cfg.api_key, base_url=cfg.base_url)

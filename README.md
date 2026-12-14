# Lab Buổi 1 · Helpdesk Agent tối thiểu (TechGear VN)

## 1. Doanh nghiệp hư cấu

**TechGear VN** là cửa hàng bán lẻ phụ kiện công nghệ trực tuyến và tại showroom (bàn phím cơ, chuột không dây, tai nghe chống ồn, hub USB-C, màn hình rời).

## 2. 5 loại yêu cầu khách hàng thường gửi

| STT | Loại yêu cầu | Mã `intent` | Mô tả | Ví dụ câu hỏi |
| --- | --- | --- | --- | --- |
| 1 | **Tra cứu tình trạng đơn hàng** | `order_lookup` | Hỏi trạng thái giao hàng, mã vận đơn, ngày dự kiến nhận theo mã đơn hoặc số điện thoại. | *"Kiểm tra giúp mình tình trạng đơn hàng ORD-1001 với ạ."* |
| 2 | **Kiểm tra tồn kho & giá sản phẩm** | `inventory_check` | Hỏi sản phẩm còn hàng hay hết hàng, giá bán, ngày dự kiến nhập lại hàng. | *"Bên mình còn bàn phím cơ Keychron K2 Pro không, giá bao nhiêu?"* |
| 3 | **Yêu cầu đổi trả / hoàn tiền** | `return_exchange` | Hỏi chính sách đổi trả trong 7 ngày, đổi sản phẩm bị lỗi hoặc hoàn tiền đơn hàng. | *"Chuột mình mới nhận bị double-click thì đổi trả thế nào?"* |
| 4 | **Hỗ trợ bảo hành & kỹ thuật** | `warranty_support` | Hỏi quy trình bảo hành chính hãng, hướng dẫn kết nối Bluetooth, cài đặt driver. | *"Tai nghe Sony WH-1000XM5 bảo hành bao lâu và gửi ở đâu?"* |
| 5 | **Tư vấn chung / thông tin cửa hàng** | `general_inquiry` | Hỏi giờ mở cửa, địa chỉ showroom, phí vận chuyển, chương trình khuyến mãi. | *"Showroom TechGear VN mở cửa đến mấy giờ vậy shop?"* |

## 3. Cấu trúc dự án

```text
helpdesk-agent-buoi1/
├── data/
│   ├── inventory.json        # Dữ liệu tồn kho giả lập
│   └── orders.json           # Dữ liệu đơn hàng giả lập
├── runs/
│   └── buoi1.txt             # Output chạy 3 câu hỏi mẫu (Bước 5)
├── scripts/
│   └── run_buoi1.py          # Script kiểm tra kết nối & chạy 3 câu hỏi mẫu
├── src/
│   ├── __init__.py
│   ├── agent.py              # Vòng lặp HelpdeskAgent, StepBudget & LoopDetector
│   ├── classifier.py         # Phân loại ý định bằng LLM + Pydantic
│   ├── config.py             # Đọc biến môi trường & khởi tạo OpenAI client
│   ├── schemas.py            # Schema Pydantic IntentClassification
│   └── tools.py              # 2 tool lookup_order & check_inventory
├── tests/
│   ├── test_agent.py
│   ├── test_schemas.py
│   └── test_tools.py
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

## 4. Hướng dẫn cấu hình FIT-AI & chạy chương trình

### Bước A: Lấy API key FIT-AI
1. Đăng nhập trang khóa học trên hệ thống trường.
2. Tìm khối **"FIT-AI"** ở cột bên phải và nhấn **"Lấy API key"**.
3. Sao chép chuỗi API key vừa nhận.

### Bước B: Cấu hình biến môi trường
Sao chép file `.env.example` thành `.env` và điền API key của bạn vào `FIT_AI_API_KEY`:

```powershell
Copy-Item .env.example .env
```

Nội dung `.env`:
```env
FIT_AI_API_KEY=sk-fit-...
FIT_AI_BASE_URL=https://api-fit.hcmus.edu.vn/v1
FIT_AI_MODEL=Qwen-27B
```

- `base_url`: `https://api-fit.hcmus.edu.vn/v1` (tương thích chuẩn OpenAI SDK).
- `model`: `Qwen-27B` (model mặc định nhanh, phù hợp vòng lặp agent).
- Tuyệt đối **không commit file `.env`** lên GitHub (đã được chặn sẵn trong `.gitignore`).

### Bước C: Cài đặt thư viện & chạy kiểm thử

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\pytest -v
```

### Bước D: Kiểm tra kết nối FIT-AI và chạy Bước 5

```powershell
# Kiểm tra kết nối API FIT-AI
.\.venv\Scripts\python scripts/run_buoi1.py --check-connection

# Chạy 3 câu hỏi mẫu và ghi output vào runs/buoi1.txt
.\.venv\Scripts\python scripts/run_buoi1.py
```

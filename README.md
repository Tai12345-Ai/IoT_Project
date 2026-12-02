# ClassTwin

Digital Twin phòng học thông minh (nhóm AUREN, IT4735).

## Chạy toàn hệ thống

Cần Docker Desktop và Python 3.

```
python scripts/start.py
```

Lần đầu, script tạo `.env` với mật khẩu ngẫu nhiên rồi chạy `docker compose up -d --build`.
Mở http://localhost:8000, tài khoản `admin` hoặc `viewer`, mật khẩu trong `.env`. Tài liệu API: http://localhost:8000/docs.

- Demo nhanh: đặt `T_HOLD_S=30`, `T_EMPTY_S=60`, `T_GRACE_S=30` trong `.env`, đặt `SIM_SCENARIO=vacant` hoặc `occupied` để chọn kịch bản, rồi chạy lại lệnh trên.
- Phục vụ NTP cho node thật: `docker compose --profile ntp up -d ntp` (cổng UDP 123).
- Dừng: `docker compose stop`.
- Mạch mô phỏng ESP32 trên Wokwi: `python scripts/wokwi.py build`, xem [firmware/README.md](firmware/README.md).

## Kiểm thử

```
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements-dev.txt
cd backend && ../.venv/Scripts/python -m pytest          # đơn vị + API
cd .. && .venv/Scripts/python tests/stack_check.py       # tích hợp trên stack đang chạy
.venv/Scripts/python tests/scenarios.py restart          # restart server
.venv/Scripts/python tests/scenarios.py broker           # mất broker
```

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `backend/app` | Core: ingest, Twin, luật (`domain/`), phân tích, lệnh, API |
| `web` | Dashboard HTML/JS + Chart.js |
| `simulator` | Node ảo; mọi bản tin mang cờ `sim` và hiện nhãn MÔ PHỎNG |
| `infra` | Mosquitto (TLS 8883, tài khoản và ACL từng node), NTP |
| `docs` | Tài liệu thiết kế (`design/`), linh kiện và đấu nối, nhật ký lỗi, khảo sát |
| `firmware` | Firmware ESP32-C3 bản mô phỏng Wokwi (node Z1) |
| `scripts` | Khởi động hệ thống, biên dịch firmware, cầu nối Wokwi |
| `tests` | Kiểm thử tích hợp và kịch bản sự cố trên stack đang chạy |

## Tài liệu

| Tài liệu | Tệp |
|---|---|
| Báo cáo tổng hợp (phân tích và thiết kế) | [docs/design/ClassTwin_BaoCaoTongHop.pdf](docs/design/ClassTwin_BaoCaoTongHop.pdf) |
| SRS | [docs/design/ClassTwin_SRS.pdf](docs/design/ClassTwin_SRS.pdf) |
| SDD (gồm hiện trạng và kết quả kiểm thử) | [docs/design/ClassTwin_SDD.pdf](docs/design/ClassTwin_SDD.pdf) |
| BOM và phân tích khả thi | [docs/design/ClassTwin_BOM_KhaThi.pdf](docs/design/ClassTwin_BOM_KhaThi.pdf) |
| PMP | [docs/design/ClassTwin_PMP.pdf](docs/design/ClassTwin_PMP.pdf) |
| Linh kiện cần mua, đấu nối | [docs/hardware/mua-linh-kien.md](docs/hardware/mua-linh-kien.md) |
| Nhật ký lỗi | [docs/bug-log.md](docs/bug-log.md) |

Mã nguồn LaTeX nằm trong `docs/design/latex`. Biên dịch bằng `pdflatex` (chạy 3 lần) với từng tệp `main.tex`, `srs.tex`, `sdd.tex`, `bom.tex`, `pmp.tex`.

## Trạng thái (02/12/2026)

Đã chạy trên Docker với **node giả lập**: FR-02 đến FR-11 (FR-12 một phần: nhật ký chưa lọc theo thời gian), đăng nhập Admin/Viewer, MQTT TLS và ACL, mô hình CO2.
Firmware đã chạy trên Wokwi (đọc cảm biến ảo, gửi bản tin MQTT); luồng Wokwi → dashboard qua cầu nối **chưa kiểm chứng**.
**Chưa có:** trình đọc cảm biến cho board thật, đo trên phần cứng thật (FR-01, NFR-01/02 thật), chạy thử 7 ngày, HTTPS cho dashboard (hiện HTTP trong LAN riêng), kịch bản tải đột biến.

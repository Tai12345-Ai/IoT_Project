# Firmware node ClassTwin (bản mô phỏng Wokwi, node Z1)

Cùng hợp đồng dữ liệu MQTT v1 với `simulator/node.py`. Mọi bản tin mang cờ `sim=true`.

## Linh kiện thay thế trên mạch ảo

| Thiết kế thật | Trên Wokwi | GPIO |
|---|---|---|
| AHT20 (I2C) | DHT22 | 6 |
| BH1750 (I2C) | Module quang trở | 1 |
| MH-Z19 (UART) | Biến trở trượt, 400–2000 ppm | 3 |
| PIR HC-SR501 | PIR ảo | 10 |
| LED đèn | LED vàng | 5 |
| Quạt 5 V + S8050 | LED xanh dương | 0 |
| Nút BOOT | Nút bấm đỏ | 9 |
| LED trạng thái | LED xanh lá (sáng: đã nối MQTT; nháy: mất kết nối) | 8 |

LED ảo không chiếu vào quang trở ảo nên code cộng 3 lux cho mỗi 1 % đèn.
Trình đọc AHT20, BH1750, MH-Z19 cho board thật **chưa viết** (thay `src/sensors_wokwi.cpp`).

## Chạy

1. Biên dịch (cần Docker): `python scripts/wokwi.py build`.
   Lần đầu tạo `include/secrets.h` chứa tiền tố topic ngẫu nhiên.
2. Cài extension **Wokwi Simulator** trong VS Code, F1 → `Wokwi: Request a new License` (cần tài khoản Wokwi).
3. VS Code → Open Folder → `classtwin/firmware`, F1 → `Wokwi: Start Simulator`.

Sửa code xong phải biên dịch lại rồi khởi động lại mô phỏng.

## Nối với server của nhóm

Bản Wokwi miễn phí không vào được mạng trên máy, nên đi vòng:

```
Wokwi  <->  broker công cộng (broker.hivemq.com:1883, không mã hóa)  <->  scripts/wokwi.py bridge  <->  broker của nhóm
```

1. Trong `.env` đổi thành `SIM_NODES=node-z2,node-z3`, chạy `python scripts/start.py`.
2. `.venv/Scripts/python scripts/wokwi.py bridge` (giữ cửa sổ này mở).
3. Khởi động mô phỏng Wokwi.

Dùng xong: Ctrl+C, trả `SIM_NODES` về đủ ba node, chạy lại `start.py`.

**Rủi ro:** ai biết tiền tố topic đều đọc và gửi được bản tin trên broker công cộng, gồm cả bản tin giả
mạo node-z1. Cầu nối chỉ dùng tài khoản node-z1 nên bản tin lạ không đi quá quyền của node này.
Chỉ chạy cầu nối khi đang thử, chỉ với dữ liệu mô phỏng.

## Kịch bản thử

| Thao tác trên Wokwi | Kết quả mong đợi |
|---|---|
| Bấm vào PIR → Simulate motion | Zone Z1 có người, đèn bật theo mode |
| Kéo biến trở CO2 lên trên 1000 ppm (đang có người) | LED quạt bật |
| Tăng nhiệt độ DHT22 từ 28 °C (đang có người) | LED quạt bật |
| Tăng lux của quang trở lên cao | Đèn giảm về mức "trời sáng" |
| Bấm nút đỏ | Server đảo đèn (lệnh thủ công) |
| Gõ `x` trong Serial Monitor | Mất mạng: sau 60 s tự điều khiển, mẫu được đệm; gõ `x` lần nữa để gửi bù |

Để nguyên cảm biến ảo lâu, server sẽ báo nghi **kẹt cảm biến** (nhiệt/ẩm sau 30 mẫu giống nhau,
CO2 sau 60 mẫu) vì giá trị ảo không có nhiễu. Thay đổi thanh trượt để hết.

## Tình trạng kiểm chứng (02/12/2026)

- Biên dịch đạt (RAM 12 %, Flash 61 %).
- Cầu nối đã thử hai chiều với một broker tạm trên máy.
- Đã chạy trên Wokwi for VS Code: nối MQTT, đồng bộ giờ, gửi telemetry và state.
- **Chưa kiểm chứng:** luồng Wokwi → dashboard qua cầu nối, nhận lệnh, PIR, nút bấm, chế độ mất mạng.
- **Cần đối chiếu:** giá trị lux đọc được (398) khác mức mặc định trong sơ đồ (220).

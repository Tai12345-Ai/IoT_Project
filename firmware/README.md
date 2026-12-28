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
Bo thật dùng `src/sensors_z1.cpp` và `src/sensors_z2.cpp`, xem mục "Bo thật (Z1, Z2)".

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

## Bo thật (Z1, Z2)

ESP32-C3 SuperMini, nối thẳng broker của nhóm qua TLS 8883, bản tin mang `sim=false`.

1. Trong `.env` bỏ node thật khỏi `SIM_NODES` (cả hai bo thật: `SIM_NODES=node-z3`), chạy `python scripts/start.py`.
2. `python scripts/node.py`: nhập Wi-Fi 2,4 GHz, tạo `include/secrets_node.h` (không commit).
   Đổi Wi-Fi hoặc IP máy chủ thì chạy lại lệnh này rồi nạp lại.
3. Trong thư mục `firmware`: `pio run -e node-z1 -t upload` hoặc `-e node-z2`. Cắm cả hai bo thì thêm `--upload-port COMx`.

- **CO2 là HC8** (mạch in "CO2-C8 V4", mua dưới tên MH-Z19C): cùng chân nhưng khác giao thức, thư viện MH-Z19 không đọc được.
- **Z2 đo sáng bằng quang trở**, gửi `light_pct` (0 % tối, 100 % sáng) theo điện áp, không phải lux.
- Chưa có AHT20 nên không gửi `temp_c`, `rh`; server điều khiển quạt chỉ theo CO2
  (bật từ 1000 ppm, tắt từ 900 ppm).
- **Công suất phát Wi-Fi đặt 8,5 dBm**: ở mức tối đa, bo Z1 không vào được Wi-Fi điện thoại (mã lỗi 2, 0/5 lần),
  ở 8,5 dBm vào được 5/5 lần.
- Nên dùng router hoặc điện thoại phát Wi-Fi 2,4 GHz. Đo 27/12/2026 (100 gói ping): điện thoại, 8,5 dBm mất 6 %;
  Mobile hotspot của laptop, công suất tối đa mất 13–23 % và node hay phải nối lại.
- Mất broker thì mẫu được đệm kèm giờ NTP rồi gửi bù (`buffered=true`) khi nối lại.
- HC8 báo tới 6000 ppm khi vượt thang, firmware chặn ở 5000. Sau khi vượt thang số có thể kẹt (đã gặp khoảng 4300 ppm):
  ngắt nguồn node vài giây rồi cắm lại.
- **Cài đặt demo, không nằm trong mã:** `.env` đặt `TELEMETRY_S=2`, `FORECAST_MIN_SAMPLES=100`;
  tab Cấu hình đặt "Đèn % khi trời sáng" của Lecture là 25 và hiệu chuẩn lux khu Z1 là 0 (đo lại nếu dời cảm biến).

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

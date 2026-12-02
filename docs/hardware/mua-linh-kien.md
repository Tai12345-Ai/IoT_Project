# Linh kiện cần mua và cách đấu nối

## Danh sách mua

Giá khảo ngày 13/11/2026, chưa gồm ship. Link lấy từ bản khảo giá của nhóm; mở lại để xác nhận giá và phân loại.

| # | Linh kiện | SL | Tiền (đ) | Kiểm tra khi đặt | Link |
|---|---|---|---|---|---|
| 1 | ESP32-C3 SuperMini | 2 | 120.000 | Loại **đã hàn chân** | https://shopee.vn/product/325909359/44967730217 |
| 2 | Module AHT20 (I2C) | 2 | 52.000 | Có chân đã hàn; chạy 3,3 V | https://shopee.vn/product/411764387/24091536646 |
| 3 | PIR HC-SR501 | 2 | 44.202 | | https://shopee.vn/product/1505447321/27087938324 |
| 4 | Module BH1750 (khu 1) | 1 | 47.028 | Có chân đã hàn | https://shopee.vn/product/83038628/50369201416 |
| 5 | Module quang trở, có chân AO (khu 2) | 1 | 10.000 | Phải có chân **AO** | https://shopee.vn/product/59073322/6658437982 |
| 6 | MH-Z19 (NDIR CO2) | 1 | 468.641 | Xem mục dưới | https://shopee.vn/product/869927552/22057322136 |
| 7 | Quạt 5 V mini | 1 | 18.000 | Đúng phân loại **5 V** | https://shopee.vn/product/1590519724/44331253956 |
| 8 | LED 5 mm (gói) | 1 | 15.000 | | https://shopee.vn/product/129253617/5739257196 |
| 9 | Transistor S8050 (gói) | 1 | 10.000 | | https://shopee.vn/product/45922695/2361919658 |
| 10 | Breadboard 830 lỗ | 2 | 81.400 | | https://shopee.vn/product/325406709/23386661108 |
| 11 | Dây đực–đực 20 cm | 1 | 29.000 | | https://shopee.vn/product/183902009/6200119602 |
| 12 | Dây đực–cái 20 cm | 1 | ~25.000 | Chưa khảo giá | |
| 13 | Điện trở 220 Ω, 1 kΩ, 10 kΩ; diode 1N4007; tụ 470–1000 µF | – | ~20.000 | Chưa khảo giá | |
| | **Tổng** | | **~940.000** | Cộng ship ước tính 40–60k | |

Nếu giỏ hàng vượt 1 triệu: thay BH1750 bằng thêm một module quang trở (giảm khoảng 37k).

Cần có sẵn: laptop; 2 củ sạc 5 V (một cái từ 2 A); 2 cáp USB-C **truyền được dữ liệu**; router hoặc điện thoại phát Wi-Fi **2,4 GHz**; đồng hồ vạn năng (mượn được thì tốt).

## Trước khi mua MH-Z19

- Giá trên thị trường lệch rất rộng (khoảng 220k–787k). Hàng quá rẻ có thể là hàng cũ hoặc nhái.
- Hỏi người bán: đúng mã **MH-Z19C hoặc MH-Z19B**, có giao tiếp **UART**, đúng phân loại có giá đang xem, được đổi trả.
- Nếu không mua được ở mức khoảng 500k hoặc hàng không về trước 10/12: mua module ENS160 + AHT21 (khoảng 155k) và báo cáo rõ đó là **eCO2 ước tính**.

## Đấu nối

| Tín hiệu | GPIO | Node Z1 | Node Z2 | Ghi chú |
|---|---|---|---|---|
| I2C SDA | 6 | AHT20, BH1750 | AHT20 | Cấp 3,3 V |
| I2C SCL | 7 | AHT20, BH1750 | AHT20 | |
| UART RX (nối TX của cảm biến) | 4 | MH-Z19 | – | MH-Z19 cấp 5 V, mức tín hiệu 3,3 V |
| UART TX (nối RX của cảm biến) | 3 | MH-Z19 | – | |
| PIR OUT | 10 | HC-SR501 | HC-SR501 | Cấp 5 V |
| LDR AO | 1 | – | Quang trở | Module cấp 3,3 V |
| LED đèn (PWM) | 5 | LED + 220 Ω | LED + 220 Ω | |
| Quạt | 0 | 1 kΩ → cực B S8050 | LED + 220 Ω | B kéo xuống GND qua 10 kΩ |
| Nút bấm | 9 | Nút BOOT có sẵn | như Z1 | Không giữ khi cấp nguồn |
| LED trạng thái | 8 | Có sẵn trên board | như Z1 | |

- Quạt nối giữa 5 V và cực C của S8050, cực E xuống GND, diode 1N4007 song song quạt (vạch về phía 5 V).
- Tụ 470–1000 µF giữa 5 V và GND trên mỗi breadboard, đúng cực. Mọi GND nối chung trong một node.
- Không dùng điện 220 V.

## Hiệu chuẩn sau khi lắp

1. **Ánh sáng:** che nguồn sáng ngoài càng nhiều càng tốt, đọc cảm biến khi LED tắt và khi LED 100%. Hiệu số là "hệ số hiệu chuẩn", nhập ở tab Cấu hình. Bỏ qua bước này đèn có thể dao động (BUG-004).
2. **CO2:** làm nóng ít nhất 3 phút. MH-Z19 tự hiệu chỉnh nền (ABC) giả định mỗi ngày có lúc CO2 về khoảng 400 ppm; đặt ở phòng được thông gió hằng ngày hoặc tắt ABC theo datasheet đúng mã đã mua.
3. **PIR:** chờ khoảng 1 phút sau khi cấp nguồn; chỉnh độ nhạy sao cho hai khu không thấy chuyển động của nhau.

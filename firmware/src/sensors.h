// Giao diện cảm biến. Board thật cần một file cài đặt khác (AHT20, BH1750, MH-Z19).
#pragma once

struct Readings {
  float temp_c;   // NAN nếu đọc lỗi
  float rh;
  float co2_ppm;
  float lux;
};

void sensorsBegin();
Readings sensorsRead(int lightPercent);

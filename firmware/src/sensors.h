// Giao diện cảm biến. Wokwi: sensors_wokwi.cpp. Bo thật: sensors_z1.cpp, sensors_z2.cpp.
#pragma once

struct Readings {
  float temp_c;   // NAN nếu đọc lỗi
  float rh;
  float co2_ppm;
  float lux;
  float light_pct;  // ánh sáng tương đối 0..100, cho node chỉ có quang trở
};

void sensorsBegin();
void sensorsPoll();  // gọi trong mỗi vòng loop
Readings sensorsRead(int lightPercent);

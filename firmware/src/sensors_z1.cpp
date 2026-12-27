// Cảm biến trên bo thật Z1: BH1750 (I2C) và CO2 HC8 (UART). Chưa có cảm biến nhiệt/ẩm.
#include <Arduino.h>
#include <Wire.h>

#include "config.h"
#include "sensors.h"

static const uint8_t BH1750 = 0x23;
static const uint32_t CO2_STALE_MS = 5000;
static const float CO2_MAX_PPM = 5000;  // server coi số lớn hơn là lỗi cảm biến; HC8 có thể trả tới 6000

static float co2Ppm = NAN;
static uint32_t co2At = 0;

static bool startBh1750() {
  Wire.beginTransmission(BH1750);
  Wire.write(0x10);  // đo liên tục, độ phân giải 1 lux
  return Wire.endTransmission() == 0;
}

static float readLux() {
  if (Wire.requestFrom(BH1750, static_cast<uint8_t>(2)) != 2) {
    startBh1750();  // vừa cắm lại hoặc mất nguồn: lần đọc sau sẽ có số
    return NAN;
  }
  uint16_t raw = Wire.read() << 8;
  raw |= Wire.read();
  return raw / 1.2f;
}

// HC8 (mạch in "CO2-C8 V4", bán như MH-Z19C nhưng khác giao thức) tự gửi mỗi giây 16 byte:
// 42 4D ..., CO2 ở byte 6-7, byte 15 là tổng 15 byte đầu.
static void pollCo2() {
  static uint8_t f[16];
  static int n = 0;
  while (Serial1.available()) {
    f[n] = Serial1.read();
    if ((n == 0 && f[0] != 0x42) || (n == 1 && f[1] != 0x4D)) {
      n = 0;
      continue;
    }
    if (++n < 16) continue;
    n = 0;
    uint8_t sum = 0;
    for (int i = 0; i < 15; i++) sum += f[i];
    if (sum != f[15]) continue;
    co2Ppm = min(f[6] * 256.0f + f[7], CO2_MAX_PPM);
    co2At = millis();
  }
}

void sensorsBegin() {
  Wire.begin(PIN_SDA, PIN_SCL, 100000);
  Wire.setTimeOut(50);
  startBh1750();
  Serial1.begin(9600, SERIAL_8N1, PIN_CO2_RX, -1);
}

void sensorsPoll() { pollCo2(); }

Readings sensorsRead(int) {
  pollCo2();
  bool fresh = !isnan(co2Ppm) && millis() - co2At < CO2_STALE_MS;
  return {NAN, NAN, fresh ? co2Ppm : NAN, readLux(), NAN};
}

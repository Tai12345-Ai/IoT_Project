// Cảm biến trên bo thật Z2: module quang trở (AO, cấp 3,3 V). Chưa có cảm biến nhiệt/ẩm.
#include <Arduino.h>

#include "config.h"
#include "sensors.h"

// Càng tối điện áp AO càng cao; ADC bão hòa ở khoảng 2890 mV nên lấy đó làm mốc 0 %.
static const float LDR_DARK_MV = 2890.0f;

void sensorsBegin() {}
void sensorsPoll() {}

Readings sensorsRead(int) {
  uint32_t sum = 0;
  for (int i = 0; i < 32; i++) {  // lấy trung bình khoảng 16 ms để bớt nhiễu do đèn PWM
    sum += analogReadMilliVolts(PIN_LDR);
    delayMicroseconds(500);
  }
  float pct = 100.0f * (1.0f - sum / 32.0f / LDR_DARK_MV);
  return {NAN, NAN, NAN, NAN, constrain(pct, 0.0f, 100.0f)};
}

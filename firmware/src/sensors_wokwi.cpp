// Cảm biến trên mạch Wokwi. Các linh kiện thay thế: xem firmware/README.md.
#include <Arduino.h>
#include <DHTesp.h>

#include "config.h"
#include "sensors.h"

static DHTesp dht;

// LED ảo không chiếu vào quang trở ảo, nên cộng phần sáng do đèn tạo ra bằng code.
// 3 lux cho mỗi 1 % khớp hệ số hiệu chuẩn 300 lux mà server đang đặt cho node mô phỏng.
static const float OWN_LIGHT_LUX_PER_PERCENT = 3.0f;

static float readLux() {
  // Công thức của Wokwi (gamma 0.7, RL10 50), đổi sang ADC 12 bit, 3.3 V.
  float voltage = analogRead(PIN_LDR) / 4095.0f * 3.3f;
  if (voltage >= 3.29f) return 0.0f;
  if (voltage <= 0.01f) return 65535.0f;
  float resistance = 2000.0f * voltage / (1.0f - voltage / 3.3f);
  float lux = powf(50.0f * 1000.0f * powf(10.0f, 0.7f) / resistance, 1.0f / 0.7f);
  return isfinite(lux) ? constrain(lux, 0.0f, 65535.0f) : 65535.0f;
}

void sensorsBegin() {
  dht.setup(PIN_DHT, DHTesp::DHT22);
  analogReadResolution(12);
}

void sensorsPoll() {}

Readings sensorsRead(int lightPercent) {
  TempAndHumidity air = dht.getTempAndHumidity();
  Readings r;
  r.temp_c = air.temperature;
  r.rh = air.humidity;
  r.co2_ppm = roundf(400.0f + analogRead(PIN_CO2_POT) / 4095.0f * 1600.0f);  // biến trở: 400..2000 ppm
  r.lux = min(65535.0f, readLux() + lightPercent * OWN_LIGHT_LUX_PER_PERCENT);
  r.light_pct = NAN;
  return r;
}

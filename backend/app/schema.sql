-- Mọi mốc thời gian là số nguyên mili giây, UTC.
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, pw_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin','viewer')), created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS rooms (
  id TEXT PRIMARY KEY, name TEXT NOT NULL,
  mode TEXT NOT NULL CHECK (mode IN ('lecture','presentation','group','empty')),
  mode_source TEXT NOT NULL, mode_changed_by TEXT, mode_changed_at INTEGER NOT NULL,
  auto_paused_until INTEGER, volume_m3 REAL NOT NULL, outdoor_co2_ppm REAL NOT NULL DEFAULT 420);
CREATE TABLE IF NOT EXISTS zones (
  id TEXT PRIMARY KEY, room_id TEXT NOT NULL REFERENCES rooms(id), name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('front','middle','back')), position INTEGER NOT NULL,
  light_gain_lux REAL NOT NULL DEFAULT 0, light_gain_pct REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS nodes (
  id TEXT PRIMARY KEY, zone_id TEXT NOT NULL REFERENCES zones(id),
  kind TEXT NOT NULL CHECK (kind IN ('real','simulated')),
  status TEXT NOT NULL DEFAULT 'offline', last_seen INTEGER, boot_id TEXT, fw TEXT,
  uptime_s INTEGER, reset_reason TEXT, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS actuators (
  id TEXT PRIMARY KEY, node_id TEXT NOT NULL REFERENCES nodes(id),
  zone_id TEXT NOT NULL REFERENCES zones(id),
  type TEXT NOT NULL CHECK (type IN ('light','fan')), rated_power_w REAL NOT NULL,
  reported INTEGER, reported_at INTEGER, desired INTEGER, desired_source TEXT, desired_reason TEXT,
  override_value INTEGER, override_until INTEGER, override_by TEXT, last_change_at INTEGER);
-- Chỉ ghi thêm. Khóa chính (node_id, ts) vừa là chỉ mục truy vấn vừa khử trùng lặp.
CREATE TABLE IF NOT EXISTS telemetry (
  node_id TEXT NOT NULL REFERENCES nodes(id), ts INTEGER NOT NULL, zone_id TEXT NOT NULL,
  boot_id TEXT, seq INTEGER, received_at INTEGER NOT NULL,
  ts_source TEXT NOT NULL CHECK (ts_source IN ('device','server')),
  temp_c REAL, rh REAL, co2_ppm REAL, lux REAL, light_pct REAL, presence INTEGER,
  quality TEXT NOT NULL, buffered INTEGER NOT NULL DEFAULT 0, sim INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (node_id, ts)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_telemetry_zone_ts ON telemetry(zone_id, ts);
CREATE TRIGGER IF NOT EXISTS telemetry_append_only BEFORE UPDATE ON telemetry
BEGIN SELECT RAISE(ABORT, 'telemetry is append-only'); END;
CREATE TABLE IF NOT EXISTS thresholds (
  zone_id TEXT NOT NULL REFERENCES zones(id),
  metric TEXT NOT NULL CHECK (metric IN ('co2_ppm','temp_c','rh','lux','light_pct')),
  warn_hi REAL, crit_hi REAL, warn_lo REAL, crit_lo REAL,
  hysteresis REAL NOT NULL DEFAULT 0, confirm_samples INTEGER NOT NULL DEFAULT 3,
  confirm_s INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (zone_id, metric));
CREATE TABLE IF NOT EXISTS mode_policies (
  mode TEXT NOT NULL, zone_role TEXT NOT NULL,
  light_pct INTEGER NOT NULL CHECK (light_pct BETWEEN 0 AND 100),
  bright_light_pct INTEGER NOT NULL CHECK (bright_light_pct BETWEEN 0 AND 100),
  fan_on_c REAL, fan_on_co2 REAL, PRIMARY KEY (mode, zone_role));
CREATE TABLE IF NOT EXISTS alerts (
  id INTEGER PRIMARY KEY, zone_id TEXT, node_id TEXT, type TEXT NOT NULL, metric TEXT,
  severity TEXT NOT NULL CHECK (severity IN ('info','warning','critical')),
  message TEXT NOT NULL, value REAL,
  status TEXT NOT NULL CHECK (status IN ('open','acknowledged','closed')),
  opened_at INTEGER NOT NULL, ack_at INTEGER, ack_by TEXT, closed_at INTEGER);
CREATE INDEX IF NOT EXISTS ix_alerts_zone ON alerts(zone_id, opened_at);
CREATE INDEX IF NOT EXISTS ix_alerts_status ON alerts(status);
CREATE TABLE IF NOT EXISTS commands (
  cmd_id TEXT PRIMARY KEY, actuator_id TEXT NOT NULL REFERENCES actuators(id),
  node_id TEXT NOT NULL, value INTEGER NOT NULL, source TEXT NOT NULL, requested_by TEXT,
  created_at INTEGER NOT NULL, sent_at INTEGER NOT NULL, expires_at INTEGER NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL CHECK (status IN ('pending','ok','rejected','expired','timeout','superseded')),
  acked_at INTEGER, latency_ms INTEGER);
CREATE INDEX IF NOT EXISTS ix_commands_created ON commands(created_at);
CREATE INDEX IF NOT EXISTS ix_commands_actuator ON commands(actuator_id, created_at);
CREATE TABLE IF NOT EXISTS energy_events (
  id INTEGER PRIMARY KEY, zone_id TEXT NOT NULL, actuator_id TEXT NOT NULL,
  started_at INTEGER NOT NULL, ended_at INTEGER, rated_power_w REAL NOT NULL,
  energy_wh REAL NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_energy_started ON energy_events(started_at);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
  target TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS ix_audit_ts ON audit_log(ts);
CREATE TABLE IF NOT EXISTS node_events (
  id INTEGER PRIMARY KEY, node_id TEXT NOT NULL, ts INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('online','offline','boot')));
CREATE INDEX IF NOT EXISTS ix_node_events ON node_events(node_id, ts);
-- Bản tin bị từ chối: bằng chứng cho kịch bản dữ liệu hỏng.
CREATE TABLE IF NOT EXISTS ingest_rejects (
  id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, topic TEXT NOT NULL, reason TEXT NOT NULL, payload TEXT);

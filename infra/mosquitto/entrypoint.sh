#!/bin/sh
# Tạo CA, chứng chỉ broker, tài khoản và ACL từ biến môi trường rồi chạy Mosquitto.
set -eu
PKI=/mosquitto/pki
RUN=/mosquitto/run
mkdir -p "$PKI" "$RUN" /certs
: "${MQTT_CORE_PASSWORD:?thiếu MQTT_CORE_PASSWORD trong .env}"
: "${MQTT_NODES:?thiếu MQTT_NODES trong .env}"
ROOM="${ROOM_ID:-R101}"
SAN="DNS:mosquitto,DNS:localhost,IP:127.0.0.1,IP:${EDGE_HOST_IP:-127.0.0.1}"

if [ ! -f "$PKI/ca.crt" ]; then
  openssl req -x509 -newkey rsa:2048 -nodes -days 730 -subj "/CN=ClassTwin CA" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout "$PKI/ca.key" -out "$PKI/ca.crt"
fi
if [ ! -f "$PKI/server.crt" ] || [ "$(cat "$PKI/san" 2>/dev/null)" != "$SAN" ]; then
  openssl req -newkey rsa:2048 -nodes -subj "/CN=classtwin-broker" \
    -keyout "$PKI/server.key" -out "$PKI/server.csr"
  printf 'subjectAltName=%s\nextendedKeyUsage=serverAuth\n' "$SAN" > "$PKI/server.ext"
  openssl x509 -req -in "$PKI/server.csr" -CA "$PKI/ca.crt" -CAkey "$PKI/ca.key" -CAcreateserial \
    -days 730 -extfile "$PKI/server.ext" -out "$PKI/server.crt"
  printf '%s' "$SAN" > "$PKI/san"
fi
cp "$PKI/ca.crt" "$PKI/server.crt" "$PKI/server.key" "$RUN/"
cp "$PKI/ca.crt" /certs/ca.crt          # firmware cần CA công khai; khóa riêng không rời volume

rm -f "$RUN/passwd"; touch "$RUN/passwd"; chmod 600 "$RUN/passwd"
mosquitto_passwd -b "$RUN/passwd" core "$MQTT_CORE_PASSWORD"
printf 'user core\ntopic readwrite classtwin/#\ntopic read $SYS/#\n' > "$RUN/acl"

OLDIFS=$IFS; IFS=,
for entry in $MQTT_NODES; do
  node=${entry%%:*}; password=${entry#*:}
  mosquitto_passwd -b "$RUN/passwd" "$node" "$password"
  base="classtwin/v1/$ROOM/$node"
  {
    printf '\nuser %s\n' "$node"
    printf 'topic write %s/telemetry\ntopic write %s/state\ntopic write %s/event\n' "$base" "$base" "$base"
    printf 'topic write %s/status\ntopic write %s/cmd/ack\n' "$base" "$base"
    printf 'topic read %s/cmd\ntopic read %s/config\n' "$base" "$base"
  } >> "$RUN/acl"
done
IFS=$OLDIFS

chown -R mosquitto:mosquitto "$RUN" /mosquitto/data
chmod 600 "$RUN/server.key" "$RUN/acl"
exec "$@"

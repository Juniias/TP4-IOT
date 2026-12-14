#!/usr/bin/env bash
# Tests d'intégration TP4 : R1-R4 (non-régression minimale, à compléter par votre script TP3 T1-T7)
# + T9, T10, T11, T12, T13. T14 (isolation de la base) se fait à la main depuis un autre poste.
# Usage : MQTT_USER=iot-service MQTT_PASS=... bash tests/integration.sh
G=${GATEWAY:-http://localhost:8080}
pass=0; fail=0
ok()  { echo "[OK]   $1"; pass=$((pass+1)); }
ko()  { echo "[FAIL] $1 -> $2"; fail=$((fail+1)); }
code() { curl -s -o /tmp/tp4_body -m 8 -w "%{http_code}" "$@"; }

c=$(code "$G/api/v1/health"); [ "$c" = 200 ] && grep -q '"status":"ok"' /tmp/tp4_body && ok "R1 health ok" || ko "R1 health ok" "$c $(cat /tmp/tp4_body)"
c=$(code "$G/api/v1/devices"); [ "$c" = 200 ] && ok "R2 /devices 200" || ko "R2 /devices" "$c"
c=$(code "$G/api/v1/telemetry"); [ "$c" = 200 ] && ok "R3 /telemetry 200" || ko "R3 /telemetry" "$c"
c=$(code "$G/inconnu"); [ "$c" = 404 ] && ok "R4 route hors /api/v1 -> 404" || ko "R4 404" "$c"

# T9 historique brut, seq décroissant
c=$(code "$G/api/v1/raw?device_id=esp32-g01-01&start=-10m")
python3 - <<'P' && ok "T9 historique brut (200, count>0, seq décroissant)" || ko "T9" "$c $(head -c 200 /tmp/tp4_body)"
import json,sys
d=json.load(open("/tmp/tp4_body")); s=[p["seq"] for p in d["points"]]
sys.exit(0 if d["count"]>0 and s==sorted(s,reverse=True) else 1)
P
[ "$c" = 200 ] || ko "T9 code" "$c"

# T10 agrégats
c=$(code "$G/api/v1/aggregated?device_id=esp32-g01-01&start=-1h")
python3 - <<'P' && ok "T10 agrégats (200, ≥1 valeur/minute)" || ko "T10" "$c $(head -c 200 /tmp/tp4_body)"
import json,sys
d=json.load(open("/tmp/tp4_body")); t=[p["time"][:16] for p in d["points"]]
sys.exit(0 if d["count"]>0 and len(t)==len(set(t)) else 1)
P

# T11 paramètres invalides
c1=$(code "$G/api/v1/raw?device_id=esp32-g01-01&start=abc"); j1=$(cat /tmp/tp4_body)
c2=$(code "$G/api/v1/raw?device_id=esp32-g01-01&limit=100000"); j2=$(cat /tmp/tp4_body)
[ "$c1" = 400 ] && [ "$c2" = 422 ] && echo "$j1$j2" | grep -q '{' && ok "T11 start=abc -> 400, limit=100000 -> 422 (JSON)" || ko "T11" "$c1/$c2"

# T12 injection
c=$(code -G "$G/api/v1/raw" --data-urlencode 'device_id=") |> drop(columns:["x"]) //' --data-urlencode "start=-5m")
[ "$c" = 400 ] && ok "T12 injection -> 400" || ko "T12" "$c"
c=$(code "$G/api/v1/health"); [ "$c" = 200 ] && ok "T12b service toujours vivant" || ko "T12b" "$c"

# T5 (invalid) : message invalide -> invalid +1, aucun point
if command -v docker >/dev/null && [ -n "$MQTT_PASS" ]; then
  b=$(curl -s "$G/api/v1/metrics" | python3 -c 'import json,sys;print(json.load(sys.stdin)["invalid"])')
  docker compose exec -T mosquitto mosquitto_pub -u "${MQTT_USER:-iot-service}" -P "$MQTT_PASS" \
    -t "ufhb/m2ia/g01/bad-device/telemetry" -m '{"device_id":"bad-device","temperature":"abc"}'
  sleep 1
  a=$(curl -s "$G/api/v1/metrics" | python3 -c 'import json,sys;print(json.load(sys.stdin)["invalid"])')
  [ "$a" -gt "$b" ] && ok "R5 message invalide compté (invalid $b -> $a)" || ko "R5 invalid" "$b -> $a"
fi

# T13 base indisponible (destructif : arrête puis relance influxdb)
if [ "${WITH_T13:-1}" = 1 ]; then
  docker compose stop influxdb >/dev/null 2>&1; sleep 3
  c1=$(code "$G/api/v1/raw?device_id=esp32-g01-01&start=-1m"); b1=$(cat /tmp/tp4_body)
  c2=$(code "$G/api/v1/telemetry")
  c3=$(code "$G/api/v1/health"); b3=$(cat /tmp/tp4_body)
  [ "$c1" = 503 ] && echo "$b1" | grep -q storage_unavailable && [ "$c2" = 200 ] && [ "$c3" = 200 ] && echo "$b3" | grep -q degraded \
    && ok "T13 base arrêtée : /raw 503 JSON, /telemetry 200, /health degraded" || ko "T13" "$c1/$c2/$c3"
  docker compose start influxdb >/dev/null 2>&1
fi
echo "--- $pass OK, $fail FAIL (T14 : manuel) ---"; [ "$fail" = 0 ]

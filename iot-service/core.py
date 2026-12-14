"""Socle commun du service IoT (TP3 + TP4) : validation, état en mémoire, routes v1,
requêtes Flux paramétrées, client MQTT. La stratégie d'écriture (synchrone en v1,
file + lots en v2) est injectée par app_v1.py / app_v2.py.

NB : les routes TP3 (/devices, /telemetry, /telemetry/{id}) sont reconstruites d'après
l'énoncé ; si votre TP3 diffère, conservez votre version et reprenez les ajouts TP4.
"""
import json, logging, os, re, time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

import paho.mqtt.client as mqtt
from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

log = logging.getLogger("iot-service")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

ROOT = os.getenv("TOPIC_ROOT", "ufhb/m2ia/g01")
GROUPE = ROOT.rsplit("/", 1)[-1]
BUCKET_RAW = os.getenv("INFLUX_BUCKET_RAW", "iot_raw")
BUCKET_AGG = os.getenv("INFLUX_BUCKET_AGG", "iot_agg")

influx = InfluxDBClient(url=os.getenv("INFLUX_URL", "http://influxdb:8086"),
                        token=os.getenv("INFLUX_TOKEN"),
                        org=os.getenv("INFLUX_ORG", "ufhb"),
                        timeout=2000)          # ms : ne jamais bloquer indéfiniment
write_api = influx.write_api(write_options=SYNCHRONOUS)
query_api = influx.query_api()

metrics = {"received": 0, "invalid": 0, "written": 0, "write_errors": 0}
gauges: dict[str, Callable[[], int]] = {}      # ex. queue_depth (v2)
T0 = time.time()
state: dict[str, dict] = {}                    # dernière mesure par capteur (TP3)
status: dict[str, str] = {}                    # online / offline (LWT)

DEV_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
START_RE = re.compile(r"^-(\d{1,4})([smhd])$")
UNITS = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days"}


def parse_start(s: str) -> timedelta:
    m = START_RE.match(s)
    if not m:
        raise ValueError(s)
    return -timedelta(**{UNITS[m.group(2)]: int(m.group(1))})


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate(m) -> bool:
    return (isinstance(m, dict)
            and isinstance(m.get("device_id"), str) and bool(DEV_RE.match(m["device_id"]))
            and isinstance(m.get("seq"), int) and not isinstance(m["seq"], bool) and m["seq"] >= 0
            and _num(m.get("temperature")) and -40 <= m["temperature"] <= 85
            and _num(m.get("humidity")) and 0 <= m["humidity"] <= 100)


def make_point(m: dict, received_ns: int) -> Point:
    return (Point("environment")
            .tag("device_id", m["device_id"]).tag("groupe", GROUPE)
            .field("temperature", float(m["temperature"]))
            .field("humidity", float(m["humidity"]))
            .field("seq", int(m["seq"]))
            .time(received_ns, WritePrecision.NS))


# ----------------------------------------------------------------- MQTT
def build_mqtt(persist: Callable[[dict, int], None], *, client_id: Optional[str],
               clean_session: Optional[bool], qos: int) -> mqtt.Client:
    kw = {"client_id": client_id or ""}
    if clean_session is not None:
        kw["clean_session"] = clean_session
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, **kw)
    client.username_pw_set(os.getenv("MQTT_USER"), os.getenv("MQTT_PASS"))
    client.reconnect_delay_set(1, 8)

    def on_connect(c, userdata, flags, rc, props=None):
        log.info("MQTT connecté (rc=%s, session_present=%s)", rc, flags.session_present)
        c.subscribe([(f"{ROOT}/+/telemetry", qos), (f"{ROOT}/+/status", qos)])

    def on_message(c, userdata, msg):
        parts = msg.topic.split("/")
        if parts[-1] == "status":
            status[parts[-2]] = msg.payload.decode(errors="replace").strip()
            return
        if parts[-1] != "telemetry":
            return
        received_ns = time.time_ns()           # horodatage à la RÉCEPTION
        metrics["received"] += 1
        try:
            m = json.loads(msg.payload)
        except ValueError:
            m = None
        if not validate(m):
            metrics["invalid"] += 1            # compté, jamais écrit
            return
        state[m["device_id"]] = {**m, "received_at": datetime.now(timezone.utc).isoformat()}
        persist(m, received_ns)

    client.on_connect, client.on_message = on_connect, on_message
    return client


# ------------------------------------------------------------------ API
RAW_FLUX = '''
from(bucket: p_bucket)
  |> range(start: p_start)
  |> filter(fn: (r) => r._measurement == "environment" and r.device_id == p_dev)
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> sort(columns: ["_time"], desc: true)
  |> limit(n: p_limit)
'''
AGG_FLUX = RAW_FLUX.replace('"environment"', '"environment_1m"')
_META = {"result", "table", "_start", "_stop", "_time", "_measurement", "device_id", "groupe"}

ERR400 = {"description": "Paramètre invalide", "content": {"application/json": {
    "example": {"error": "invalid_parameter"}}}}
ERR503 = {"description": "Base time series indisponible", "content": {"application/json": {
    "example": {"error": "storage_unavailable"}}}}


def build_app(persist, *, client_id=None, clean_session=None, qos=0) -> FastAPI:
    client = build_mqtt(persist, client_id=client_id, clean_session=clean_session, qos=qos)

    @asynccontextmanager
    async def lifespan(app):
        client.connect_async(os.getenv("MQTT_HOST", "mosquitto"), int(os.getenv("MQTT_PORT", "1883")),
                             keepalive=30)
        client.loop_start()
        yield
        client.loop_stop()
        influx.close()

    app = FastAPI(title="API IoT UFHB", version="1.0.0",
                  description="API v1 de la plateforme IoT (TP3 + persistance TP4). "
                              "Accès uniquement via la Gateway NGINX (port 8080).",
                  lifespan=lifespan)

    # ---- routes TP3 (état en mémoire)
    @app.get("/api/v1/devices", summary="Capteurs connus et statut")
    def devices():
        ids = sorted(set(state) | set(status))
        return {"count": len(ids),
                "devices": [{"device_id": d, "status": status.get(d, "unknown")} for d in ids]}

    @app.get("/api/v1/telemetry", summary="Dernière mesure de chaque capteur (mémoire)")
    def telemetry():
        return {"count": len(state), "telemetry": list(state.values())}

    @app.get("/api/v1/telemetry/{device_id}", summary="Dernière mesure d'un capteur (mémoire)",
             responses={404: {"description": "Capteur inconnu"}})
    def telemetry_one(device_id: str):
        if device_id not in state:
            return JSONResponse(status_code=404, content={"error": "device_not_found"})
        return state[device_id]

    # ---- historique
    def history(flux: str, bucket: str, device_id: str, start: str, limit: int):
        try:
            if not DEV_RE.match(device_id):
                raise ValueError(device_id)
            since = parse_start(start)
        except ValueError:
            return JSONResponse(status_code=400, content={"error": "invalid_parameter"})
        try:   # paramètres liés : aucune concaténation de chaîne dans la requête Flux
            tables = query_api.query(flux, params={"p_bucket": bucket, "p_dev": device_id,
                                                    "p_start": since, "p_limit": limit})
        except Exception as e:
            log.warning("lecture InfluxDB échouée : %s", e)
            return JSONResponse(status_code=503, content={"error": "storage_unavailable"})
        points = []
        for t in tables:
            for r in t.records:
                p = {"time": r.get_time().isoformat()}
                p.update({k: v for k, v in r.values.items() if k not in _META})
                points.append(p)
        return {"device_id": device_id, "start": start, "count": len(points), "points": points}

    @app.get("/api/v1/raw", summary="Historique brut d'un capteur (plus récent d'abord)",
             responses={400: ERR400, 503: ERR503})
    def raw(device_id: str = Query(..., description="Identifiant du capteur", examples=["esp32-g01-01"]),
            start: str = Query("-15m", description="Fenêtre relative : -<n><s|m|h|d>", examples=["-10m"]),
            limit: int = Query(100, ge=1, le=1000, description="Nombre max de points (1-1000)")):
        return history(RAW_FLUX, BUCKET_RAW, device_id, start, limit)

    @app.get("/api/v1/aggregated", summary="Moyennes par minute (bucket iot_agg, 90 j)",
             responses={400: ERR400, 503: ERR503})
    def aggregated(device_id: str = Query(..., description="Identifiant du capteur", examples=["esp32-g01-01"]),
                   start: str = Query("-24h", description="Fenêtre relative : -<n><s|m|h|d>", examples=["-1h"]),
                   limit: int = Query(1440, ge=1, le=10000, description="Nombre max de points (1-10000)")):
        return history(AGG_FLUX, BUCKET_AGG, device_id, start, limit)

    @app.get("/api/v1/metrics", summary="Compteurs du service")
    def get_metrics():
        return {**metrics, **{k: f() for k, f in gauges.items()}, "uptime_s": round(time.time() - T0, 1)}

    @app.get("/api/v1/health", summary="Santé du service (ok | degraded)")
    def health():
        mqtt_ok, db_ok = client.is_connected(), influx.ping()
        return {"status": "ok" if (mqtt_ok and db_ok) else "degraded",
                "mqtt_connected": mqtt_ok, "influx_ok": db_ok}

    return app

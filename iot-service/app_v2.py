"""v2 (Partie 7) : file bornée + écriture par lots + retry/backoff + session MQTT persistante."""
import collections, os, queue, threading, time

import core
from core import log, metrics, gauges, write_api, BUCKET_RAW, GROUPE, make_point, build_app

BUF: queue.Queue = queue.Queue(maxsize=int(os.getenv("BUFFER_MAX", "20000")))   # file BORNÉE
BATCH = 500
MAX_RETRIES = int(os.getenv("WRITE_MAX_RETRIES", "12"))   # ≈ 71 s cumulées avec le backoff plafonné à 8 s
metrics.update({"dropped": 0, "duplicates": 0})
gauges["queue_depth"] = BUF.qsize                          # TODO 10

# QoS 1 => redélivrance possible : on écarte un message déjà vu (même device, seq ET uptime_ms,
# pour ne pas confondre avec un redémarrage de l'ESP32 qui remet seq à 0).
_SEEN_MAX = 100_000
_seen: collections.OrderedDict = collections.OrderedDict()


def _duplicate(m: dict) -> bool:
    key = (m["device_id"], m["seq"], m.get("uptime_ms"))
    if key in _seen:
        return True
    _seen[key] = None
    if len(_seen) > _SEEN_MAX:
        _seen.popitem(last=False)
    return False


def persist(m: dict, received_ns: int) -> None:
    if _duplicate(m):
        metrics["duplicates"] += 1
        return
    p = make_point(m, received_ns)
    try:
        BUF.put_nowait(p)                       # ne bloque jamais le thread MQTT
    except queue.Full:                          # TODO 8 : on sacrifie le point le plus ANCIEN
        try:
            BUF.get_nowait()
        except queue.Empty:
            pass
        try:
            BUF.put_nowait(p)
        except queue.Full:                      # course extrême : on perd le nouveau point
            pass
        metrics["dropped"] += 1


def writer() -> None:
    while True:
        batch = [BUF.get()]                     # attend au moins un point
        while len(batch) < BATCH:
            try:
                batch.append(BUF.get(timeout=0.2))
            except queue.Empty:
                break
        backoff, attempt = 0.5, 0
        while True:
            try:
                write_api.write(bucket=BUCKET_RAW, record=batch)
                metrics["written"] += len(batch)
                break
            except Exception as e:
                metrics["write_errors"] += 1
                attempt += 1
                if attempt >= MAX_RETRIES:      # TODO 9 : essais bornés, puis abandon du lot (compté)
                    metrics["dropped"] += len(batch)
                    log.error("lot de %d points abandonné après %d essais (%s)", len(batch), attempt, e)
                    break
                log.warning("lot de %d points non écrit (%s), essai %d/%d dans %.1f s",
                            len(batch), e, attempt, MAX_RETRIES, backoff)
                time.sleep(backoff)
                backoff = min(backoff * 2, 8.0)  # backoff exponentiel plafonné


threading.Thread(target=writer, daemon=True, name="influx-writer").start()

# Session persistante : identifiant FIXE + clean_session=False + QoS 1
app = build_app(persist, client_id=f"iot-service-{GROUPE}", clean_session=False, qos=1)

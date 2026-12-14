"""v1 (Parties 2 à 4) : écriture SYNCHRONE depuis le thread MQTT, une requête HTTP par point."""
import core
from core import log, metrics, write_api, BUCKET_RAW, make_point, build_app


def persist(m: dict, received_ns: int) -> None:
    try:
        write_api.write(bucket=BUCKET_RAW, record=make_point(m, received_ns))
        metrics["written"] += 1
    except Exception as e:                      # base absente, timeout, 4xx...
        metrics["write_errors"] += 1
        log.warning("écriture InfluxDB échouée : %s", e)


# Session MQTT du TP3 inchangée (clean session, QoS 0)
app = build_app(persist, client_id=None, clean_session=None, qos=0)

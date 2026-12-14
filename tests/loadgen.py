#!/usr/bin/env python3
"""Générateur de charge MQTT : flotte de capteurs virtuels (TP4).
Usage : python tests/loadgen.py --password <mdp> --run b10 --rate 10 --duration 60
"""
import argparse, json, os, random, time
import paho.mqtt.client as mqtt

ap = argparse.ArgumentParser()
ap.add_argument("--host", default="localhost")
ap.add_argument("--port", type=int, default=1883)
ap.add_argument("--user", default="loadgen")
ap.add_argument("--password", required=True)
ap.add_argument("--groupe", default="g01")
ap.add_argument("--run", required=True, help="identifiant de campagne : b10, b20, d1...")
ap.add_argument("--devices", type=int, default=10)
ap.add_argument("--rate", type=float, default=10.0, help="messages/s (total)")
ap.add_argument("--duration", type=int, default=60, help="secondes")
ap.add_argument("--qos", type=int, default=0, choices=[0, 1])
ap.add_argument("--outdir", default="resultats")
a = ap.parse_args()

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"loadgen-{a.run}")
c.username_pw_set(a.user, a.password)
c.max_inflight_messages_set(200)
c.connect(a.host, a.port, keepalive=30)
c.loop_start()

devices = [f"load-{a.run}-{i:02d}" for i in range(a.devices)]
seq = {d: 0 for d in devices}
n_total = int(a.rate * a.duration)
period = 1.0 / a.rate
pending, late = [], 0
t_start = time.time()
t0 = time.perf_counter()
for k in range(n_total):
    delay = t0 + k * period - time.perf_counter()   # cadence fixe, sans dérive
    if delay > 0:
        time.sleep(delay)
    else:
        late += 1
    d = devices[k % len(devices)]
    seq[d] += 1
    msg = {"device_id": d, "seq": seq[d],
           "temperature": round(random.uniform(24, 34), 1),
           "humidity": round(random.uniform(40, 90), 1),
           "unit": "C", "uptime_ms": int(time.time() * 1000) % 2147483647}
    info = c.publish(f"ufhb/m2ia/{a.groupe}/{d}/telemetry", json.dumps(msg), qos=a.qos)
    if a.qos:
        pending.append(info)
elapsed = time.perf_counter() - t0
for info in pending:                                 # QoS 1 : attendre les PUBACK
    info.wait_for_publish(timeout=5)
time.sleep(0.5)
c.loop_stop()
c.disconnect()

report = {"run": a.run, "sent": n_total, "elapsed_s": round(elapsed, 2),
          "rate_demande": a.rate, "rate_effectif": round(n_total / elapsed, 1),
          "envois_en_retard": late, "qos": a.qos, "devices": a.devices,
          "start_epoch": round(t_start, 1), "last_seq": seq}
print(json.dumps(report, indent=2))
os.makedirs(a.outdir, exist_ok=True)
with open(os.path.join(a.outdir, f"loadgen_{a.run}.json"), "w") as f:
    json.dump(report, f, indent=2)
if late > 0.01 * n_total:
    print(f"ATTENTION : {late} envois en retard -> campagne INVALIDE (goulot = générateur)")

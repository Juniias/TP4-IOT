#!/usr/bin/env bash
# Partie 1 + 3.2 : buckets, jeton restreint, tâche. À lancer à la racine du projet.
set -euo pipefail
dc="docker compose exec -T influxdb"
$dc influx bucket list --org ufhb
$dc influx bucket create --org ufhb -n iot_agg -r 90d || echo "(iot_agg existe déjà)"
RAW_ID=$($dc influx bucket list --org ufhb --name iot_raw --hide-headers | awk '{print $1}')
AGG_ID=$($dc influx bucket list --org ufhb --name iot_agg --hide-headers | awk '{print $1}')
echo "== Jeton du service (à copier dans INFLUX_SERVICE_TOKEN) =="
$dc influx auth create --org ufhb --description "iot-service" \
  --write-bucket "$RAW_ID" --read-bucket "$RAW_ID" --read-bucket "$AGG_ID"
echo "== Tâche de sous-échantillonnage =="
$dc influx task create --org ufhb --file /tasks/downsample_1m.flux
$dc influx task list --org ufhb

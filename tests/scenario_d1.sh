#!/usr/bin/env bash
# Panne de la base sous charge. Lancer la sonde dans un autre terminal :
#   bash tests/sonde.sh | tee resultats/sonde_d1.log
RUN=${RUN:-d1}
python tests/loadgen.py --password "$LOADGEN_PASS" --run "$RUN" --rate 50 --duration 120 ${QOS:+--qos $QOS} &
sleep 30; echo "$(date +%T) STOP influxdb";  docker compose stop influxdb
sleep 30; echo "$(date +%T) START influxdb"; docker compose start influxdb
wait; echo "$(date +%T) fin de l'injection"

#!/usr/bin/env bash
# Panne du service IoT (20 s) sous charge. Sonde : bash tests/sonde.sh | tee resultats/sonde_d2.log
RUN=${RUN:-d2}
python tests/loadgen.py --password "$LOADGEN_PASS" --run "$RUN" --rate 50 --duration 120 ${QOS:+--qos $QOS} &
sleep 30; echo "$(date +%T) STOP iot-service";  docker compose stop iot-service
sleep 20; echo "$(date +%T) START iot-service"; docker compose start iot-service
wait; echo "$(date +%T) fin de l'injection"

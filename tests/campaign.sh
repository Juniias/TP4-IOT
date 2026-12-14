#!/usr/bin/env bash
# Campagne de montée en charge : MQTT (60 s) + k6 simultanés, docker stats, /metrics avant/après, comptage.
# Usage : LOADGEN_PASS=... bash tests/campaign.sh b50 50 [qos]
RUN=${1:?run}; RATE=${2:?msg/s}; QOS=${3:-0}
mkdir -p resultats
curl -s localhost:8080/api/v1/metrics > "resultats/metrics_${RUN}_avant.json"
( for i in $(seq 1 70); do date +%T; docker stats --no-stream --format '{{.Name}} cpu={{.CPUPerc}} mem={{.MemUsage}}'; sleep 1; done ) > "resultats/stats_${RUN}.txt" &
python tests/loadgen.py --password "$LOADGEN_PASS" --run "$RUN" --rate "$RATE" --duration 60 --qos "$QOS" > /dev/null &
bash tests/k6.sh "$RUN" 300 > /dev/null
wait
sleep 30
curl -s localhost:8080/api/v1/metrics > "resultats/metrics_${RUN}_apres.json"
docker compose logs --no-log-prefix --tail 400 gateway > "resultats/nginx_${RUN}.log" 2>&1
bash tests/count_run.sh "$RUN" | tee "resultats/count_${RUN}.txt"

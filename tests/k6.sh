#!/usr/bin/env bash
# Usage : bash tests/k6.sh <run> [N]   -> resultats/k6_<run>.txt
RUN=${1:?run}; N=${2:-300}
docker run --rm -i --add-host=host.docker.internal:host-gateway -e N="$N" \
  grafana/k6:0.49.0 run - < tests/api_load.js | tee "resultats/k6_${RUN}.txt"

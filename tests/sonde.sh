#!/usr/bin/env bash
# Une requête par seconde, horodatée : "HH:MM:SS code temps_s"
while true; do
  printf "%s " "$(date +%T)"
  curl -s -o /dev/null -m 5 -w "%{http_code} %{time_total}\n" \
    "http://localhost:8080/api/v1/raw?device_id=esp32-g01-01&start=-1m&limit=10"
  sleep 1
done

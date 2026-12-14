#!/usr/bin/env bash
# Points stockés pour une campagne, doublons, et répartition par fenêtre de 10 s.
# Usage : bash tests/count_run.sh <run> [fenêtre, ex. -30m]
RUN=${1:?run}; WIN=${2:--30m}
q() { docker compose exec -T influxdb influx query --org ufhb --raw "$1" | grep -v '^#' | grep -v '^,result' | sed '/^$/d'; }
echo "== stockés (${RUN}) =="
q "from(bucket:\"iot_raw\") |> range(start: ${WIN}) |> filter(fn:(r)=> r._measurement==\"environment\" and r._field==\"seq\") |> filter(fn:(r)=> r.device_id =~ /^load-${RUN}-/) |> group() |> count()"
echo "== seq distincts (doublons si > stockés) =="
q "from(bucket:\"iot_raw\") |> range(start: ${WIN}) |> filter(fn:(r)=> r._field==\"seq\" and r.device_id =~ /^load-${RUN}-/) |> group(columns:[\"device_id\"]) |> unique(column:\"_value\") |> count() |> group() |> sum()"
echo "== par fenêtre de 10 s (0 = trou) =="
q "from(bucket:\"iot_raw\") |> range(start: ${WIN}) |> filter(fn:(r)=> r._field==\"seq\" and r.device_id =~ /^load-${RUN}-/) |> group() |> aggregateWindow(every: 10s, fn: count, createEmpty: true)" | tee "resultats/fenetres_${RUN}.csv"

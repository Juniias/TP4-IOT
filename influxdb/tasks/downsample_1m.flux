option task = {name: "downsample_1m", every: 1m, offset: 10s}

// offset 10s : on attend 10 s après la fin de la minute pour laisser arriver
// les points en retard (latence réseau, file du service) avant de calculer.

raw = from(bucket: "iot_raw")
    |> range(start: -task.every)
    |> filter(fn: (r) => r._measurement == "environment")
    |> filter(fn: (r) => r._field == "temperature" or r._field == "humidity")

// moyenne -> temperature, humidity
raw
    |> aggregateWindow(every: 1m, fn: mean, createEmpty: false)
    |> set(key: "_measurement", value: "environment_1m")
    |> to(bucket: "iot_agg", org: "ufhb")

// extension 3.2.4 : minimum -> temperature_min, humidity_min
raw
    |> aggregateWindow(every: 1m, fn: min, createEmpty: false)
    |> map(fn: (r) => ({r with _field: r._field + "_min"}))
    |> set(key: "_measurement", value: "environment_1m")
    |> to(bucket: "iot_agg", org: "ufhb")

// extension 3.2.4 : maximum -> temperature_max, humidity_max
raw
    |> aggregateWindow(every: 1m, fn: max, createEmpty: false)
    |> map(fn: (r) => ({r with _field: r._field + "_max"}))
    |> set(key: "_measurement", value: "environment_1m")
    |> to(bucket: "iot_agg", org: "ufhb")

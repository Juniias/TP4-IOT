# TP4 — Persistance time series, charge & résilience (kit)

Repart du dépôt TP3 : copier ces fichiers par-dessus (docker-compose.yml, nginx/, mosquitto.conf, iot-service/).
`iot-service/core.py` reconstruit les routes TP3 d'après l'énoncé : si votre TP3 diffère, gardez votre code TP3 et
reprenez-y les ajouts TP4 (persistance, routes `raw`/`aggregated`/`metrics`, `health`).

## Démarrage (Parties 0 à 3)
```bash
cp .env.example .env          # remplir les mots de passe ; INFLUX_ADMIN_TOKEN = openssl rand -hex 32
docker compose run --rm mosquitto mosquitto_passwd -b /mosquitto/config/passwd loadgen <mdp>
docker compose up -d influxdb mosquitto
bash influxdb/setup.sh        # iot_agg, jeton restreint (à copier dans .env), tâche downsample_1m
docker compose up -d --build
```
`APP_MODULE=app_v1` dans `.env` = service v1 (écriture synchrone, « avant »). `app_v2` = durci (« après »).
Changer la valeur puis `docker compose up -d --build iot-service`.

## Tests et campagnes
```bash
export LOADGEN_PASS=<mdp loadgen> MQTT_PASS=<mdp iot-service>
bash tests/integration.sh                 # R1-R5, T9-T13 (T13 arrête puis relance influxdb ; WITH_T13=0 pour l'éviter)
bash tests/campaign.sh b10 10             # idem b20 20, b50 50, s100 100, s200 200...
bash tests/k6.sh api300 300; bash tests/k6.sh api1000 1000     # API seule (5.3)
bash tests/sonde.sh | tee resultats/sonde_d1.log                # terminal 2
bash tests/scenario_d1.sh; bash tests/count_run.sh d1           # terminal 1 ; idem d2
QOS=1 RUN=hd1 bash tests/scenario_d1.sh                         # après durcissement (app_v2)
python tests/analyse.py                   # resultats/tableau.csv + graphes PNG
```
Hardening : `bash tests/campaign.sh h50 50 1` (QoS 1). Une campagne avec `envois_en_retard` élevé est invalide.
Prérequis poste : `pip install "paho-mqtt>=2.0" matplotlib`, Docker, Git Bash/WSL.
Les sorties brutes vont dans `resultats/` (à versionner). T14 : `curl http://<IP_LAN>:8086/health` depuis un autre poste.

## Non couvert
Bonus (réplication, `$share`) et scénario D3 : non implémentés.

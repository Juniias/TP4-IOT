@echo off
rem Usage : tests\campaign.bat RUN DEBIT_PAR_GENERATEUR NB_GENERATEURS MOT_DE_PASSE_LOADGEN [N_REQUETES_K6] [QOS]
rem Ex.   : tests\campaign.bat s100 50 2 monmdp     (2 generateurs de 50 msg/s = 100 msg/s)
set RUN=%1
set RATE=%2
set NGEN=%3
set PW=%4
set N=%5
set QOS=%6
if "%N%"=="" set N=300
if "%QOS%"=="" set QOS=0
if "%PW%"=="" (
  echo Usage : tests\campaign.bat RUN DEBIT_PAR_GENERATEUR NB_GENERATEURS MOT_DE_PASSE
  exit /b 1
)
if not exist resultats mkdir resultats
echo [1/6] redemarrage du service (compteurs a zero)
docker compose restart iot-service >nul
timeout /t 10 /nobreak >nul
curl -s localhost:8080/api/v1/metrics > resultats\metrics_%RUN%_avant.json
echo [2/6] lancement de %NGEN% generateur(s) de %RATE% msg/s pendant 60 s
for /l %%g in (1,1,%NGEN%) do start "gen%%g" /min cmd /c python tests\loadgen.py --password %PW% --run %RUN%%%g --rate %RATE% --duration 60 --qos %QOS%
timeout /t 20 /nobreak >nul
echo [3/6] docker stats pendant l'injection
docker stats --no-stream > resultats\stats_%RUN%_a.txt
echo [4/6] k6 (%N% requetes) pendant l'injection
docker run --rm -i --add-host=host.docker.internal:host-gateway -e N=%N% grafana/k6:0.49.0 run - < tests\api_load.js > resultats\k6_%RUN%.txt
docker stats --no-stream > resultats\stats_%RUN%_b.txt
echo [5/6] attente de la fin de l'injection + 30 s
timeout /t 65 /nobreak >nul
curl -s localhost:8080/api/v1/metrics > resultats\metrics_%RUN%_apres.json
docker compose exec -T influxdb influx query --org ufhb "from(bucket:\"iot_raw\") |> range(start: -30m) |> filter(fn:(r)=> r._field == \"seq\" and r.device_id =~ /^load-%RUN%[0-9]-/) |> group() |> count()" > resultats\count_%RUN%.txt
echo [6/6] RESULTATS
echo ===== generateurs =====
for /l %%g in (1,1,%NGEN%) do type resultats\loadgen_%RUN%%%g.json
echo ===== points stockes =====
type resultats\count_%RUN%.txt
echo ===== metrics avant / apres =====
type resultats\metrics_%RUN%_avant.json
echo.
type resultats\metrics_%RUN%_apres.json
echo.
echo ===== docker stats (pendant) =====
type resultats\stats_%RUN%_a.txt
echo ===== k6 =====
type resultats\k6_%RUN%.txt
@echo off
rem Panne controlee sous charge (50 msg/s, 120 s).
rem Usage : tests\scenario.bat CIBLE DUREE_PANNE_S RUN MOT_DE_PASSE [QOS]
rem   D1 : tests\scenario.bat influxdb   30 d1 MDPLOADGEN
rem   D2 : tests\scenario.bat iot-service 20 d2 MDPLOADGEN
rem   apres durcissement : ajouter 1 (QoS 1) : tests\scenario.bat influxdb 30 hd1 MDPLOADGEN 1
setlocal enabledelayedexpansion
set CIBLE=%1
set DUREE=%2
set RUN=%3
set PW=%4
set QOS=%5
if "%PW%"=="" (
  echo Usage : tests\scenario.bat CIBLE DUREE_PANNE_S RUN MOT_DE_PASSE [QOS]
  exit /b 1
)
if "%QOS%"=="" set QOS=0
if not exist resultats mkdir resultats
set CHR=resultats\chrono_%RUN%.txt
echo Scenario %RUN% : panne de %CIBLE% pendant %DUREE% s, QoS %QOS% > %CHR%
echo [1] redemarrage du service
docker compose restart iot-service >nul
timeout /t 10 /nobreak >nul
curl -s localhost:8080/api/v1/metrics > resultats\metrics_%RUN%_avant.json
if exist resultats\sonde_%RUN%.log del resultats\sonde_%RUN%.log
echo [2] sonde + injection (120 s)
start "sonde" /min cmd /c tests\sonde.bat resultats\sonde_%RUN%.log 175
start "gen" /min cmd /c python tests\loadgen.py --password %PW% --run %RUN% --rate 50 --duration 120 --qos %QOS%
timeout /t 30 /nobreak >nul
echo %time:~0,8% STOP %CIBLE% >> %CHR%
echo [3] STOP %CIBLE%
docker compose stop %CIBLE%
timeout /t 12 /nobreak >nul
echo --- pendant la panne (%time:~0,8%) --- >> %CHR%
curl -s -m 8 -w " http=%%{http_code} t=%%{time_total}\n" "http://localhost:8080/api/v1/raw?device_id=esp32-g01-01&start=-1m" >> %CHR%
curl -s -m 8 -w " http=%%{http_code} t=%%{time_total}\n" localhost:8080/api/v1/telemetry -o NUL >> %CHR%
curl -s -m 8 -w " http=%%{http_code} t=%%{time_total}\n" localhost:8080/api/v1/health >> %CHR%
curl -s -m 8 localhost:8080/api/v1/metrics > resultats\metrics_%RUN%_pendant.json
set /a RESTE=%DUREE%-12
if %RESTE% LSS 1 set RESTE=1
timeout /t %RESTE% /nobreak >nul
echo %time:~0,8% START %CIBLE% >> %CHR%
echo [4] START %CIBLE%
docker compose start %CIBLE%
set /a ATT=120-30-%DUREE%+35
timeout /t %ATT% /nobreak >nul
echo [5] releves
curl -s localhost:8080/api/v1/metrics > resultats\metrics_%RUN%_apres.json
docker compose exec -T influxdb influx query --org ufhb "from(bucket:\"iot_raw\") |> range(start: -30m) |> filter(fn:(r)=> r._field == \"seq\" and r.device_id =~ /^load-%RUN%-/) |> group() |> count()" > resultats\count_%RUN%.txt
docker compose exec -T influxdb influx query --org ufhb "from(bucket:\"iot_raw\") |> range(start: -30m) |> filter(fn:(r)=> r._field == \"seq\" and r.device_id =~ /^load-%RUN%-/) |> group() |> aggregateWindow(every: 10s, fn: count, createEmpty: true) |> keep(columns: [\"_time\",\"_value\"])" > resultats\fenetres_%RUN%.txt
echo ===== CHRONO =====
type %CHR%
echo ===== LOADGEN =====
type resultats\loadgen_%RUN%.json
echo ===== POINTS STOCKES =====
type resultats\count_%RUN%.txt
echo ===== METRICS avant / pendant / apres =====
type resultats\metrics_%RUN%_avant.json
echo.
type resultats\metrics_%RUN%_pendant.json
echo.
type resultats\metrics_%RUN%_apres.json
echo.
echo ===== SONDE =====
type resultats\sonde_%RUN%.log
echo ===== FENETRES 10 s =====
type resultats\fenetres_%RUN%.txt

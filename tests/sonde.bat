@echo off
rem Sonde HTTP : une requete par seconde, horodatee. Usage : tests\sonde.bat FICHIER_LOG NB_ITERATIONS
setlocal enabledelayedexpansion
set OUT=%1
for /l %%i in (1,1,%2) do (
  set T=!time:~0,8!
  for /f "usebackq delims=" %%r in (`curl -s -o NUL -m 5 -w "%%{http_code} %%{time_total}" "http://localhost:8080/api/v1/raw?device_id=esp32-g01-01&start=-1m&limit=10"`) do echo !T! %%r >> %OUT%
  timeout /t 1 /nobreak >nul
)

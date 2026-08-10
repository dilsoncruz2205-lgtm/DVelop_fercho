@echo off
REM ===========================================================================
REM  Ejecuta la automatizacion mensual de importacion a SQL Server.
REM  Este .bat es el que invoca el Programador de tareas de Windows.
REM
REM  Ajusta PYTHON_EXE si usas un entorno virtual o una ruta especifica.
REM ===========================================================================

setlocal

REM --- Carpeta raiz del proyecto (un nivel arriba de \scripts) ---
set "RAIZ=%~dp0.."

REM --- Ejecutable de Python (cambialo si usas venv, p.ej. %RAIZ%\venv\Scripts\python.exe) ---
set "PYTHON_EXE=python"

"%PYTHON_EXE%" "%RAIZ%\src\importar_sql.py" --config "%RAIZ%\config\config.json"

set "CODIGO=%ERRORLEVEL%"
if not "%CODIGO%"=="0" (
    echo [ERROR] La importacion fallo con codigo %CODIGO%. Revisa la carpeta de logs.
) else (
    echo [OK] Importacion finalizada correctamente.
)

endlocal & exit /b %CODIGO%

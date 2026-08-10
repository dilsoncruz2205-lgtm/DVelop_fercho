<#
    Registra en el Programador de tareas de Windows una tarea que ejecuta la
    importación el día 1 de cada mes a las 07:00 a.m.

    IMPORTANTE:
    - Ejecuta este script en una consola de PowerShell "como administrador".
    - La tarea corre con la cuenta de Windows que indiques, para que funcione
      la autenticación de Windows contra SQL Server.

    Uso:
      powershell -ExecutionPolicy Bypass -File .\registrar_tarea_mensual.ps1 -Usuario "DOMINIO\Usuario"
#>

param(
    [string]$NombreTarea = "Importacion_Mensual_SQL",
    [Parameter(Mandatory = $true)]
    [string]$Usuario,
    [string]$Hora = "07:00",
    [int]$DiaDelMes = 1
)

$ErrorActionPreference = "Stop"

# Ruta al .bat (mismo directorio que este script)
$rutaBat = Join-Path $PSScriptRoot "ejecutar.bat"
if (-not (Test-Path $rutaBat)) {
    throw "No se encontró ejecutar.bat en: $rutaBat"
}

# PowerShell no expone de forma nativa "mensual, día N del mes" en
# New-ScheduledTaskTrigger, así que usamos la utilidad schtasks, que sí lo
# soporta con /SC MONTHLY /D N.

Write-Host "Registrando tarea '$NombreTarea' para el día $DiaDelMes de cada mes a las $Hora..."

# schtasks soporta nativamente la programación MONTHLY con día del mes.
$cmd = @(
    "/Create",
    "/TN", $NombreTarea,
    "/TR", "`"$rutaBat`"",
    "/SC", "MONTHLY",
    "/D", $DiaDelMes,
    "/ST", $Hora,
    "/RU", $Usuario,
    "/RL", "HIGHEST",
    "/F"
)

schtasks @cmd

if ($LASTEXITCODE -eq 0) {
    Write-Host "Tarea creada correctamente." -ForegroundColor Green
    Write-Host "Se te pedirá la contraseña de $Usuario para guardar las credenciales de la tarea."
    Write-Host "Puedes verla en el Programador de tareas o con: schtasks /Query /TN $NombreTarea /V /FO LIST"
} else {
    Write-Error "schtasks devolvió el código $LASTEXITCODE"
}

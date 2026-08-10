# Automatización mensual: preparar archivo e importar a SQL Server

Automatiza en **Python** el proceso manual que antes se hacía con Notepad++ y una
importación manual a SQL Server. Cada mes, a partir de un archivo delimitado por
`~`, el script:

1. Convierte los finales de línea de **Unix (LF)** a **Windows (CR LF)**.
2. Asegura la codificación **UTF-8 con BOM**.
3. Elimina las **comillas triples (`"""`)** del encabezado.
4. Importa el archivo a **SQL Server** usando **autenticación de Windows**.
5. Mueve el archivo original a una carpeta de histórico y deja un log de la corrida.

Todo se controla desde `config/config.json`; no hay que editar el código.

---

## 1. Requisitos

- **Windows** con **Python 3.8+** instalado ([python.org](https://www.python.org/)).
  Durante la instalación marca *"Add Python to PATH"*.
- **Microsoft ODBC Driver for SQL Server** (17 o 18). Descárgalo del sitio de Microsoft.
- La cuenta de Windows que ejecute la tarea debe tener permisos en la base de datos
  (ver `sql/crear_tabla_ejemplo.sql`).

## 2. Instalación

```bat
cd C:\ruta\del\proyecto
python -m pip install -r requirements.txt
```

(Opcional pero recomendado: usar un entorno virtual)

```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## 3. Configuración (`config/config.json`)

| Sección   | Clave                          | Descripción |
|-----------|--------------------------------|-------------|
| `entrada` | `carpeta`                      | Carpeta donde llega el archivo mensual. |
|           | `patron_archivo`               | Patrón, p. ej. `*.txt` o `EXTRACTO_*.csv`. |
|           | `seleccion`                    | `mas_reciente` o `mas_antiguo` cuando hay varios archivos. |
| `salida`  | `carpeta_procesados`           | Dónde se guarda el archivo ya transformado (listo para SQL). |
|           | `carpeta_historico`            | A dónde se mueve el archivo original tras procesarlo (vacío = no mover). |
| `archivo` | `delimitador`                  | Separador de campos. Por defecto `~`. |
|           | `encabezado_tiene_titulos`     | `true` si la primera fila son nombres de columna. |
|           | `texto_a_eliminar_encabezado`  | Texto a quitar del encabezado. Por defecto `"""`. |
|           | `salto_de_linea`               | `CRLF` (Windows) o `LF`. |
|           | `escribir_bom`                 | `true` para escribir UTF-8 **con BOM**. |
| `sql`     | `metodo_carga`                 | `bulk_insert` (rápido, requiere que SQL vea el archivo) o `executemany` (parseo en Python). |
|           | `driver`                       | Nombre exacto del driver ODBC instalado. |
|           | `servidor` / `base_datos`      | Instancia y base destino, p. ej. `SERVIDOR\SQLEXPRESS`. |
|           | `tabla_destino`                | Tabla destino, p. ej. `dbo.MiTablaStaging`. |
|           | `autenticacion_windows`        | `true` = autenticación de Windows (`Trusted_Connection`). |
|           | `truncar_antes_de_cargar`      | `true` vacía la tabla antes de cargar; `false` acumula (append). |
| `log`     | `carpeta`                      | Carpeta donde se escriben los logs por ejecución. |

> **BULK INSERT vs executemany**
> - `bulk_insert`: el más rápido. El **servicio de SQL Server** debe poder leer la
>   ruta del archivo (misma máquina, o ruta UNC con permisos). Requiere el permiso
>   `ADMINISTER BULK OPERATIONS`.
> - `executemany`: Python lee y parsea el archivo e inserta por lotes. No requiere
>   que SQL vea el archivo; útil si el script corre en un equipo distinto al servidor.

## 4. Preparar la tabla en SQL Server

Edita y ejecuta `sql/crear_tabla_ejemplo.sql` ajustando la base, la tabla y las
columnas para que coincidan con el orden y la cantidad de campos de tu archivo.
Se recomienda una tabla de *staging* con columnas `NVARCHAR` para que la carga
no falle por conversión de tipos.

## 5. Ejecución manual (prueba)

```bat
REM Solo transformar (sin cargar a SQL), para revisar el resultado:
python src\importar_sql.py --config config\config.json --solo-transformar

REM Proceso completo (transformar + cargar a SQL):
python src\importar_sql.py --config config\config.json

REM Forzar un archivo específico:
python src\importar_sql.py --config config\config.json --archivo "C:\Datos\Entrada\mi_archivo.txt"
```

Parámetros disponibles: `--config` (obligatorio), `--archivo`, `--solo-transformar`,
`--no-archivar`.

## 6. Programar la ejecución mensual (Task Scheduler)

Abre **PowerShell como administrador** y ejecuta:

```powershell
cd C:\ruta\del\proyecto\scripts
powershell -ExecutionPolicy Bypass -File .\registrar_tarea_mensual.ps1 -Usuario "DOMINIO\TuUsuario"
```

Esto crea la tarea `Importacion_Mensual_SQL` que corre el **día 1 de cada mes a las
07:00** con la cuenta de Windows indicada (necesaria para la autenticación de
Windows). Puedes cambiar la hora o el día:

```powershell
.\registrar_tarea_mensual.ps1 -Usuario "DOMINIO\TuUsuario" -Hora "06:30" -DiaDelMes 2
```

Verifica o elimina la tarea:

```bat
schtasks /Query  /TN Importacion_Mensual_SQL /V /FO LIST
schtasks /Delete /TN Importacion_Mensual_SQL /F
```

## 7. ¿Qué revisar si algo falla?

- **Logs**: cada corrida genera `logs\importacion_AAAAMMDD_HHMMSS.log` con el detalle.
- **`Data source name not found`**: el nombre del `driver` en el config no coincide
  con el ODBC instalado. Revisa *Orígenes de datos ODBC (64 bits)*.
- **`Cannot bulk load ... Operating system error / Access denied`**: con `bulk_insert`,
  el servicio de SQL Server no puede leer el archivo. Usa una ruta accesible por el
  servidor o cambia a `metodo_carga: "executemany"`.
- **`Login failed`**: la cuenta de Windows no tiene permisos en la base; revisa el
  script SQL de permisos.

## Estructura del proyecto

```
.
├── config/
│   └── config.json                  # Configuración (rutas, SQL, opciones)
├── src/
│   └── importar_sql.py              # Script principal
├── sql/
│   └── crear_tabla_ejemplo.sql      # DDL de la tabla de staging + permisos
├── scripts/
│   ├── ejecutar.bat                 # Lanzador que usa la tarea programada
│   └── registrar_tarea_mensual.ps1  # Registra la tarea mensual en Windows
├── muestras/
│   └── ejemplo_entrada.txt          # Archivo de ejemplo (LF, con """ en encabezado)
├── requirements.txt
└── README.md
```

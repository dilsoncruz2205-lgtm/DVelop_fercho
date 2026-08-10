#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Automatización mensual: preparar archivo delimitado por "~" e importarlo a SQL Server.

Reemplaza el proceso manual que se hacía en Notepad++ + importación manual:
  1. Convierte los finales de línea de Unix (LF) a Windows (CR LF).
  2. Convierte/asegura la codificación UTF-8 con BOM.
  3. Elimina las comillas triples del encabezado (primera línea).
  4. Carga el archivo resultante a SQL Server usando autenticación de Windows.

Uso:
    python importar_sql.py --config ..\\config\\config.json
    python importar_sql.py --config ..\\config\\config.json --archivo "C:\\ruta\\mi_archivo.txt"
    python importar_sql.py --config ..\\config\\config.json --solo-transformar

El comportamiento se controla desde config.json; normalmente no hay que tocar este archivo.
"""

import argparse
import csv
import datetime as dt
import glob
import json
import logging
import os
import shutil
import sys

# ---------------------------------------------------------------------------
# Configuración y utilidades
# ---------------------------------------------------------------------------

def cargar_config(ruta_config):
    """Lee el archivo JSON de configuración."""
    with open(ruta_config, "r", encoding="utf-8") as f:
        return json.load(f)


def configurar_logging(cfg):
    """Configura logging a consola y a archivo (uno por ejecución)."""
    carpeta_log = cfg.get("log", {}).get("carpeta", ".")
    nivel = getattr(logging, cfg.get("log", {}).get("nivel", "INFO").upper(), logging.INFO)
    os.makedirs(carpeta_log, exist_ok=True)

    marca = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    ruta_log = os.path.join(carpeta_log, f"importacion_{marca}.log")

    logger = logging.getLogger("importador")
    logger.setLevel(nivel)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    fh = logging.FileHandler(ruta_log, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    logger.info("Log de esta ejecución: %s", ruta_log)
    return logger


# ---------------------------------------------------------------------------
# Paso 0: localizar el archivo de entrada
# ---------------------------------------------------------------------------

def localizar_archivo(cfg, ruta_forzada, logger):
    """Devuelve la ruta del archivo a procesar.

    Si se pasa --archivo se usa esa ruta. Si no, se busca en la carpeta de
    entrada según el patrón, y se elige el más reciente (o el más antiguo).
    """
    if ruta_forzada:
        if not os.path.isfile(ruta_forzada):
            raise FileNotFoundError(f"No existe el archivo indicado: {ruta_forzada}")
        logger.info("Archivo indicado por parámetro: %s", ruta_forzada)
        return ruta_forzada

    entrada = cfg["entrada"]
    patron = os.path.join(entrada["carpeta"], entrada.get("patron_archivo", "*"))
    candidatos = [p for p in glob.glob(patron) if os.path.isfile(p)]
    if not candidatos:
        raise FileNotFoundError(f"No se encontraron archivos con el patrón: {patron}")

    reverse = entrada.get("seleccion", "mas_reciente") == "mas_reciente"
    candidatos.sort(key=os.path.getmtime, reverse=reverse)
    elegido = candidatos[0]
    logger.info("Archivo seleccionado (%s): %s", entrada.get("seleccion"), elegido)
    return elegido


# ---------------------------------------------------------------------------
# Paso 1-3: transformación del archivo
# ---------------------------------------------------------------------------

def transformar_archivo(ruta_origen, cfg, logger):
    """Aplica las transformaciones y escribe el archivo listo para importar.

    - LF -> CRLF (finales de línea de Windows).
    - Codificación de salida UTF-8 con BOM.
    - Elimina el texto configurado (por defecto \"\"\") del encabezado.

    Devuelve la ruta del archivo transformado.
    """
    arch = cfg["archivo"]
    salida = cfg["salida"]

    os.makedirs(salida["carpeta_procesados"], exist_ok=True)

    base = os.path.basename(ruta_origen)
    nombre, ext = os.path.splitext(base)
    ruta_destino = os.path.join(
        salida["carpeta_procesados"],
        f"{nombre}{salida.get('sufijo_procesado', '_LISTO')}{ext}",
    )

    encoding_entrada = arch.get("encoding_entrada", "utf-8-sig")
    texto_eliminar = arch.get("texto_a_eliminar_encabezado", '"""')

    # newline="" evita que Python traduzca los saltos de línea al leer;
    # así controlamos nosotros la conversión a CRLF de forma explícita.
    with open(ruta_origen, "r", encoding=encoding_entrada, newline="") as f:
        contenido = f.read()

    # splitlines() separa por cualquier tipo de salto (LF, CRLF, CR) sin dejar el
    # carácter de salto en cada línea. Luego reunimos con CRLF -> normaliza todo.
    lineas = contenido.splitlines()
    if not lineas:
        raise ValueError(f"El archivo de entrada está vacío: {ruta_origen}")

    # Paso 3: limpiar el encabezado (primera línea).
    if arch.get("encabezado_tiene_titulos", True) and texto_eliminar:
        original = lineas[0]
        lineas[0] = lineas[0].replace(texto_eliminar, "")
        if original != lineas[0]:
            logger.info("Encabezado limpiado: se eliminó %r", texto_eliminar)
        else:
            logger.info("Encabezado sin ocurrencias de %r (nada que eliminar)", texto_eliminar)

    # Paso 1: unir con CRLF. Paso 2: BOM lo agrega el encoding utf-8-sig.
    nl = "\r\n" if arch.get("salto_de_linea", "CRLF").upper() == "CRLF" else "\n"
    salida_texto = nl.join(lineas) + nl

    encoding_salida = "utf-8-sig" if arch.get("escribir_bom", True) else "utf-8"
    with open(ruta_destino, "w", encoding=encoding_salida, newline="") as f:
        f.write(salida_texto)

    logger.info(
        "Archivo transformado -> %s (líneas: %d, salto: %s, BOM: %s)",
        ruta_destino, len(lineas), arch.get("salto_de_linea", "CRLF"),
        arch.get("escribir_bom", True),
    )
    return ruta_destino


# ---------------------------------------------------------------------------
# Paso 4: carga a SQL Server
# ---------------------------------------------------------------------------

def construir_connection_string(sql_cfg):
    """Arma la cadena de conexión ODBC. Por defecto: autenticación de Windows."""
    partes = [
        f"DRIVER={{{sql_cfg.get('driver', 'ODBC Driver 17 for SQL Server')}}}",
        f"SERVER={sql_cfg['servidor']}",
        f"DATABASE={sql_cfg['base_datos']}",
    ]
    if sql_cfg.get("autenticacion_windows", True):
        partes.append("Trusted_Connection=yes")
    else:
        partes.append(f"UID={sql_cfg.get('usuario', '')}")
        partes.append(f"PWD={sql_cfg.get('password', '')}")
    return ";".join(partes) + ";"


def cargar_a_sql(ruta_archivo, cfg, logger):
    """Carga el archivo transformado a SQL Server según el método configurado."""
    try:
        import pyodbc
    except ImportError:
        raise RuntimeError(
            "Falta la librería 'pyodbc'. Instálala con: pip install -r requirements.txt"
        )

    sql_cfg = cfg["sql"]
    arch = cfg["archivo"]
    conn_str = construir_connection_string(sql_cfg)
    tabla = sql_cfg["tabla_destino"]
    metodo = sql_cfg.get("metodo_carga", "bulk_insert").lower()

    logger.info("Conectando a SQL Server: servidor=%s, base=%s, auth_windows=%s",
                sql_cfg["servidor"], sql_cfg["base_datos"],
                sql_cfg.get("autenticacion_windows", True))

    conn = pyodbc.connect(conn_str, timeout=sql_cfg.get("timeout_segundos", 600))
    conn.autocommit = False
    try:
        cur = conn.cursor()
        cur.timeout = sql_cfg.get("timeout_segundos", 600)

        if sql_cfg.get("truncar_antes_de_cargar", False):
            logger.info("TRUNCATE TABLE %s", tabla)
            cur.execute(f"TRUNCATE TABLE {tabla}")

        if metodo == "bulk_insert":
            filas = _carga_bulk_insert(cur, ruta_archivo, sql_cfg, arch, logger)
        elif metodo == "executemany":
            filas = _carga_executemany(cur, ruta_archivo, sql_cfg, arch, logger)
        else:
            raise ValueError(f"metodo_carga no reconocido: {metodo}")

        conn.commit()
        logger.info("Carga confirmada (COMMIT). Filas cargadas: %s", filas)
        return filas
    except Exception:
        conn.rollback()
        logger.error("Error durante la carga: se hizo ROLLBACK.")
        raise
    finally:
        conn.close()


def _carga_bulk_insert(cur, ruta_archivo, sql_cfg, arch, logger):
    """Usa BULK INSERT de T-SQL. El archivo debe ser accesible por el servicio
    de SQL Server (misma máquina o ruta UNC con permisos)."""
    tabla = sql_cfg["tabla_destino"]
    delim = arch.get("delimitador", "~")
    primera_fila = 2 if arch.get("encabezado_tiene_titulos", True) else 1
    row_term = "0x0d0a" if arch.get("salto_de_linea", "CRLF").upper() == "CRLF" else "0x0a"
    ruta_sql = ruta_archivo.replace("'", "''")  # escapar comillas simples

    sentencia = f"""
        BULK INSERT {tabla}
        FROM N'{ruta_sql}'
        WITH (
            FIRSTROW = {primera_fila},
            FIELDTERMINATOR = '{delim}',
            ROWTERMINATOR = '{row_term}',
            CODEPAGE = '65001',
            TABLOCK
        )
    """
    logger.info("Ejecutando BULK INSERT sobre %s", tabla)
    cur.execute(sentencia)
    # BULK INSERT no devuelve rowcount fiable; consultamos aparte.
    cur.execute(f"SELECT COUNT(*) FROM {tabla}")
    return cur.fetchone()[0]


def _carga_executemany(cur, ruta_archivo, sql_cfg, arch, logger):
    """Parsea el archivo en Python e inserta por lotes con fast_executemany.
    No requiere que SQL Server vea el archivo (útil si el script corre en otra
    máquina distinta al servidor)."""
    tabla = sql_cfg["tabla_destino"]
    delim = arch.get("delimitador", "~")
    tiene_titulos = arch.get("encabezado_tiene_titulos", True)
    lote = sql_cfg.get("tamano_lote", 10000)

    with open(ruta_archivo, "r", encoding="utf-8-sig", newline="") as f:
        lector = csv.reader(f, delimiter=delim)
        filas = list(lector)

    if not filas:
        logger.warning("El archivo no contiene filas.")
        return 0

    if tiene_titulos:
        columnas = [c.strip() for c in filas[0]]
        datos = filas[1:]
        col_sql = ", ".join(f"[{c}]" for c in columnas)
        placeholders = ", ".join("?" for _ in columnas)
        sentencia = f"INSERT INTO {tabla} ({col_sql}) VALUES ({placeholders})"
    else:
        datos = filas
        n = len(filas[0])
        placeholders = ", ".join("?" for _ in range(n))
        sentencia = f"INSERT INTO {tabla} VALUES ({placeholders})"

    cur.fast_executemany = True
    total = 0
    for i in range(0, len(datos), lote):
        bloque = datos[i:i + lote]
        cur.executemany(sentencia, bloque)
        total += len(bloque)
        logger.info("Insertadas %d / %d filas...", total, len(datos))
    return total


# ---------------------------------------------------------------------------
# Paso 5: archivar el original
# ---------------------------------------------------------------------------

def archivar_original(ruta_origen, cfg, logger):
    """Mueve el archivo de entrada al histórico con marca de tiempo."""
    carpeta_hist = cfg.get("salida", {}).get("carpeta_historico")
    if not carpeta_hist:
        return
    os.makedirs(carpeta_hist, exist_ok=True)
    marca = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    base = os.path.basename(ruta_origen)
    nombre, ext = os.path.splitext(base)
    destino = os.path.join(carpeta_hist, f"{nombre}_{marca}{ext}")
    shutil.move(ruta_origen, destino)
    logger.info("Archivo original movido al histórico: %s", destino)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Prepara e importa a SQL Server un archivo mensual delimitado por '~'."
    )
    parser.add_argument("--config", required=True, help="Ruta al archivo config.json")
    parser.add_argument("--archivo", help="Forzar un archivo de entrada específico")
    parser.add_argument("--solo-transformar", action="store_true",
                        help="Solo transforma el archivo, no carga a SQL")
    parser.add_argument("--no-archivar", action="store_true",
                        help="No mover el archivo original al histórico")
    args = parser.parse_args()

    cfg = cargar_config(args.config)
    logger = configurar_logging(cfg)
    logger.info("=== Inicio de la automatización ===")

    try:
        origen = localizar_archivo(cfg, args.archivo, logger)
        transformado = transformar_archivo(origen, cfg, logger)

        if args.solo_transformar:
            logger.info("Modo --solo-transformar: se omite la carga a SQL.")
        else:
            cargar_a_sql(transformado, cfg, logger)

        if not args.no_archivar:
            archivar_original(origen, cfg, logger)

        logger.info("=== Proceso finalizado correctamente ===")
        return 0
    except Exception as e:
        logger.exception("=== Proceso FALLIDO: %s ===", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())

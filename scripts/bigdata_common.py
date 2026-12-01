"""
Utilidades compartidas del proyecto Big Data Valle del Cauca.

- ROOT: carpeta raiz del proyecto (la que contiene scripts/, datos_raw/, sql/ ...). Por defecto es la carpeta
  padre de scripts/. Se puede cambiar con la variable de entorno BIGDATA_ROOT si el proyecto vive en otra ruta.
- Las rutas de datos se arman siempre a partir de ROOT; no deben escribirse rutas absolutas en los scripts.
"""
import os
from pathlib import Path

ROOT = Path(os.environ.get("BIGDATA_ROOT") or Path(__file__).resolve().parent.parent)
DATOS_RAW = ROOT / "datos_raw"
DATOS_PROCESADOS = ROOT / "datos_procesados"
MAPAS = ROOT / "mapas"
EXPORTACIONES = ROOT / "exportaciones"
DOCUMENTACION = ROOT / "documentacion"
LOGS = ROOT / "logs"


# ----------------------------------------------------------------------------------------------------------
# Registro de fuentes y log de cargas (antes copiado en ~50 scripts)
# ----------------------------------------------------------------------------------------------------------
COLUMNAS_FUENTE = ("entidad", "nombre_dataset", "url", "licencia", "confiabilidad", "fecha_descarga", "fecha_dato",
                   "frecuencia_actualizacion", "observaciones")


def registrar_fuente(conn, fuente):
    """Devuelve el id_fuente de fuente_dato para (entidad, nombre_dataset); si no existe, lo crea con los campos dados.

    conn: conexion SQLAlchemy dentro de una transaccion (engine.begin()). fuente: dict con al menos 'entidad' y
    'nombre_dataset'; el resto de claves (ver COLUMNAS_FUENTE) se guardan tal cual.
    """
    from sqlalchemy import text

    row = conn.execute(text("""
        SELECT id_fuente FROM fuente_dato
        WHERE entidad = :entidad AND nombre_dataset = :nombre_dataset
    """), {"entidad": fuente["entidad"], "nombre_dataset": fuente["nombre_dataset"]}).fetchone()
    if row:
        print(f"  [fuente_dato] ya existe -> id_fuente={row[0]}")
        return row[0]
    cols = [c for c in COLUMNAS_FUENTE if c in fuente]
    id_f = conn.execute(text(f"""
        INSERT INTO fuente_dato ({", ".join(cols)})
        VALUES ({", ".join(":" + c for c in cols)})
        RETURNING id_fuente
    """), {c: fuente[c] for c in cols}).fetchone()[0]
    print(f"  [fuente_dato] creada -> id_fuente={id_f}")
    return id_f


def registrar_log_carga(engine, id_fuente, tabla, archivo, leidos, cargados, errores, estado):
    """Inserta una fila en log_carga (resumen de una carga)."""
    from sqlalchemy import text

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado)
            VALUES
                (:id_fuente, :tabla_destino, :archivo_original,
                 :registros_leidos, :registros_cargados, :registros_error, :estado)
        """), {
            "id_fuente": id_fuente, "tabla_destino": tabla,
            "archivo_original": archivo, "registros_leidos": leidos,
            "registros_cargados": cargados, "registros_error": errores,
            "estado": estado,
        })

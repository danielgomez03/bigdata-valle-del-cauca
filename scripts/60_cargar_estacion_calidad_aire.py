"""
Memoria Maestra v21 -> v22, Tarea 4. Carga del inventario de estaciones de
calidad del aire del Valle del Cauca (23 estaciones, IDEAM Socrata
g4t8-zkc3) -- ver sql/35_estacion_calidad_aire_20260903.sql para el detalle
completo de la fuente y la decision de NO cargar la serie de mediciones
(3.83M filas horarias) en esta sesion.

Filas obtenidas manualmente (una consulta por estacion_id, ya que el
GROUP BY multi-columna sobre el dataset completo (32.8M filas) da timeout
incluso filtrando por departamento) y verificadas contra el listado de 23
estacion_id encontrado con GROUP BY de una sola columna.
"""
from bigdata_common import registrar_fuente  # noqa: E402
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

FUENTE = {
    "entidad": "IDEAM - Instituto de Hidrología, Meteorología y Estudios Ambientales",
    "nombre_dataset": "Calidad del Aire en Colombia",
    "url": "https://www.datos.gov.co/Ambiente-y-Desarrollo-Sostenible/Calidad-del-Aire-en-Colombia/g4t8-zkc3",
    "licencia": "CC BY-SA 4.0",
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
    "frecuencia_actualizacion": "horaria (solo inventario cargado, no la serie)",
    "observaciones": (
        "Dataset completo: serie horaria nacional 2020-2024, 32.788.084 filas. Subconjunto "
        "Valle del Cauca: 23 estaciones, 3.829.785 mediciones horarias -- NO cargadas en esta "
        "sesion (volumen excede el alcance de una tarea rapida, requiere decision de alcance/"
        "agregacion de una sesion de investigacion aparte). Aqui solo se carga el inventario "
        "de las 23 estaciones. Hallazgo relevante: 16 de las 23 son operadas por la propia CVC "
        "(nombre_fgda='CVC') -- sus datos de calidad de aire SI llegan a IDEAM aunque el portal "
        "propio de la CVC siga caido. Las otras 7 son de DAGMA (autoridad ambiental de Cali)."
    ),
}

ESTACIONES = [
    {"estacion_id": "26190", "nombre_est": "TRANSITORIA-NAVARRO", "cod_municipio": "76001", "entidad": "DAGMA", "lat": 3.417183, "lon": -76.49496, "alt": 954},
    {"estacion_id": "30004", "nombre_est": "ERA OBRERO", "cod_municipio": "76001", "entidad": "DAGMA", "lat": 3.457317, "lon": -76.506539, "alt": 968},
    {"estacion_id": "30109", "nombre_est": "CAÑAVERALEJO", "cod_municipio": "76001", "entidad": "DAGMA", "lat": 3.416366, "lon": -76.549613, "alt": 975},
    {"estacion_id": "30110", "nombre_est": "COMPARTIR", "cod_municipio": "76001", "entidad": "DAGMA", "lat": 3.42826, "lon": -76.466584, "alt": 952},
    {"estacion_id": "30111", "nombre_est": "LA ERMITA", "cod_municipio": "76001", "entidad": "DAGMA", "lat": 3.455514, "lon": -76.530978, "alt": 994},
    {"estacion_id": "31817", "nombre_est": "MOVIL", "cod_municipio": "76520", "entidad": "CVC", "lat": 3.510503, "lon": -76.308111, "alt": 1050},
    {"estacion_id": "31818", "nombre_est": "ESTACIÓN BUGA", "cod_municipio": "76111", "entidad": "CVC", "lat": 3.899636, "lon": -76.300386, "alt": 969},
    {"estacion_id": "31819", "nombre_est": "LA DOLORES", "cod_municipio": "76520", "entidad": "CVC", "lat": 3.498167, "lon": -76.483167, "alt": 974},
    {"estacion_id": "31820", "nombre_est": "CASCAJAL", "cod_municipio": "76001", "entidad": "CVC", "lat": 3.31675, "lon": -76.520183, "alt": 1100},
    {"estacion_id": "31821", "nombre_est": "ESTACIÓN JAMUNDÍ", "cod_municipio": "76364", "entidad": "CVC", "lat": 3.257067, "lon": -76.54425, "alt": 975},
    {"estacion_id": "31822", "nombre_est": "ESTACIÓN TULUÁ", "cod_municipio": "76834", "entidad": "CVC", "lat": 4.066175, "lon": -76.196286, "alt": 960},
    {"estacion_id": "31823", "nombre_est": "URBANO", "cod_municipio": "76130", "entidad": "CVC", "lat": 3.411472, "lon": -76.347278, "alt": 973},
    {"estacion_id": "31847", "nombre_est": "LAS AMÉRICAS", "cod_municipio": "76892", "entidad": "CVC", "lat": 3.565278, "lon": -76.492361, "alt": 1000},
    {"estacion_id": "31974", "nombre_est": "ECA CTGO", "cod_municipio": "76147", "entidad": "CVC", "lat": 4.74825, "lon": -75.912194, "alt": 922},
    {"estacion_id": "31978", "nombre_est": "ECA BUGA", "cod_municipio": "76111", "entidad": "CVC", "lat": 3.911031, "lon": -76.301025, "alt": 969},
    {"estacion_id": "31988", "nombre_est": "ECA LA PAILA", "cod_municipio": "76895", "entidad": "CVC", "lat": 4.319858, "lon": -76.071208, "alt": 935},
    {"estacion_id": "8285", "nombre_est": "BASE AÉREA", "cod_municipio": "76001", "entidad": "DAGMA", "lat": 3.457128, "lon": -76.502303, "alt": 956},
    {"estacion_id": "8288", "nombre_est": "PANCE", "cod_municipio": "76001", "entidad": "DAGMA", "lat": 3.304517, "lon": -76.531252, "alt": 978},
    {"estacion_id": "8291", "nombre_est": "UNIVERSIDAD DEL VALLE", "cod_municipio": "76001", "entidad": "DAGMA", "lat": 3.377911, "lon": -76.533811, "alt": 985},
    {"estacion_id": "8775", "nombre_est": "PALMIRA", "cod_municipio": "76520", "entidad": "CVC", "lat": 3.5375, "lon": -76.300833, "alt": 965},
    {"estacion_id": "8776", "nombre_est": "ACOPI", "cod_municipio": "76892", "entidad": "CVC", "lat": 3.49625, "lon": -76.506972, "alt": 950},
    {"estacion_id": "8777", "nombre_est": "ESTACIÓN YUMBO", "cod_municipio": "76892", "entidad": "CVC", "lat": 3.579075, "lon": -76.489558, "alt": 950},
    {"estacion_id": "8986", "nombre_est": "LA FLORA", "cod_municipio": "76001", "entidad": "DAGMA", "lat": 3.488218, "lon": -76.518058, "alt": 959},
]


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for e in ESTACIONES:
            res = conn.execute(text("""
                INSERT INTO estacion_calidad_aire
                    (cod_municipio, codigo_estacion_ideam, nombre_estacion, entidad_operadora,
                     latitud, longitud, altitud_msnm, id_fuente, id_externo)
                VALUES
                    (:cod_municipio, :estacion_id, :nombre_est, :entidad,
                     :lat, :lon, :alt, :id_fuente, :estacion_id)
                ON CONFLICT (id_fuente, id_externo) DO NOTHING
            """), {**e, "id_fuente": id_fuente})
            if res.rowcount:
                cargados += 1
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'estacion_calidad_aire', 'consulta directa API Socrata (23 estaciones)',
                 :leidos, :cargados, 0, 'exitoso', 'Solo inventario de estaciones, no la serie de mediciones.')
        """), {"id_fuente": id_fuente, "leidos": len(ESTACIONES), "cargados": cargados})
    print(f"Insertadas (nuevas): {cargados} de {len(ESTACIONES)}")


if __name__ == "__main__":
    main()

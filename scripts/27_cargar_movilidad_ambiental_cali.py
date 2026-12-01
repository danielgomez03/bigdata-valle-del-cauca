"""
Fase 1 (Capas 3-4) -- Carga de movilidad_via y registro_ambiental para Cali,
las dos primeras tablas de nivel MUNICIPIO del proyecto (a diferencia de
demografia/seguridad/equipamiento, que son por barrio).

movilidad_via: capa WFS dapm_movilidad:mv_aiv_iv_secciones_viales del
geoservidor IDESC (6.619 tramos de vias principales de Cali, MultiLineString
-- no se carga la geometria porque movilidad_via no tiene columna geom en
el esquema). tipo_via = jerarquia (Via Arteria Principal/Secundaria,
Colectora, Local), estado = calzada (Principal/Servicio + izquierda o
derecha -- es lo mas parecido a un "estado" del tramo que trae la fuente,
no hay una columna de estado de superficie en esta capa especifica).
anio_dato = NULL, la fuente no trae fecha de levantamiento visible en los
atributos (queda documentado, no se inventa).

registro_ambiental: capa WFS dagma:obs_aire_clasificacion_ica del DAGMA
(Departamento Administrativo de Gestion del Medio Ambiente de Cali) -- 9
estaciones de monitoreo de aire, cada una con % de dias en categoria
bueno/aceptable/danino por anio, 2016-2021. Se despivotea a formato largo:
una fila por (estacion, categoria, anio) = 9 estaciones x 3 categorias x 6
anios = hasta 162 filas. tipo_medicion = "ICA aire - % dias <categoria>
(estacion <nombre>)", valor_medicion = el porcentaje (como texto, la
columna es VARCHAR en el esquema). cod_municipio = Cali (76001), DAGMA es
la autoridad ambiental de Cali especificamente (no confundir con CVC, que
es la autoridad regional para el resto del Valle y no se investigo en esta
sesion).

Proteccion de duplicados: id_externo + UNIQUE(id_fuente,id_externo),
agregado en sql/15_id_externo_movilidad_ambiental_20260710.sql antes de
esta carga.
"""
from bigdata_common import ROOT  # noqa: E402
import json
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

COD_MUNICIPIO_CALI = "76001"
ARCHIVO_VIAS = (
    str(ROOT / "datos_raw/alcaldia_cali_movilidad/secciones_viales.json")
)
ARCHIVO_AIRE = (
    str(ROOT / "datos_raw/dagma_ambiental/obs_aire_clasificacion_ica.json")
)
CATEGORIAS_ICA = {"bueno": "Bueno", "acepta": "Aceptable", "danino": "Dañino"}
ANIOS_ICA = [2016, 2017, 2018, 2019, 2020, 2021]


def obtener_o_insertar_fuente(conn, fuente):
    row = conn.execute(text("""
        SELECT id_fuente FROM fuente_dato
        WHERE entidad = :entidad AND nombre_dataset = :nombre_dataset
    """), {"entidad": fuente["entidad"], "nombre_dataset": fuente["nombre_dataset"]}).fetchone()
    if row:
        print(f"  [fuente_dato] ya existe -> id_fuente={row[0]}")
        return row[0]
    id_f = conn.execute(text("""
        INSERT INTO fuente_dato
            (entidad, nombre_dataset, url, confiabilidad, fecha_descarga, fecha_dato, frecuencia_actualizacion)
        VALUES
            (:entidad, :nombre_dataset, :url, :confiabilidad, :fecha_descarga, :fecha_dato, :frecuencia_actualizacion)
        RETURNING id_fuente
    """), fuente).fetchone()[0]
    print(f"  [fuente_dato] creada -> id_fuente={id_f}")
    return id_f


def cargar_movilidad():
    print("\n--- movilidad_via ---")
    with open(ARCHIVO_VIAS, encoding="utf-8") as f:
        data = json.load(f)
    props = [feat["properties"] for feat in data["features"]]
    print(f"  Secciones leidas: {len(props)}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn, {
            "entidad": "Alcaldía de Santiago de Cali (Secretaría de Movilidad / IDESC)",
            "nombre_dataset": "Secciones Viales",
            "url": "https://ws-idesc.cali.gov.co/geoserver/wfs (capa dapm_movilidad:mv_aiv_iv_secciones_viales)",
            "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
            "frecuencia_actualizacion": "sin_definir",
        })

    cargados = 0
    errores = 0
    for p in props:
        try:
            with engine.begin() as conn:
                conn.execute(text("""
                    INSERT INTO movilidad_via (cod_municipio, tipo_via, estado, anio_dato, id_fuente, id_externo)
                    VALUES (:cod_municipio, :tipo_via, :estado, NULL, :id_fuente, :id_externo)
                    ON CONFLICT (id_fuente, id_externo) DO NOTHING
                """), {
                    "cod_municipio": COD_MUNICIPIO_CALI,
                    "tipo_via": p.get("jerarquia"),
                    "estado": p.get("calzada"),
                    "id_fuente": id_fuente,
                    "id_externo": str(p["gid"]),
                })
            cargados += 1
        except Exception as e:
            errores += 1
            print(f"    error en gid={p.get('gid')}: {e}")

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado)
            VALUES (:id_fuente, 'movilidad_via', :archivo, :leidos, :cargados, :errores, :estado)
        """), {"id_fuente": id_fuente, "archivo": ARCHIVO_VIAS, "leidos": len(props),
                "cargados": cargados, "errores": errores,
                "estado": "exitoso" if errores == 0 else "parcial"})
    print(f"  Cargados (protegidos por ON CONFLICT): {cargados} | Errores: {errores}")


def cargar_ambiental():
    print("\n--- registro_ambiental ---")
    with open(ARCHIVO_AIRE, encoding="utf-8") as f:
        data = json.load(f)
    props = [feat["properties"] for feat in data["features"]]
    print(f"  Estaciones leidas: {len(props)}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn, {
            "entidad": "DAGMA - Departamento Administrativo de Gestión del Medio Ambiente de Cali",
            "nombre_dataset": "Clasificación ICA (Índice de Calidad del Aire) por estación",
            "url": "https://ws-idesc.cali.gov.co/geoserver/wfs (capa dagma:obs_aire_clasificacion_ica)",
            "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
            "frecuencia_actualizacion": "anual",
        })

    filas = []
    for p in props:
        for anio in ANIOS_ICA:
            for prefijo, etiqueta in CATEGORIAS_ICA.items():
                campo = f"{prefijo}{anio}"
                if campo not in p or p[campo] is None:
                    continue
                filas.append({
                    "tipo_medicion": f"ICA aire - % días {etiqueta} (estación {p['nombre']})",
                    "valor_medicion": str(p[campo]),
                    "anio_dato": anio,
                    "id_externo": f"{p['cod']}-{prefijo}-{anio}",
                })
    print(f"  Filas a insertar (despivoteadas): {len(filas)}")

    cargados = 0
    errores = 0
    for r in filas:
        try:
            with engine.begin() as conn:
                conn.execute(text("""
                    INSERT INTO registro_ambiental
                        (cod_municipio, tipo_medicion, valor_medicion, anio_dato, id_fuente, id_externo)
                    VALUES (:cod_municipio, :tipo_medicion, :valor_medicion, :anio_dato, :id_fuente, :id_externo)
                    ON CONFLICT (id_fuente, id_externo) DO NOTHING
                """), {**r, "cod_municipio": COD_MUNICIPIO_CALI, "id_fuente": id_fuente})
            cargados += 1
        except Exception as e:
            errores += 1
            print(f"    error en {r['id_externo']}: {e}")

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado)
            VALUES (:id_fuente, 'registro_ambiental', :archivo, :leidos, :cargados, :errores, :estado)
        """), {"id_fuente": id_fuente, "archivo": ARCHIVO_AIRE, "leidos": len(filas),
                "cargados": cargados, "errores": errores,
                "estado": "exitoso" if errores == 0 else "parcial"})
    print(f"  Cargados (protegidos por ON CONFLICT): {cargados} | Errores: {errores}")


if __name__ == "__main__":
    cargar_movilidad()
    cargar_ambiental()

"""
Fase A del plan (Memoria Maestra v16 S4) -- Carga de rutas MIO, estaciones MIO
y ciclorutas para Cali.

Origen: geoserver IDESC (mismo servidor que el resto de capas de Cali usadas
en esta sesion), capas metrocali:sitm_rutas_troncales/estaciones y
movilidad:mt_tt_red_cicloinfraestructura. Descarga previa (no ETL):
scripts/descargar_mio_ciclorutas_idesc.py -> datos_raw/idesc_movilidad_mio/.

Hallazgo antes de cargar: las 4 capas metrocali:sitm_rutas_{troncales,
pretroncales,expresas,alimentadoras} son EXACTAMENTE el mismo dataset (115
features, mismos 92 codigos de ruta, 100% de interseccion) publicado 4 veces
con nombres distintos -- la clasificacion real (Troncal/Pretroncal/Expresa/
Alimentador) esta en la columna 'servicio' de cada fila, no en el nombre de
la capa. Se carga UNA sola vez (desde sitm_rutas_troncales.json, arbitrario
porque son identicos) para no cuadruplicar los datos.

Esquema: movilidad_via no tenia geom hasta esta sesion (script 27 la cargo
solo con conteos por tipo_via/estado). sql/18_geom_tipo_infraestructura_...
agrego geom (MultiLineString,4326), tipo_infraestructura y nombre. Las
capas de origen estan en EPSG:6249 (MAGNA-SIRGAS Cali) -- se reproyectan con
geopandas, igual que hizo script 25 con homicidios.

- Rutas MIO -> movilidad_via, tipo_infraestructura='transporte_masivo',
  tipo_via=servicio (Troncal/Pretroncal/Expresa/Alimentador), nombre=nombre
  de la ruta, id_externo=gid.
- Ciclorutas -> movilidad_via, tipo_infraestructura='ciclo_ruta',
  tipo_via=tipredcic (codigo de tipo de la fuente, sin catalogo publicado --
  se guarda tal cual, no se inventa una traduccion), nombre="<traredcic> -
  <desredcic> a <hasredcic>", id_externo=objectid.
- Estaciones MIO -> equipamiento_social (no movilidad_via: son puntos, no
  tramos), tipo='Estación MIO', cod_barrio por cruce espacial (ST_Within
  contra poligonos de barrio de capa_geografica), mismo patron que script 22.
  id_externo=gid.

Proteccion de duplicados: UNIQUE(id_fuente,id_externo) ya existe en ambas
tablas destino (movilidad_via: sql/15_...; equipamiento_social: sql/09_...).
"""
from bigdata_common import ROOT  # noqa: E402
import json
from datetime import date

import geopandas as gpd
from shapely.geometry import Point
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE = str(ROOT / "datos_raw/idesc_movilidad_mio")
COD_MUNICIPIO_CALI = "76001"
WFS_BASE_URL = "https://ws-idesc.cali.gov.co/geoserver/wfs"
ANIO_SNAPSHOT = date.today().year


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


def registrar_log(conn, id_fuente, tabla, archivo, leidos, cargados, errores, obs):
    conn.execute(text("""
        INSERT INTO log_carga
            (id_fuente, tabla_destino, archivo_original,
             registros_leidos, registros_cargados, registros_error, estado, observaciones)
        VALUES
            (:id_fuente, :tabla, :archivo, :leidos, :cargados, :errores, :estado, :obs)
    """), {
        "id_fuente": id_fuente, "tabla": tabla, "archivo": archivo,
        "leidos": leidos, "cargados": cargados, "errores": errores,
        "estado": "exitoso" if errores == 0 else "parcial", "obs": obs,
    })


def cargar_rutas_mio(conn):
    print("\n--- Rutas MIO (sitm_rutas_troncales, capa unica -- ver docstring) ---")
    with open(f"{BASE}\\sitm_rutas_troncales.json", encoding="utf-8") as f:
        data = json.load(f)

    fuente = {
        "entidad": "Metro Cali S.A. / IDESC",
        "nombre_dataset": "Rutas SITM-MIO",
        "url": f"{WFS_BASE_URL} (capa metrocali:sitm_rutas_troncales; identica a pretroncales/expresas/alimentadoras)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
        "frecuencia_actualizacion": "sin_definir",
    }
    id_fuente = obtener_o_insertar_fuente(conn, fuente)

    gdf = gpd.GeoDataFrame.from_features(data["features"], crs="EPSG:6249").to_crs(epsg=4326)
    print(f"  Rutas leidas: {len(gdf)}")

    cargados, errores = 0, 0
    for _, row in gdf.iterrows():
        try:
            conn.execute(text("""
                INSERT INTO movilidad_via
                    (cod_municipio, tipo_via, tipo_infraestructura, nombre, id_fuente, id_externo, geom)
                VALUES
                    (:cod_municipio, :tipo_via, 'transporte_masivo', :nombre, :id_fuente, :id_externo,
                     ST_SetSRID(ST_GeomFromText(:wkt), 4326))
                ON CONFLICT (id_fuente, id_externo) DO NOTHING
            """), {
                "cod_municipio": COD_MUNICIPIO_CALI,
                "tipo_via": row["servicio"],
                "nombre": str(row["nombre"])[:200],
                "id_fuente": id_fuente,
                "id_externo": str(row["gid"]),
                "wkt": row.geometry.wkt,
            })
            cargados += 1
        except Exception as e:
            errores += 1
            print(f"    error en gid={row['gid']}: {e}")

    registrar_log(conn, id_fuente, "movilidad_via", "sitm_rutas_troncales.json",
                  len(gdf), cargados, errores,
                  "Rutas MIO (troncal/pretroncal/expresa/alimentador segun campo servicio). "
                  "Las 4 capas de origen son identicas, se cargo solo una.")
    print(f"  Cargados: {cargados} | Errores: {errores}")


def cargar_ciclorutas(conn):
    print("\n--- Ciclorutas (mt_tt_red_cicloinfraestructura) ---")
    with open(f"{BASE}\\mt_tt_red_cicloinfraestructura.json", encoding="utf-8") as f:
        data = json.load(f)

    fuente = {
        "entidad": "Alcaldía de Santiago de Cali (Secretaría de Movilidad / IDESC)",
        "nombre_dataset": "Red de Cicloinfraestructura",
        "url": f"{WFS_BASE_URL} (capa movilidad:mt_tt_red_cicloinfraestructura)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
        "frecuencia_actualizacion": "sin_definir",
    }
    id_fuente = obtener_o_insertar_fuente(conn, fuente)

    gdf = gpd.GeoDataFrame.from_features(data["features"], crs="EPSG:6249").to_crs(epsg=4326)
    print(f"  Ciclorutas leidas: {len(gdf)}")

    cargados, errores = 0, 0
    for _, row in gdf.iterrows():
        nombre = f"{row['traredcic']} - {row['desredcic']} a {row['hasredcic']}"
        try:
            conn.execute(text("""
                INSERT INTO movilidad_via
                    (cod_municipio, tipo_via, tipo_infraestructura, nombre, id_fuente, id_externo, geom)
                VALUES
                    (:cod_municipio, :tipo_via, 'ciclo_ruta', :nombre, :id_fuente, :id_externo,
                     ST_SetSRID(ST_GeomFromText(:wkt), 4326))
                ON CONFLICT (id_fuente, id_externo) DO NOTHING
            """), {
                "cod_municipio": COD_MUNICIPIO_CALI,
                "tipo_via": str(row["tipredcic"]),
                "nombre": nombre[:200],
                "id_fuente": id_fuente,
                "id_externo": str(row["objectid"]),
                "wkt": row.geometry.wkt,
            })
            cargados += 1
        except Exception as e:
            errores += 1
            print(f"    error en objectid={row['objectid']}: {e}")

    registrar_log(conn, id_fuente, "movilidad_via", "mt_tt_red_cicloinfraestructura.json",
                  len(gdf), cargados, errores,
                  "tipo_via=tipredcic tal cual viene de la fuente (codigo numerico, sin catalogo publicado por IDESC).")
    print(f"  Cargados: {cargados} | Errores: {errores}")


def cargar_estaciones_mio(conn):
    print("\n--- Estaciones MIO (sitm_estaciones, cruce espacial) ---")
    with open(f"{BASE}\\sitm_estaciones.json", encoding="utf-8") as f:
        data = json.load(f)

    fuente = {
        "entidad": "Metro Cali S.A. / IDESC",
        "nombre_dataset": "Estaciones SITM-MIO",
        "url": f"{WFS_BASE_URL} (capa metrocali:sitm_estaciones)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
        "frecuencia_actualizacion": "sin_definir",
    }
    id_fuente = obtener_o_insertar_fuente(conn, fuente)

    rows = [feat["properties"] for feat in data["features"]]
    geoms = [Point(feat["geometry"]["coordinates"]) for feat in data["features"]]
    gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:6249").to_crs(epsg=4326)
    print(f"  Estaciones leidas: {len(gdf)}")

    barrios = gpd.read_postgis(text("""
        SELECT codigo AS cod_barrio, geom
        FROM capa_geografica
        WHERE tipo = 'barrio' AND vigente = true AND codigo LIKE '76001%'
    """), conn, geom_col="geom")
    print(f"  Barrios de Cali para cruce: {len(barrios)}")

    join = gpd.sjoin(gdf, barrios, how="left", predicate="within")
    join = join[~join.index.duplicated(keep="first")]
    sin_cruce = join["cod_barrio"].isna().sum()

    cargados, errores = 0, 0
    for _, row in join[join["cod_barrio"].notna()].iterrows():
        try:
            conn.execute(text("""
                INSERT INTO equipamiento_social
                    (cod_barrio, tipo, nombre, anio_dato, id_fuente, id_externo)
                VALUES (:cod_barrio, 'Estación MIO', :nombre, :anio_dato, :id_fuente, :id_externo)
                ON CONFLICT (id_fuente, id_externo) DO NOTHING
            """), {
                "cod_barrio": row["cod_barrio"],
                "nombre": str(row["nombre"])[:200],
                "anio_dato": ANIO_SNAPSHOT,
                "id_fuente": id_fuente,
                "id_externo": str(row["gid"]),
            })
            cargados += 1
        except Exception as e:
            errores += 1
            print(f"    error en gid={row['gid']}: {e}")

    registrar_log(conn, id_fuente, "equipamiento_social", "sitm_estaciones.json",
                  len(gdf), cargados, errores,
                  f"Barrio asignado por cruce espacial (ST_Within). {sin_cruce} sin cruce, no cargadas.")
    print(f"  Cargados: {cargados} | Sin cruce a barrio: {sin_cruce} | Errores: {errores}")


def main():
    with engine.begin() as conn:
        cargar_rutas_mio(conn)
        cargar_ciclorutas(conn)
        cargar_estaciones_mio(conn)


if __name__ == "__main__":
    main()

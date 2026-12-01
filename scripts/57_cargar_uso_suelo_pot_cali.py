"""
Complemento a la base inmobiliaria/catastral (Memoria Maestra v20 -> v21,
Tarea 2). Se investigo el POT como fuente
catastral complementaria. Confirmado ANTES de cargar (no se asumio): el POT
NO trae avaluo ni geometria predio a predio -- ese hueco sigue abierto (ver
predio_catastral, script 56). Lo que si trae, y resulto ser rico y
descargable, es zonificacion de uso del suelo -- 4 capas del geoservidor
IDESC de Cali (workspace "pot_2014"), el mismo geoservidor que ya usa el
proyecto para seguridad/movilidad/equipamientos.

Vigencia verificada antes de cargar (03-sep-2026): el POT 2014 (con
extension de vigencia de 30 meses) SIGUE siendo el instrumento legal en
Cali -- el nuevo POT esta en revision del Consejo Territorial de
Planeacion, adopcion esperada dic-2026, NO adoptado todavia. No es dato
obsoleto al momento de esta carga.

Alcance: SOLO CALI. El geoservidor IDESC es especifico de la Alcaldia de
Cali -- los otros 17 municipios del Valle sin cobertura UAEC no se
investigaron esta sesion (evaluacion de costo/beneficio pendiente, ver
instruccion de la tarea: no investigar 42 fuentes heterogeneas sin
evaluar primero si vale la pena).

Descarga previa (no en este script, capas chicas menos una, sin paginado
necesario -- se verifico que nur_areas_actividad devuelve sus 21.037
features completas en una sola peticion con count=30000):
  datos_raw/idesc_pot2014/nur_areas_actividad.json (21.037, zonificacion uso suelo)
  datos_raw/idesc_pot2014/nur_tratamientos_urbanisticos.json (135, tratamientos)
  datos_raw/idesc_pot2014/pdt_dpa_clasificacion_suelo.json (6, urbano/rural/expansion)
  datos_raw/idesc_pot2014/bcs_lim_perimetro_urbano.json (1, perimetro oficial)

Cruce a comuna/barrio -- VERIFICADO, no asumido: el id_comuna e id_barrio de
la capa areas_actividad coinciden exactamente con nuestro cod_comuna/
cod_barrio una vez reconstruidos (id_barrio=2201 -> cod_barrio="76001"+"2201"
= "760012201" = "Urbanizacion Ciudad Jardin", confirmado contra la fila real
de la tabla barrio antes de escribir este script). Las otras 3 capas
(tratamientos/clasificacion/perimetro) no traen comuna/barrio -- quedan
cod_comuna/cod_barrio NULL para esas filas, es correcto, no un error.

Tabla generica uso_suelo_pot (sql/31) -- mismo patron capa_geografica/
equipamiento_social del proyecto -- porque las 4 capas tienen esquemas de
atributos distintos entre si; tipo_capa discrimina cual es cual.

id_externo = id de feature WFS (estable, ya usado asi para comparendos/
homicidios de IDESC en el proyecto) + UNIQUE(id_fuente, id_externo).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import json
from datetime import date

import geopandas as gpd
from shapely.geometry import shape
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE = str(ROOT / "datos_raw/idesc_pot2014")
COD_MUNICIPIO_CALI = "76001"
WFS_URL = "https://ws-idesc.cali.gov.co/geoserver/wfs"

FUENTE = {
    "entidad": "Alcaldía de Santiago de Cali (Departamento Administrativo de Planeación Municipal / IDESC)",
    "nombre_dataset": "POT 2014 - Zonificación de uso del suelo, tratamientos urbanísticos, "
                       "clasificación de suelo y perímetro urbano",
    "url": f"{WFS_URL} (workspace pot_2014 y dapm; capas: nur_areas_actividad, "
           "nur_tratamientos_urbanisticos, pdt_dpa_clasificacion_suelo, bcs_lim_perimetro_urbano)",
    "licencia": None,
    "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
    "frecuencia_actualizacion": "sin_definir",
    "observaciones": (
        "POT 2014 (Acuerdo con vigencia extendida) confirmado VIGENTE en Cali al 03-sep-2026 -- "
        "el nuevo POT está en revisión del Consejo Territorial de Planeación, adopción esperada "
        "dic-2026, no adoptado aún. Investigado a pedido explícito como posible fuente catastral: "
        "NO trae avalúo ni geometría predio a predio, no resuelve ese hueco (ver predio_catastral). "
        "Cobertura: solo Cali (geoservidor municipal, no departamental)."
    ),
}


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def leer_geodataframe(nombre_archivo):
    with open(f"{BASE}\\{nombre_archivo}", encoding="utf-8") as f:
        data = json.load(f)
    ids = [feat["id"] for feat in data["features"]]
    props = [feat["properties"] for feat in data["features"]]
    geoms = [shape(feat["geometry"]) for feat in data["features"]]
    gdf = gpd.GeoDataFrame(props, geometry=geoms, crs="EPSG:6249")
    gdf["_feature_id"] = ids
    return gdf.to_crs(epsg=4326)


def cargar_capa(conn, id_fuente, filas, nombre_capa, municipios_bd_comuna, comunas_bd, barrios_bd):
    cargados = 0
    for r in filas:
        if r["cod_comuna"] is not None and r["cod_comuna"] not in comunas_bd:
            r["cod_comuna"] = None
        if r["cod_barrio"] is not None and r["cod_barrio"] not in barrios_bd:
            r["cod_barrio"] = None
        conn.execute(text("""
            INSERT INTO uso_suelo_pot
                (cod_municipio, cod_comuna, cod_barrio, tipo_capa, nombre, categoria,
                 anio_dato, id_fuente, id_externo, geom)
            VALUES
                (:cod_municipio, :cod_comuna, :cod_barrio, :tipo_capa, :nombre, :categoria,
                 :anio_dato, :id_fuente, :id_externo, ST_Multi(ST_GeomFromText(:wkt, 4326)))
            ON CONFLICT (id_fuente, id_externo) DO NOTHING
        """), {**r, "id_fuente": id_fuente})
        cargados += 1
    conn.execute(text("""
        INSERT INTO log_carga
            (id_fuente, tabla_destino, archivo_original, registros_leidos, registros_cargados,
             registros_error, estado, observaciones)
        VALUES (:idf, 'uso_suelo_pot', :arch, :leidos, :cargados, 0, 'exitoso', :obs)
    """), {"idf": id_fuente, "arch": nombre_capa, "leidos": len(filas), "cargados": cargados,
           "obs": f"Capa {nombre_capa} del POT 2014 de Cali (vigente)."})
    print(f"  {nombre_capa}: {cargados} filas (intentadas, protegidas por ON CONFLICT)")


def main():
    with engine.begin() as conn:
        comunas_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_comuna FROM comuna WHERE cod_municipio='76001'"))}
        barrios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_barrio FROM barrio WHERE cod_municipio='76001'"))}
        id_fuente = obtener_o_insertar_fuente(conn)

    # -- 1. Areas de actividad (zonificacion de uso del suelo) --------------
    print("\n[1/4] nur_areas_actividad...")
    gdf = leer_geodataframe("nur_areas_actividad.json")
    filas = []
    for _, row in gdf.iterrows():
        id_comuna = row.get("id_comuna")
        id_barrio = row.get("id_barrio")
        filas.append({
            "cod_municipio": COD_MUNICIPIO_CALI,
            "cod_comuna": f"76001{int(id_comuna):02d}" if id_comuna is not None else None,
            "cod_barrio": f"76001{int(id_barrio):04d}" if id_barrio is not None else None,
            "tipo_capa": "area_actividad",
            "nombre": str(row.get("nombre_act") or "Sin nombre")[:200],
            "categoria": str(row.get("vocacion") or row.get("tipo_activ") or "")[:200],
            "anio_dato": None,
            "id_externo": row["_feature_id"],
            "wkt": row.geometry.wkt,
        })
    with engine.begin() as conn:
        cargar_capa(conn, id_fuente, filas, "nur_areas_actividad", None, comunas_bd, barrios_bd)

    # -- 2. Tratamientos urbanisticos ---------------------------------------
    print("\n[2/4] nur_tratamientos_urbanisticos...")
    gdf = leer_geodataframe("nur_tratamientos_urbanisticos.json")
    filas = [{
        "cod_municipio": COD_MUNICIPIO_CALI, "cod_comuna": None, "cod_barrio": None,
        "tipo_capa": "tratamiento_urbanistico",
        "nombre": str(row.get("tratamient") or "Sin nombre")[:200],
        "categoria": str(row.get("codigo") or "")[:200],
        "anio_dato": None, "id_externo": row["_feature_id"], "wkt": row.geometry.wkt,
    } for _, row in gdf.iterrows()]
    with engine.begin() as conn:
        cargar_capa(conn, id_fuente, filas, "nur_tratamientos_urbanisticos", None, comunas_bd, barrios_bd)

    # -- 3. Clasificacion de suelo (urbano/rural/expansion) -----------------
    print("\n[3/4] pdt_dpa_clasificacion_suelo...")
    gdf = leer_geodataframe("pdt_dpa_clasificacion_suelo.json")
    filas = [{
        "cod_municipio": COD_MUNICIPIO_CALI, "cod_comuna": None, "cod_barrio": None,
        "tipo_capa": "clasificacion_suelo",
        "nombre": str(row.get("csunombre") or "Sin nombre")[:200],
        "categoria": None, "anio_dato": None,
        "id_externo": row["_feature_id"], "wkt": row.geometry.wkt,
    } for _, row in gdf.iterrows()]
    with engine.begin() as conn:
        cargar_capa(conn, id_fuente, filas, "pdt_dpa_clasificacion_suelo", None, comunas_bd, barrios_bd)

    # -- 4. Perimetro urbano --------------------------------------------------
    print("\n[4/4] bcs_lim_perimetro_urbano...")
    gdf = leer_geodataframe("bcs_lim_perimetro_urbano.json")
    filas = [{
        "cod_municipio": COD_MUNICIPIO_CALI, "cod_comuna": None, "cod_barrio": None,
        "tipo_capa": "perimetro_urbano",
        "nombre": str(row.get("nombre") or "PERIMETRO URBANO")[:200],
        "categoria": None, "anio_dato": int(row["anno"]) if row.get("anno") is not None else None,
        "id_externo": row["_feature_id"], "wkt": row.geometry.wkt,
    } for _, row in gdf.iterrows()]
    with engine.begin() as conn:
        cargar_capa(conn, id_fuente, filas, "bcs_lim_perimetro_urbano", None, comunas_bd, barrios_bd)

    # 36 de 21.179 poligonos de nur_areas_actividad traen auto-interseccion de
    # anillo en la fuente (verificado con ST_IsValidReason tras la primera
    # carga) -- se reparan con ST_MakeValid en vez de dejarlas invalidas.
    with engine.begin() as conn:
        n = conn.execute(text("""
            UPDATE uso_suelo_pot SET geom = ST_Multi(ST_MakeValid(geom))
            WHERE geom IS NOT NULL AND NOT ST_IsValid(geom)
        """)).rowcount
        if n:
            print(f"\nGeometrías reparadas (ST_MakeValid): {n}")

    print("\nListo.")


if __name__ == "__main__":
    main()

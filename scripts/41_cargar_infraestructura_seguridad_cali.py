"""
Cierre de la base de seguridad (Memoria Maestra v18 -> v19), segunda parte:
INFRAESTRUCTURA de seguridad ("CAI, estaciones, cuadrantes y camaras" del
documento fundacional), que faltaba por completo. 3 capas WFS del geoservidor
IDESC (solo existen para Cali; el resto del Valle no tiene geoservidor
equivalente, ver Memoria Maestra v18 3.3):

  - pot_2014:eqp_uba_seguridad_ciudadana (89 poligonos de edificaciones:
    34 CAI, 17 estaciones de policia, bomberos, defensa civil, inspecciones,
    etc.) -> equipamiento_social, barrio asignado por cruce espacial del
    CENTROIDE contra los poligonos de barrio (tecnica del script 22; centroide
    porque la capa es de poligonos de edificacion, no puntos).
  - movilidad:mt_sm_camaras_fotodeteccion (39 puntos) -> equipamiento_social,
    mismo cruce espacial. Son camaras de fotomulta (movilidad), se cargan como
    infraestructura de seguridad porque el documento fundacional lista
    "camaras" ahi y no existe una capa de camaras de vigilancia general.
  - idesc:mc_cuadrantes_mecal (287 poligonos de cuadrantes de vigilancia de
    la Policia Metropolitana de Cali) -> capa_geografica con
    tipo='cuadrante_policia' (nivel 4, agregado en
    sql/24_nivel_cuadrante_policia_20260715.sql). codigo = no_cuadra (llave
    MECAL completa), nombre = "Cuadrante <cuadrante> (<cai>)".

Descarga previa: curl directo (capas chicas, sin paginado) ->
datos_raw/idesc_seguridad/*.json el 2026-07-15.

Los tipos de eqp_uba_seguridad_ciudadana vienen como codigos (CAI, ESTPOL,
SUB-ESTPOL, DISTPOL, BOMBEROS, DEFENSACIVIL, INSPEC, SEGESTADO, BASE,
COMANDO, BRIGADA y 6 filas sin tipo) -- se traducen a etiquetas legibles con
prefijo "Seguridad - " via TIPOS_EQP; las filas sin tipo se cargan como
"Seguridad - Otro" en vez de descartarse (tienen nombre y geometria validos).

Proteccion de duplicados: id_externo = id del feature WFS (estable en
GeoServer para estas capas, mismo criterio que comparendos/homicidios) +
UNIQUE(id_fuente, id_externo) en equipamiento_social. capa_geografica no
tiene id_externo: se protege verificando existencia por (tipo, codigo) antes
de insertar, mismo patron que las cargas territoriales.
"""
from bigdata_common import ROOT  # noqa: E402
import json
from datetime import date

import geopandas as gpd
from shapely.geometry import Point, shape
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE = str(ROOT / "datos_raw/idesc_seguridad")
ANIO_SNAPSHOT = date.today().year
WFS_BASE_URL = "https://ws-idesc.cali.gov.co/geoserver/wfs"
COD_MUNICIPIO_CALI = "76001"

TIPOS_EQP = {
    "CAI": "Seguridad - CAI",
    "ESTPOL": "Seguridad - Estación de Policía",
    "SUB-ESTPOL": "Seguridad - Subestación de Policía",
    "DISTPOL": "Seguridad - Distrito de Policía",
    "COMANDO": "Seguridad - Comando de Policía",
    "BASE": "Seguridad - Base militar/policial",
    "BRIGADA": "Seguridad - Brigada militar",
    "BOMBEROS": "Seguridad - Estación de Bomberos",
    "DEFENSACIVIL": "Seguridad - Defensa Civil",
    "INSPEC": "Seguridad - Inspección de Policía",
    "SEGESTADO": "Seguridad - Seguridad del Estado",
}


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


def leer_capa(fname, como_centroide):
    """Lee un GeoJSON WFS (EPSG:6249) y devuelve GeoDataFrame en 4326.
    como_centroide=True colapsa poligonos a su centroide (para cruce a barrio)."""
    with open(f"{BASE}\\{fname}", encoding="utf-8") as f:
        data = json.load(f)
    rows, geoms = [], []
    for feat in data["features"]:
        props = dict(feat["properties"])
        props["_feature_id"] = feat["id"]
        rows.append(props)
        geoms.append(shape(feat["geometry"]))
    gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:6249")
    if como_centroide:
        gdf["geometry"] = gdf.geometry.centroid
    return gdf.to_crs(epsg=4326)


def cargar_equipamiento(nombre_capa, filas, fuente):
    print(f"\n--- {nombre_capa} -> equipamiento_social ---")
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn, fuente)
        cargados = 0
        for r in filas:
            conn.execute(text("""
                INSERT INTO equipamiento_social
                    (cod_barrio, tipo, nombre, anio_dato, id_fuente, id_externo)
                VALUES
                    (:cod_barrio, :tipo, :nombre, :anio_dato, :id_fuente, :id_externo)
                ON CONFLICT (id_fuente, id_externo) DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            cargados += 1
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'equipamiento_social', :archivo, :leidos, :cargados, 0, 'exitoso',
                 'Barrio asignado por cruce espacial del centroide (ST_Within via geopandas sjoin).')
        """), {"id_fuente": id_fuente, "archivo": nombre_capa,
               "leidos": len(filas), "cargados": cargados})
    print(f"  Insertados (protegidos por ON CONFLICT): {cargados}")


def main():
    print("[0/3] Poligonos de barrio de Cali para el cruce espacial...")
    with engine.connect() as conn:
        barrios = gpd.read_postgis(text("""
            SELECT codigo AS cod_barrio, geom
            FROM capa_geografica
            WHERE tipo = 'barrio' AND vigente = true AND codigo LIKE '76001%'
        """), conn, geom_col="geom")
    print(f"      Barrios: {len(barrios)}")

    # -- 1. Equipamientos de seguridad ciudadana --------------------------
    eqp = leer_capa("eqp_seguridad_ciudadana.json", como_centroide=True)
    join_eqp = gpd.sjoin(eqp, barrios, how="left", predicate="within")
    join_eqp = join_eqp[~join_eqp.index.duplicated(keep="first")]
    con_barrio = join_eqp[join_eqp["cod_barrio"].notna()]
    print(f"[1/3] Seguridad ciudadana: {len(eqp)} edificaciones, {len(con_barrio)} con barrio")
    filas = [{
        "cod_barrio": row["cod_barrio"],
        "tipo": TIPOS_EQP.get(row.get("tipo"), "Seguridad - Otro"),
        "nombre": str(row.get("nombre") or "Sin nombre").title()[:200],
        "anio_dato": ANIO_SNAPSHOT,
        "id_externo": row["_feature_id"],
    } for _, row in con_barrio.iterrows()]
    cargar_equipamiento("pot_2014:eqp_uba_seguridad_ciudadana", filas, {
        "entidad": "Alcaldía de Santiago de Cali (POT 2014 / IDESC)",
        "nombre_dataset": "Equipamientos de Seguridad Ciudadana (CAI, estaciones, bomberos, etc.)",
        "url": f"{WFS_BASE_URL} (capa pot_2014:eqp_uba_seguridad_ciudadana)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
        "frecuencia_actualizacion": "sin_definir",
    })

    # -- 2. Camaras de fotodeteccion ---------------------------------------
    cam = leer_capa("camaras_fotodeteccion.json", como_centroide=False)
    join_cam = gpd.sjoin(cam, barrios, how="left", predicate="within")
    join_cam = join_cam[~join_cam.index.duplicated(keep="first")]
    con_barrio_cam = join_cam[join_cam["cod_barrio"].notna()]
    print(f"\n[2/3] Cámaras fotodetección: {len(cam)} puntos, {len(con_barrio_cam)} con barrio")
    filas_cam = [{
        "cod_barrio": row["cod_barrio"],
        "tipo": "Seguridad - Cámara de fotodetección",
        "nombre": f"Cámara fotodetección {row.get('dircam') or row.get('idcam')}"[:200],
        "anio_dato": ANIO_SNAPSHOT,
        "id_externo": row["_feature_id"],
    } for _, row in con_barrio_cam.iterrows()]
    cargar_equipamiento("movilidad:mt_sm_camaras_fotodeteccion", filas_cam, {
        "entidad": "Alcaldía de Santiago de Cali (Secretaría de Movilidad / IDESC)",
        "nombre_dataset": "Cámaras de Fotodetección",
        "url": f"{WFS_BASE_URL} (capa movilidad:mt_sm_camaras_fotodeteccion)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
        "frecuencia_actualizacion": "sin_definir",
    })

    # -- 3. Cuadrantes de policia -> capa_geografica -----------------------
    print("\n[3/3] Cuadrantes MECAL -> capa_geografica")
    with open(f"{BASE}\\cuadrantes_mecal.json", encoding="utf-8") as f:
        data = json.load(f)
    gdf = gpd.GeoDataFrame(
        [feat["properties"] for feat in data["features"]],
        geometry=[shape(feat["geometry"]) for feat in data["features"]],
        crs="EPSG:6249",
    ).to_crs(epsg=4326)

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn, {
            "entidad": "Policía Metropolitana de Cali (MECAL) vía IDESC",
            "nombre_dataset": "Cuadrantes de Vigilancia Comunitaria (MECAL)",
            "url": f"{WFS_BASE_URL} (capa idesc:mc_cuadrantes_mecal)",
            "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
            "frecuencia_actualizacion": "sin_definir",
        })
        existentes = {r[0] for r in conn.execute(text(
            "SELECT codigo FROM capa_geografica WHERE tipo = 'cuadrante_policia'"
        ))}
        cargados = 0
        for _, row in gdf.iterrows():
            codigo = str(row.get("no_cuadra") or "").strip()
            if not codigo or codigo in existentes:
                continue
            geom_wkt = row.geometry.wkt
            conn.execute(text("""
                INSERT INTO capa_geografica
                    (tipo, nivel, codigo, nombre, id_fuente, fecha_carga, vigente, calidad_dato, geom)
                VALUES
                    ('cuadrante_policia', 4, :codigo, :nombre, :id_fuente, :fecha_carga, true, 'alta',
                     ST_Multi(ST_GeomFromText(:wkt, 4326)))
            """), {
                "codigo": codigo,
                "nombre": f"Cuadrante {row.get('cuadrante')} ({row.get('cai')})"[:200],
                "id_fuente": id_fuente,
                "fecha_carga": date.today(),
                "wkt": geom_wkt,
            })
            existentes.add(codigo)
            cargados += 1
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'capa_geografica', 'idesc:mc_cuadrantes_mecal', :leidos, :cargados, 0, 'exitoso',
                 'Cuadrantes de policia como tipo cuadrante_policia nivel 4 (sql/24). Idempotencia por (tipo, codigo).')
        """), {"id_fuente": id_fuente, "leidos": len(gdf), "cargados": cargados})
    print(f"  Insertados: {cargados} de {len(gdf)}")


if __name__ == "__main__":
    main()

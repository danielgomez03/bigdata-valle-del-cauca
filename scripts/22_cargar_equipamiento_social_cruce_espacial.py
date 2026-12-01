"""
Fase 1 (Capas 3-4) -- Carga de equipamiento_social para Cali, segunda tanda:
salud, deporte/recreacion y bienestar social (ICBF), via CRUCE ESPACIAL.

A diferencia de la primera tanda (script 21: educacion, bibliotecas,
infraestructura cultural), estas 3 capas del geoservidor IDESC NO traen un
codigo de barrio directo -- solo comuna en texto libre (salud, ICBF) o nada
en absoluto (deporte). Se resuelve el barrio por cruce espacial: cada capa
trae coordenada de punto (EPSG:6249, MAGNA-SIRGAS origen Cali), se
reproyecta a 4326 y se prueba contra los 339 poligonos de barrio de Cali ya
cargados en capa_geografica (predicate='within').

Esta tecnica se probo primero contra MANZANA (43.057 poligonos chicos) para
el analisis de homicidios de esta misma sesion y dio resultados poco
confiables (34% de cobertura, 15% de discrepancia con el barrio ya conocido)
porque los poligonos de manzana son demasiado chicos frente al error de
precision del geocodificador de la fuente. Contra BARRIO (poligonos mucho
mas grandes) el mismo metodo da 97-99.5% de cobertura en las 3 capas de
abajo -- se valido con una prueba de match rate antes de cargar, ver mensaje
de la sesion.

Capas:
  - salud:ads_ips_servicios -- 10.249 filas a nivel de SERVICIO (una IPS con
    5 servicios = 5 filas). Se deduplica por (habili, sede) a 4.068
    instalaciones unicas antes del cruce espacial -- equipamiento_social
    representa sitios, no servicios ofrecidos. cod_hab (habili+sede) se usa
    como id_externo.
  - deporte_recreacion:escenarios_deportivos -- 1.021 escenarios deportivos.
  - bienestar_social:oapi_usaii_icbf -- 1.382 centros de atencion a la
    primera infancia (hogares comunitarios, CDI, etc.)

Ninguna de las 3 trae un campo de fecha de actualizacion del dato (a
diferencia de educacion en el script 21) -- anio_dato queda como el anio de
la descarga (snapshot del inventario vigente), mismo criterio que se uso
para bibliotecas e infraestructura cultural en el script 21.

Proteccion de duplicados: id_externo + UNIQUE(id_fuente, id_externo), ya
agregado en sql/09_id_externo_equipamiento_social_20260708.sql (reutilizado,
no hace falta migracion nueva).
"""
from bigdata_common import ROOT  # noqa: E402
import json
from datetime import date

import geopandas as gpd
from shapely.geometry import Point
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE = str(ROOT / "datos_raw/alcaldia_cali_equipamiento")
ANIO_SNAPSHOT = date.today().year
WFS_BASE_URL = "https://ws-idesc.cali.gov.co/geoserver/wfs"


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


def leer_puntos(fname):
    with open(f"{BASE}\\{fname}", encoding="utf-8") as f:
        data = json.load(f)
    rows, geoms = [], []
    for feat in data["features"]:
        rows.append(feat["properties"])
        geoms.append(Point(feat["geometry"]["coordinates"]))
    return gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:6249").to_crs(epsg=4326)


def cargar_capa(nombre_capa, filas, fuente):
    print(f"\n--- {nombre_capa} ---")
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn, fuente)

    cargados = 0
    errores = 0
    for r in filas:
        try:
            with engine.begin() as conn:
                conn.execute(text("""
                    INSERT INTO equipamiento_social
                        (cod_barrio, tipo, nombre, anio_dato, id_fuente, id_externo)
                    VALUES
                        (:cod_barrio, :tipo, :nombre, :anio_dato, :id_fuente, :id_externo)
                    ON CONFLICT (id_fuente, id_externo) DO NOTHING
                """), {**r, "id_fuente": id_fuente})
            cargados += 1
        except Exception as e:
            errores += 1
            print(f"    error en id_externo={r['id_externo']}: {e}")

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'equipamiento_social', :archivo,
                 :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": nombre_capa,
            "leidos": len(filas), "cargados": cargados, "errores": errores,
            "estado": "exitoso" if errores == 0 else "parcial",
            "obs": "Barrio asignado por cruce espacial (ST_Within contra poligonos de barrio), no por codigo directo.",
        })
    print(f"  Cargados (intentados, protegidos por ON CONFLICT): {cargados} | Errores: {errores}")


def main():
    print("[0/4] Cargando poligonos de barrio de Cali para el cruce espacial...")
    with engine.connect() as conn:
        barrios = gpd.read_postgis(text("""
            SELECT codigo AS cod_barrio, geom
            FROM capa_geografica
            WHERE tipo = 'barrio' AND vigente = true AND codigo LIKE '76001%'
        """), conn, geom_col="geom")
    print(f"      Barrios: {len(barrios)}")

    # -- Salud ----------------------------------------------------------
    salud = leer_puntos("ads_ips_servicios.json")
    salud_dedup = salud.drop_duplicates(subset=["habili", "sede"], keep="first").copy()
    print(f"[1/4] Salud: {len(salud)} filas de servicio -> {len(salud_dedup)} instalaciones unicas tras dedup")
    join_salud = gpd.sjoin(salud_dedup, barrios, how="left", predicate="within")
    join_salud = join_salud[~join_salud.index.duplicated(keep="first")]
    salud_filas = [{
        "cod_barrio": row["cod_barrio"],
        "tipo": "Salud",
        "nombre": str(row["nombre_ips"]).title()[:200],
        "anio_dato": ANIO_SNAPSHOT,
        "id_externo": str(row["cod_hab"]),
    } for _, row in join_salud[join_salud["cod_barrio"].notna()].iterrows()]
    cargar_capa("salud:ads_ips_servicios", salud_filas, {
        "entidad": "Alcaldía de Santiago de Cali (Secretaría de Salud / IDESC)",
        "nombre_dataset": "IPS y Servicios de Salud (instalaciones únicas)",
        "url": f"{WFS_BASE_URL} (capa salud:ads_ips_servicios, deduplicada por habili+sede)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
        "frecuencia_actualizacion": "sin_definir",
    })

    # -- Deporte y recreacion --------------------------------------------
    deporte = leer_puntos("escenarios_deportivos.json")
    print(f"\n[2/4] Deporte: {len(deporte)} escenarios")
    join_dep = gpd.sjoin(deporte, barrios, how="left", predicate="within")
    join_dep = join_dep[~join_dep.index.duplicated(keep="first")]
    deporte_filas = [{
        "cod_barrio": row["cod_barrio"],
        "tipo": "Deporte y recreación",
        "nombre": str(row["nombre"]).title()[:200],
        "anio_dato": ANIO_SNAPSHOT,
        "id_externo": str(row["id"]),
    } for _, row in join_dep[join_dep["cod_barrio"].notna()].iterrows()]
    cargar_capa("deporte_recreacion:escenarios_deportivos", deporte_filas, {
        "entidad": "Alcaldía de Santiago de Cali (Secretaría de Deporte y Recreación / IDESC)",
        "nombre_dataset": "Escenarios Deportivos",
        "url": f"{WFS_BASE_URL} (capa deporte_recreacion:escenarios_deportivos)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
        "frecuencia_actualizacion": "sin_definir",
    })

    # -- Bienestar social (ICBF) ------------------------------------------
    icbf = leer_puntos("oapi_usaii_icbf.json")
    print(f"\n[3/4] ICBF: {len(icbf)} centros")
    join_icbf = gpd.sjoin(icbf, barrios, how="left", predicate="within")
    join_icbf = join_icbf[~join_icbf.index.duplicated(keep="first")]
    icbf_filas = [{
        "cod_barrio": row["cod_barrio"],
        "tipo": "Bienestar social (ICBF)",
        "nombre": str(row["icbf"]).title()[:200],
        "anio_dato": ANIO_SNAPSHOT,
        "id_externo": str(row["idicbf"]),
    } for _, row in join_icbf[join_icbf["cod_barrio"].notna()].iterrows()]
    cargar_capa("bienestar_social:oapi_usaii_icbf", icbf_filas, {
        "entidad": "Alcaldía de Santiago de Cali (ICBF / IDESC)",
        "nombre_dataset": "Unidades de Atención a la Primera Infancia (ICBF)",
        "url": f"{WFS_BASE_URL} (capa bienestar_social:oapi_usaii_icbf)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
        "frecuencia_actualizacion": "sin_definir",
    })

    print("\n[4/4] Listo.")


if __name__ == "__main__":
    main()

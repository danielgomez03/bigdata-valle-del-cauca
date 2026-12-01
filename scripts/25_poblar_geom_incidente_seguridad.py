"""
Fase 1 -- Poblar retroactivamente incidente_seguridad.geom para los 17.536
homicidios ya cargados (script 20), usando la coordenada exacta del archivo
crudo original (datos_raw/alcaldia_cali_seguridad/ps_os_homicidios.json,
EPSG:6249) reproyectada a 4326.

Cruce por id_externo (el gid de la fuente, guardado en la carga original) +
id_fuente -- mismo criterio que la proteccion de duplicados de la tabla.
Idempotente: solo actualiza filas con geom IS NULL, asi que reejecutar no
tiene efecto una vez poblado.
"""
from bigdata_common import ROOT  # noqa: E402
import json

import geopandas as gpd
from shapely.geometry import Point
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/alcaldia_cali_seguridad/ps_os_homicidios.json")
)
NOMBRE_DATASET = "Observatorio de Seguridad - Homicidios"


def main():
    with engine.begin() as conn:
        id_fuente = conn.execute(text("""
            SELECT id_fuente FROM fuente_dato WHERE nombre_dataset = :n
        """), {"n": NOMBRE_DATASET}).scalar()
    if id_fuente is None:
        raise SystemExit(f"No se encontro fuente_dato para '{NOMBRE_DATASET}'")
    print(f"id_fuente = {id_fuente}")

    with open(ARCHIVO, encoding="utf-8") as f:
        data = json.load(f)

    gids, geoms = [], []
    for feat in data["features"]:
        gids.append(str(feat["properties"]["gid"]))
        geoms.append(Point(feat["geometry"]["coordinates"]))

    gdf = gpd.GeoDataFrame({"gid": gids}, geometry=geoms, crs="EPSG:6249").to_crs(epsg=4326)
    print(f"Puntos leidos del archivo crudo: {len(gdf)}")

    actualizados = 0
    sin_match = 0
    for _, row in gdf.iterrows():
        with engine.begin() as conn:
            r = conn.execute(text("""
                UPDATE incidente_seguridad
                SET geom = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)
                WHERE id_fuente = :id_fuente AND id_externo = :gid AND geom IS NULL
            """), {"lon": row.geometry.x, "lat": row.geometry.y,
                    "id_fuente": id_fuente, "gid": row["gid"]})
            if r.rowcount:
                actualizados += 1
            else:
                sin_match += 1

    print(f"Actualizados: {actualizados} | Sin match o ya poblados: {sin_match}")

    with engine.connect() as conn:
        total = conn.execute(text(
            "SELECT count(*) FROM incidente_seguridad WHERE geom IS NOT NULL"
        )).scalar()
        print(f"Total con geom en la tabla: {total}")


if __name__ == "__main__":
    main()

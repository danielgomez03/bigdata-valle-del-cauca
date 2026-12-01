"""
Carga la capa "Zona Urbana MGN" (backlog documentado desde la memoria v2/v3,
nunca cargado) a capa_geografica nivel=4 tipo='zona_urbana'.

OJO: el campo dpto_ccdgo del shapefile fuente trae SIEMPRE '76' en las 8161
filas nacionales -- es un error del archivo origen, no filtra nada. El campo
confiable para aislar Valle es mpio_cdpmp (codigo DANE de municipio completo,
5 digitos), que sí varia correctamente por fila. Se verifico: 561 filas para
Valle, 0 duplicados en zu_cdivi, cubre los 42 municipios.
"""
from bigdata_common import ROOT, registrar_fuente, registrar_log_carga  # noqa: E402
import geopandas as gpd
from sqlalchemy import text
from datetime import date
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "mapas/dane_mgn_zona_urbana/MGN_URB_ZONA_URBANA.shp")

FUENTE = {
    "entidad":        "DANE",
    "nombre_dataset": "MGN - Zona Urbana (MGN_URB_ZONA_URBANA)",
    "url":            "mapas/dane_mgn_zona_urbana/",
    "confiabilidad":  "alta",
    "fecha_descarga": date.today(),
    "fecha_dato":     None,
}


def obtener_o_insertar_fuente():
    with engine.begin() as conn:
        return registrar_fuente(conn, FUENTE)


def registrar_log(id_fuente, tabla, leidos, cargados, errores, estado):
    registrar_log_carga(engine, id_fuente, tabla, ARCHIVO, leidos, cargados, errores, estado)


print("=" * 60)
print("Zona Urbana MGN - Valle del Cauca")
print("=" * 60)

print("\n[1/4] Leyendo shapefile y filtrando por mpio_cdpmp...")
gdf = gpd.read_file(ARCHIVO)
gdf = gdf[gdf["mpio_cdpmp"].astype(str).str.startswith("76")].copy()
print(f"      Filas Valle: {len(gdf)}")
if gdf.crs is None or gdf.crs.to_epsg() != 4326:
    gdf = gdf.to_crs(epsg=4326)

registros_leidos = len(gdf)

with engine.connect() as conn:
    mpios_bd = {r[0] for r in conn.execute(text("SELECT cod_municipio FROM municipio")).fetchall()}
faltan = set(gdf["mpio_cdpmp"].astype(str).unique()) - mpios_bd
if faltan:
    print(f"  ADVERTENCIA cod_municipio sin match: {faltan}")
    gdf = gdf[~gdf["mpio_cdpmp"].astype(str).isin(faltan)]
else:
    print(f"  OK: los {gdf['mpio_cdpmp'].nunique()} municipios cruzan contra la tabla municipio")

id_fuente = obtener_o_insertar_fuente()

print("\n[2/4] Insertando en capa_geografica (nivel=4, tipo=zona_urbana)...")
sql = """
    INSERT INTO capa_geografica (tipo, nivel, codigo, nombre, id_fuente, geom)
    VALUES ('zona_urbana', 4, :codigo, :nombre, :id_fuente, ST_SetSRID(ST_GeomFromText(:wkt), 4326))
    ON CONFLICT (tipo, codigo) WHERE vigente DO NOTHING
"""
cargados = 0; errores = 0; err_detalle = []
for _, row in gdf.iterrows():
    try:
        with engine.begin() as conn:
            conn.execute(text(sql), {
                "codigo": row["zu_cdivi"],
                "nombre": row["zu_cnmbre"],
                "id_fuente": id_fuente,
                "wkt": row["geometry"].wkt,
            })
        cargados += 1
    except Exception as e:
        errores += 1
        err_detalle.append(f"{row['zu_cdivi']}: {e}")

estado = "exitoso" if errores == 0 else ("parcial" if cargados > 0 else "fallido")
registrar_log(id_fuente, "capa_geografica", registros_leidos, cargados, errores, estado)
print(f"  -> {cargados} cargadas | {errores} errores | estado: {estado}")

print("\n[3/4] Validación:")
with engine.connect() as conn:
    total = conn.execute(text("SELECT COUNT(*) FROM capa_geografica WHERE tipo='zona_urbana'")).scalar()
    inv = conn.execute(text(
        "SELECT COUNT(*) FROM capa_geografica WHERE tipo='zona_urbana' AND NOT ST_IsValid(geom)"
    )).scalar()
    print(f"  Total capa_geografica (zona_urbana): {total}  (esperado: {registros_leidos})")
    print(f"  Geometrías inválidas: {inv}")

print("\n[4/4] Errores (si los hubo):")
for e in err_detalle[:10]:
    print(f"  {e}")

print("\nScript 15 finalizado.")

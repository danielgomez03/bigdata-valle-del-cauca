"""
Carga los barrios de Santiago de Cali desde el WFS oficial de la Alcaldia (IDESC),
dataset "Barrios de Santiago de Cali" (datos.cali.gov.co / geoserver idesc:mc_barrios).

cod_barrio  = cod_municipio(76001) + id_barrio.zfill(4)   -> 9 caracteres
cod_comuna  = cod_municipio(76001) + comuna.zfill(2)      -> 7 caracteres (ya existe en tabla comuna)
"""
from bigdata_common import ROOT, registrar_fuente, registrar_log_carga  # noqa: E402
import geopandas as gpd
from sqlalchemy import text
from datetime import date
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "mapas/alcaldia_cali_barrios/mc_barrios.geojson")
COD_MUNICIPIO_CALI = "76001"

FUENTE = {
    "entidad":        "Alcaldía de Santiago de Cali (IDESC)",
    "nombre_dataset": "Barrios de Santiago de Cali",
    "url":            "https://datos.cali.gov.co/dataset/servicio-wms-barrios-de-cali (WFS: ws-idesc.cali.gov.co/geoserver/idesc, layer mc_barrios)",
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
print("FASE 1f - Carga de barrios (Santiago de Cali)")
print("=" * 60)

print("\n[1/5] Leyendo GeoJSON...")
gdf = gpd.read_file(ARCHIVO)
print(f"      Filas: {len(gdf)} | CRS original: {gdf.crs}")
gdf = gdf.to_crs(epsg=4326)

gdf["cod_municipio"] = COD_MUNICIPIO_CALI
gdf["cod_comuna"] = COD_MUNICIPIO_CALI + gdf["comuna"].astype(str).str.zfill(2)
gdf["cod_barrio"] = COD_MUNICIPIO_CALI + gdf["id_barrio"].astype(str).str.zfill(4)
gdf["nombre"] = gdf["barrio"].astype(str).str.strip()

registros_leidos = len(gdf)
print(f"      Comunas distintas: {gdf['cod_comuna'].nunique()} | cod_barrio duplicados: {gdf['cod_barrio'].duplicated().sum()}")

# Diagnostico FK previo
with engine.connect() as conn:
    comunas_bd = {r[0] for r in conn.execute(text("SELECT cod_comuna FROM comuna")).fetchall()}

faltantes = set(gdf["cod_comuna"].unique()) - comunas_bd
if faltantes:
    print(f"\n  ADVERTENCIA cod_comuna no encontrados en BD: {sorted(faltantes)}")
    gdf = gdf[~gdf["cod_comuna"].isin(faltantes)]
    print(f"  Cargando solo: {len(gdf)} registros validos")
else:
    print(f"  OK: todos los cod_comuna existen en BD")

id_fuente = obtener_o_insertar_fuente()

# -- Insercion tabla barrio ----------------------------------------------------
print("\n[2/5] Insertando en tabla barrio...")
cargados_b = 0; errores_b = 0; err_b = []
for _, row in gdf.iterrows():
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO barrio (cod_barrio, cod_comuna, cod_municipio, nombre, id_fuente)
                VALUES (:cod_barrio, :cod_comuna, :cod_municipio, :nombre, :id_fuente)
                ON CONFLICT (cod_barrio) DO NOTHING
            """), {
                "cod_barrio": row["cod_barrio"], "cod_comuna": row["cod_comuna"],
                "cod_municipio": row["cod_municipio"], "nombre": row["nombre"],
                "id_fuente": id_fuente,
            })
            cargados_b += 1
    except Exception as e:
        errores_b += 1
        err_b.append(f"{row['cod_barrio']}: {e}")

estado_b = "exitoso" if errores_b == 0 else ("parcial" if cargados_b > 0 else "fallido")
registrar_log(id_fuente, "barrio", registros_leidos, cargados_b, errores_b, estado_b)
print(f"  -> barrio: {cargados_b} cargados | {errores_b} errores")

# -- Insercion capa_geografica (nivel=4, tipo=barrio) --------------------------
print("\n[3/5] Insertando en capa_geografica (nivel=4, tipo=barrio)...")
cargados_c = 0; errores_c = 0; err_c = []
for _, row in gdf.iterrows():
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO capa_geografica (tipo, nivel, codigo, nombre, id_fuente, geom)
                VALUES ('barrio', 4, :codigo, :nombre, :id_fuente, ST_SetSRID(ST_GeomFromText(:wkt), 4326))
                ON CONFLICT (tipo, codigo) WHERE vigente DO NOTHING
            """), {
                "codigo": row["cod_barrio"], "nombre": row["nombre"],
                "id_fuente": id_fuente, "wkt": row["geometry"].wkt,
            })
            cargados_c += 1
    except Exception as e:
        errores_c += 1
        err_c.append(f"{row['cod_barrio']}: {e}")

estado_c = "exitoso" if errores_c == 0 else ("parcial" if cargados_c > 0 else "fallido")
registrar_log(id_fuente, "capa_geografica", registros_leidos, cargados_c, errores_c, estado_c)
print(f"  -> capa_geografica: {cargados_c} cargados | {errores_c} errores")

# -- Validacion -----------------------------------------------------------------
print("\n[4/5] Validacion:")
with engine.connect() as conn:
    total_b = conn.execute(text("SELECT COUNT(*) FROM barrio")).scalar()
    total_c = conn.execute(text("SELECT COUNT(*) FROM capa_geografica WHERE tipo='barrio'")).scalar()
    invalidas = conn.execute(text(
        "SELECT COUNT(*) FROM capa_geografica WHERE tipo='barrio' AND NOT ST_IsValid(geom)"
    )).scalar()
    huerf_manzana = conn.execute(text(
        "SELECT COUNT(*) FROM manzana WHERE cod_barrio IS NOT NULL AND cod_barrio NOT IN (SELECT cod_barrio FROM barrio)"
    )).scalar()
    print(f"  Total barrio: {total_b}  (esperado: {registros_leidos})")
    print(f"  Total capa_geografica (barrio): {total_c}")
    print(f"  Geometrias invalidas: {invalidas}")
    print(f"  manzana.cod_barrio huerfano: {huerf_manzana}")

print("\n[5/5] Errores (si los hubo):")
for e in (err_b + err_c)[:10]:
    print(f"  {e}")

print("\nScript 10 finalizado.")

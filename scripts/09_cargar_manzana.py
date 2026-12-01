from bigdata_common import ROOT, registrar_fuente, registrar_log_carga  # noqa: E402
import geopandas as gpd
from sqlalchemy import text
from datetime import date
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_procesados/censal_valle.gpkg")
)

FUENTE = {
    "entidad":        "DANE",
    "nombre_dataset": "MGN 2018 - Cartografía censal (manzana) - Valle del Cauca",
    "url":            "DANE Geoportal - Marco Geoestadístico Nacional",
    "confiabilidad":  "alta",
    "fecha_descarga": date.today(),
    "fecha_dato":     None,
}

BATCH_SIZE = 2000  # 43k filas: individual por fila es demasiado lento, se usa lote + fallback fila a fila si el lote falla

def obtener_o_insertar_fuente():
    with engine.begin() as conn:
        return registrar_fuente(conn, FUENTE)

def registrar_log(id_fuente, tabla, leidos, cargados, errores, estado):
    registrar_log_carga(engine, id_fuente, tabla, ARCHIVO, leidos, cargados, errores, estado)

def insertar_por_lotes(sql, filas, batch_size=BATCH_SIZE):
    """Inserta `filas` (lista de dicts) con SQL parametrizado. Intenta por lote;
    si un lote falla completo, reintenta fila a fila para no perder el lote entero
    por un solo registro malo."""
    cargados = 0
    errores = 0
    err_detalle = []
    for i in range(0, len(filas), batch_size):
        lote = filas[i:i + batch_size]
        try:
            with engine.begin() as conn:
                conn.execute(text(sql), lote)
            cargados += len(lote)
        except Exception:
            for fila in lote:
                try:
                    with engine.begin() as conn:
                        conn.execute(text(sql), fila)
                    cargados += 1
                except Exception as e:
                    errores += 1
                    err_detalle.append(f"{fila}: {e}")
        print(f"    ... {min(i + batch_size, len(filas))}/{len(filas)}", end="\r")
    print()
    return cargados, errores, err_detalle

# -- Lectura -----------------------------------------------------------------
print("=" * 60)
print("FASE 1i - Carga de manzana + capa_geografica (nivel 5)")
print("=" * 60)

print(f"\n[1/5] Leyendo GeoPackage (layer=manzana)...")
gdf = gpd.read_file(ARCHIVO, layer="manzana")
print(f"      Filas: {len(gdf)}")
registros_leidos = len(gdf)

# Diagnostico FK previo
with engine.connect() as conn:
    secciones_bd = {r[0] for r in conn.execute(text("SELECT cod_seccion FROM seccion_censal")).fetchall()}

faltantes = set(gdf["cod_seccion"].unique()) - secciones_bd
if faltantes:
    print(f"\n  ADVERTENCIA cod_seccion no encontrados en BD: {len(faltantes)} codigos, ej: {sorted(faltantes)[:5]}")
    gdf = gdf[~gdf["cod_seccion"].isin(faltantes)]
    print(f"  Cargando solo: {len(gdf)} registros validos")
else:
    print(f"  OK: todas las cod_seccion existen en BD")

id_fuente = obtener_o_insertar_fuente()

# -- Insercion tabla manzana (sin geometria) ----------------------------------
print("\n[2/5] Insertando en tabla manzana (por lotes)...")
filas_manzana = [
    {"cod_manzana": r["cod_manzana"], "cod_seccion": r["cod_seccion"], "id_fuente": id_fuente}
    for _, r in gdf.iterrows()
]
sql_manzana = """
    INSERT INTO manzana (cod_manzana, cod_seccion, id_fuente)
    VALUES (:cod_manzana, :cod_seccion, :id_fuente)
    ON CONFLICT (cod_manzana) DO NOTHING
"""
cargados_m, errores_m, err_m = insertar_por_lotes(sql_manzana, filas_manzana)
print(f"  -> manzana: {cargados_m} cargados | {errores_m} errores")

estado_m = "exitoso" if errores_m == 0 else ("parcial" if cargados_m > 0 else "fallido")
registrar_log(id_fuente, "manzana", registros_leidos, cargados_m, errores_m, estado_m)

# -- Insercion capa_geografica (con geometria) --------------------------------
print("\n[3/5] Insertando en capa_geografica (nivel=5, tipo=manzana, por lotes)...")
filas_capa = [
    {
        "tipo": "manzana", "nivel": 5, "codigo": r["cod_manzana"], "nombre": r["cod_manzana"],
        "id_fuente": id_fuente, "wkt": r["geometry"].wkt,
    }
    for _, r in gdf.iterrows()
]
sql_capa = """
    INSERT INTO capa_geografica (tipo, nivel, codigo, nombre, id_fuente, geom)
    VALUES (:tipo, :nivel, :codigo, :nombre, :id_fuente, ST_SetSRID(ST_GeomFromText(:wkt), 4326))
    ON CONFLICT (tipo, codigo) WHERE vigente DO NOTHING
"""
cargados_c, errores_c, err_c = insertar_por_lotes(sql_capa, filas_capa)
print(f"  -> capa_geografica: {cargados_c} cargados | {errores_c} errores")

estado_c = "exitoso" if errores_c == 0 else ("parcial" if cargados_c > 0 else "fallido")
registrar_log(id_fuente, "capa_geografica", registros_leidos, cargados_c, errores_c, estado_c)

# -- Validacion ----------------------------------------------------------------
print("\n[4/5] Validacion:")
with engine.connect() as conn:
    total_m = conn.execute(text("SELECT COUNT(*) FROM manzana")).scalar()
    total_c = conn.execute(text("SELECT COUNT(*) FROM capa_geografica WHERE tipo='manzana'")).scalar()
    invalidas = conn.execute(text(
        "SELECT COUNT(*) FROM capa_geografica WHERE tipo='manzana' AND NOT ST_IsValid(geom)"
    )).scalar()
    print(f"  Total manzana: {total_m}  (esperado: {registros_leidos})")
    print(f"  Total capa_geografica (manzana): {total_c}")
    print(f"  Geometrias invalidas: {invalidas}")

print("\n[5/5] Errores (si los hubo):")
for e in (err_m + err_c)[:10]:
    print(f"  {e}")

print("\nScript 09 finalizado.")

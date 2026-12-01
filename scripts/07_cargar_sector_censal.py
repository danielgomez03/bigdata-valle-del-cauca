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
    "nombre_dataset": "MGN 2018 - Cartografía censal (sector rural/urbano) - Valle del Cauca",
    "url":            "DANE Geoportal - Marco Geoestadístico Nacional",
    "confiabilidad":  "alta",
    "fecha_descarga": date.today(),
    "fecha_dato":     None,
}

def obtener_o_insertar_fuente():
    with engine.begin() as conn:
        return registrar_fuente(conn, FUENTE)

def registrar_log(id_fuente, tabla, leidos, cargados, errores, estado):
    registrar_log_carga(engine, id_fuente, tabla, ARCHIVO, leidos, cargados, errores, estado)

# ── Lectura ───────────────────────────────────────────────────────────────────
print("=" * 60)
print("FASE 1 (censal) — Carga de sector_censal")
print("=" * 60)

print(f"\n[1/4] Leyendo GeoPackage (layer=sector_censal)...")
gdf = gpd.read_file(ARCHIVO, layer="sector_censal", ignore_geometry=True)
df = gdf[["cod_sector", "cod_municipio", "tipo_sector"]].copy()
print(f"      Filas: {len(df)}")

registros_leidos = len(df)
print(f"\n[2/4] Por tipo: {df['tipo_sector'].value_counts().to_dict()}")
print(f"      Municipios: {df['cod_municipio'].nunique()}")

# Diagnóstico FK previo
with engine.connect() as conn:
    mpios_bd = {r[0] for r in conn.execute(text("SELECT cod_municipio FROM municipio")).fetchall()}

mpios_faltantes = set(df["cod_municipio"].unique()) - mpios_bd
if mpios_faltantes:
    print(f"\n  ⚠ cod_municipio no encontrados en BD: {sorted(mpios_faltantes)}")
    df = df[~df["cod_municipio"].isin(mpios_faltantes)]
    print(f"  Cargando solo: {len(df)} registros válidos")
else:
    print(f"  ✅ Todos los cod_municipio existen en BD")

# ── Inserción — una transacción por fila ─────────────────────────────────────
print("\n[3/4] Insertando en BD...")
id_fuente = obtener_o_insertar_fuente()
cargados = 0; errores = 0; err_detalle = []

for _, row in df.iterrows():
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO sector_censal
                    (cod_sector, cod_municipio, tipo_sector, id_fuente)
                VALUES
                    (:cod_sector, :cod_municipio, :tipo_sector, :id_fuente)
                ON CONFLICT (cod_sector) DO NOTHING
            """), {
                "cod_sector":    row["cod_sector"],
                "cod_municipio": row["cod_municipio"],
                "tipo_sector":   row["tipo_sector"],
                "id_fuente":     id_fuente,
            })
            cargados += 1
    except Exception as e:
        errores += 1
        err_detalle.append(f"{row['cod_sector']}: {e}")

estado = "exitoso" if errores == 0 else ("parcial" if cargados > 0 else "fallido")
registrar_log(id_fuente, "sector_censal", registros_leidos, cargados, errores, estado)
print(f"  → {cargados} cargados | {errores} errores | estado: {estado}")

# ── Validación ────────────────────────────────────────────────────────────────
print("\n[4/4] Validación:")
with engine.connect() as conn:
    total = conn.execute(text("SELECT COUNT(*) FROM sector_censal")).scalar()
    print(f"  Total sector_censal: {total}  (esperado: {registros_leidos})")
    for tipo, n in conn.execute(text(
        "SELECT tipo_sector, COUNT(*) FROM sector_censal GROUP BY tipo_sector ORDER BY tipo_sector"
    )).fetchall():
        print(f"    {tipo}: {n}")

if err_detalle:
    print("\n⚠ Errores:")
    for e in err_detalle[:10]: print(f"  {e}")

print("\n✅ Script 07 finalizado.")

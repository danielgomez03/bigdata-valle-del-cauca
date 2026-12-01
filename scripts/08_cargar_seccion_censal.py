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
    "nombre_dataset": "MGN 2018 - Cartografía censal (sección urbana/rural) - Valle del Cauca",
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

# -- Lectura ---------------------------------------------------------------
print("=" * 60)
print("FASE 1 (censal) - Carga de seccion_censal")
print("=" * 60)

print(f"\n[1/4] Leyendo GeoPackage (layer=seccion_censal)...")
gdf = gpd.read_file(ARCHIVO, layer="seccion_censal", ignore_geometry=True)
df = gdf[["cod_seccion", "cod_sector"]].copy()
print(f"      Filas: {len(df)}")

registros_leidos = len(df)

# Diagnostico FK previo
with engine.connect() as conn:
    sectores_bd = {r[0] for r in conn.execute(text("SELECT cod_sector FROM sector_censal")).fetchall()}

faltantes = set(df["cod_sector"].unique()) - sectores_bd
if faltantes:
    print(f"\n  ADVERTENCIA cod_sector no encontrados en BD: {sorted(faltantes)[:10]}")
    df = df[~df["cod_sector"].isin(faltantes)]
    print(f"  Cargando solo: {len(df)} registros validos")
else:
    print(f"  OK: todos los cod_sector existen en BD")

# -- Insercion - una transaccion por fila -----------------------------------
print("\n[3/4] Insertando en BD...")
id_fuente = obtener_o_insertar_fuente()
cargados = 0; errores = 0; err_detalle = []

for _, row in df.iterrows():
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO seccion_censal
                    (cod_seccion, cod_sector, id_fuente)
                VALUES
                    (:cod_seccion, :cod_sector, :id_fuente)
                ON CONFLICT (cod_seccion) DO NOTHING
            """), {
                "cod_seccion": row["cod_seccion"],
                "cod_sector":  row["cod_sector"],
                "id_fuente":   id_fuente,
            })
            cargados += 1
    except Exception as e:
        errores += 1
        err_detalle.append(f"{row['cod_seccion']}: {e}")

estado = "exitoso" if errores == 0 else ("parcial" if cargados > 0 else "fallido")
registrar_log(id_fuente, "seccion_censal", registros_leidos, cargados, errores, estado)
print(f"  -> {cargados} cargados | {errores} errores | estado: {estado}")

# -- Validacion --------------------------------------------------------------
print("\n[4/4] Validacion:")
with engine.connect() as conn:
    total = conn.execute(text("SELECT COUNT(*) FROM seccion_censal")).scalar()
    print(f"  Total seccion_censal: {total}  (esperado: {registros_leidos})")

if err_detalle:
    print("\n Errores:")
    for e in err_detalle[:10]: print(f"  {e}")

print("\nScript 08 finalizado.")

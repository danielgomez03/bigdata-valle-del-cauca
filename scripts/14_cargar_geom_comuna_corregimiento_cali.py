"""
Carga las geometrias de comuna y corregimiento de Santiago de Cali (22 + 15)
a capa_geografica nivel=3, desde los shapefiles oficiales de la Alcaldia
(mapas/gis_alcaldia_layers/comunas y /corregimientos).

comuna: cruza directo por numero (comuna.shp trae 'comuna' 1-22) -> cod_comuna = 76001 + numero.zfill(2)
corregimiento: no trae el codigo DANE, se cruza por nombre normalizado contra
la tabla corregimiento (igual tecnica que se uso para divipole_municipio).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import re
import unicodedata
import geopandas as gpd
from sqlalchemy import text
from datetime import date
from db_conn import get_engine

engine = get_engine()

ARCHIVO_COMUNAS = str(ROOT / "mapas/gis_alcaldia_layers/comunas/Comunas.shp")
ARCHIVO_CORREG = str(ROOT / "mapas/gis_alcaldia_layers/corregimientos/Corregimientos.shp")
COD_MUNICIPIO_CALI = "76001"

FUENTE = {
    "entidad":        "Alcaldía de Santiago de Cali",
    "nombre_dataset": "Comunas y Corregimientos de Santiago de Cali (geometría, ArcGIS Hub)",
    "url":            "mapas/gis_alcaldia_layers/comunas, /corregimientos",
    "confiabilidad":  "alta",
    "fecha_descarga": date.today(),
    "fecha_dato":     None,
}


def normaliza(s):
    s = str(s).upper().strip()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ", s)).strip()


def obtener_o_insertar_fuente():
    with engine.begin() as conn:
        return registrar_fuente(conn, FUENTE)


def registrar_log(id_fuente, tabla, leidos, cargados, errores, estado):
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado)
            VALUES
                (:id_fuente, :tabla_destino, :archivo_original,
                 :registros_leidos, :registros_cargados, :registros_error, :estado)
        """), {
            "id_fuente": id_fuente, "tabla_destino": tabla,
            "archivo_original": ARCHIVO_COMUNAS, "registros_leidos": leidos,
            "registros_cargados": cargados, "registros_error": errores,
            "estado": estado,
        })


def insertar_capa(filas, id_fuente):
    sql = """
        INSERT INTO capa_geografica (tipo, nivel, codigo, nombre, id_fuente, geom)
        VALUES (:tipo, :nivel, :codigo, :nombre, :id_fuente, ST_SetSRID(ST_GeomFromText(:wkt), 4326))
        ON CONFLICT (tipo, codigo) WHERE vigente DO NOTHING
    """
    cargados = 0; errores = 0; err = []
    for fila in filas:
        try:
            with engine.begin() as conn:
                conn.execute(text(sql), fila)
            cargados += 1
        except Exception as e:
            errores += 1
            err.append(f"{fila['codigo']}: {e}")
    return cargados, errores, err


print("=" * 60)
print("FASE 1h - Geometrías de comuna y corregimiento (Cali)")
print("=" * 60)
id_fuente = obtener_o_insertar_fuente()

# --- COMUNAS ---------------------------------------------------------------
print("\n[1/4] Comunas...")
gdf_c = gpd.read_file(ARCHIVO_COMUNAS).to_crs(epsg=4326)
gdf_c["cod_comuna"] = COD_MUNICIPIO_CALI + gdf_c["comuna"].astype(int).astype(str).str.zfill(2)

with engine.connect() as conn:
    comunas_bd = {r[0] for r in conn.execute(text("SELECT cod_comuna FROM comuna")).fetchall()}
faltan = set(gdf_c["cod_comuna"]) - comunas_bd
if faltan:
    print(f"  ADVERTENCIA cod_comuna sin match: {faltan}")
    gdf_c = gdf_c[~gdf_c["cod_comuna"].isin(faltan)]
else:
    print(f"  OK: las {len(gdf_c)} comunas cruzan contra la tabla comuna")

filas_c = [
    {"tipo": "comuna", "nivel": 3, "codigo": r["cod_comuna"], "nombre": r["nombre"],
     "id_fuente": id_fuente, "wkt": r["geometry"].wkt}
    for _, r in gdf_c.iterrows()
]
cargadas_c, errores_c, err_c = insertar_capa(filas_c, id_fuente)
print(f"  -> {cargadas_c} cargadas | {errores_c} errores")
registrar_log(id_fuente, "capa_geografica(comuna)", len(gdf_c), cargadas_c, errores_c,
              "exitoso" if errores_c == 0 else "parcial")

# --- CORREGIMIENTOS ----------------------------------------------------------
print("\n[2/4] Corregimientos...")
gdf_r = gpd.read_file(ARCHIVO_CORREG).to_crs(epsg=4326)
gdf_r["norm"] = gdf_r["corregimie"].apply(normaliza)

with engine.connect() as conn:
    correg_bd = conn.execute(text(
        "SELECT cod_corregimiento, nombre FROM corregimiento WHERE cod_municipio=:c"
    ), {"c": COD_MUNICIPIO_CALI}).fetchall()
mapa_norm = {normaliza(nombre): cod for cod, nombre in correg_bd}
# Alias conocido: "Villacarmelo" (shapefile) == "Villacarmelo" en BD ya coincide tal cual tras normalizar

gdf_r["cod_corregimiento"] = gdf_r["norm"].map(mapa_norm)
sin_match = gdf_r[gdf_r["cod_corregimiento"].isna()]
if len(sin_match):
    print(f"  ADVERTENCIA sin cruce por nombre: {sin_match['corregimie'].tolist()}")
    gdf_r = gdf_r.dropna(subset=["cod_corregimiento"])
else:
    print(f"  OK: los {len(gdf_r)} corregimientos cruzan por nombre contra la tabla corregimiento")

filas_r = [
    {"tipo": "corregimiento", "nivel": 3, "codigo": r["cod_corregimiento"], "nombre": r["corregimie"],
     "id_fuente": id_fuente, "wkt": r["geometry"].wkt}
    for _, r in gdf_r.iterrows()
]
cargadas_r, errores_r, err_r = insertar_capa(filas_r, id_fuente)
print(f"  -> {cargadas_r} cargadas | {errores_r} errores")
registrar_log(id_fuente, "capa_geografica(corregimiento)", len(gdf_r), cargadas_r, errores_r,
              "exitoso" if errores_r == 0 else "parcial")

# --- Validacion ---------------------------------------------------------------
print("\n[3/4] Validación:")
with engine.connect() as conn:
    n_c = conn.execute(text("SELECT COUNT(*) FROM capa_geografica WHERE tipo='comuna'")).scalar()
    n_r = conn.execute(text("SELECT COUNT(*) FROM capa_geografica WHERE tipo='corregimiento'")).scalar()
    inv = conn.execute(text(
        "SELECT COUNT(*) FROM capa_geografica WHERE tipo IN ('comuna','corregimiento') AND NOT ST_IsValid(geom)"
    )).scalar()
    print(f"  capa_geografica comuna: {n_c} | corregimiento: {n_r} | inválidas: {inv}")

print("\n[4/4] Errores (si los hubo):")
for e in (err_c + err_r)[:10]:
    print(f"  {e}")

print("\nScript 14 finalizado.")

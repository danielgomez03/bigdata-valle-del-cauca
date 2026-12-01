"""
Reemplaza la geometria de municipio en capa_geografica: de GADM (provisional,
confiabilidad 'media', marcado desde la v2 de la memoria como "se reemplazara
con fuente oficial") a los limites oficiales del DANE de septiembre 2025.

Sigue el patron de versionado ya documentado en el modelo (decision de diseno #10):
NUNCA se borra una geometria historica. Se marca vigente=false en la vieja y se
inserta la nueva con vigente=true. El indice unico parcial (tipo,codigo) WHERE
vigente=true garantiza que solo una quede activa por municipio.

Cruce de codigos verificado antes de correr este script: 42/42 MpCodigo del
shapefile DANE coinciden exacto con municipio.cod_municipio, sin necesidad de
cruce por nombre.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import geopandas as gpd
from sqlalchemy import text
from datetime import date
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "mapas/dane_limites_entidades_territoriales_202509/Municipio, Distrito y Area no municipalizada.shp")

FUENTE = {
    "entidad":        "DANE",
    "nombre_dataset": "Límites de Entidades Territoriales - Municipio (septiembre 2025)",
    "url":            "mapas/dane_limites_entidades_territoriales_202509/",
    "confiabilidad":  "alta",
    "fecha_descarga": date.today(),
    "fecha_dato":     None,
}


def obtener_o_insertar_fuente():
    with engine.begin() as conn:
        return registrar_fuente(conn, FUENTE)


print("=" * 60)
print("Reemplazo geometría municipio: GADM -> DANE oficial (sept. 2025)")
print("=" * 60)

print("\n[1/5] Leyendo shapefile DANE y filtrando Valle...")
gdf = gpd.read_file(ARCHIVO)
gdf = gdf[gdf["Depto"].astype(str).str.upper().str.contains("VALLE", na=False)].copy()
gdf = gdf.to_crs(epsg=4326)
print(f"      Filas Valle: {len(gdf)}")

with engine.connect() as conn:
    codigos_bd = {r[0] for r in conn.execute(text("SELECT cod_municipio FROM municipio")).fetchall()}
faltan = set(gdf["MpCodigo"].astype(str)) - codigos_bd
assert not faltan, f"Codigos sin match, abortar: {faltan}"
print("  OK: 42/42 cruzan contra municipio")

id_fuente = obtener_o_insertar_fuente()

print("\n[2/5] Marcando vigente=false en la geometría GADM anterior...")
with engine.begin() as conn:
    r = conn.execute(text(
        "UPDATE capa_geografica SET vigente=false WHERE tipo='municipio' AND vigente=true"
    ))
    print(f"  -> {r.rowcount} filas marcadas como no vigentes")

print("\n[3/5] Insertando geometría oficial DANE (vigente=true)...")
sql = """
    INSERT INTO capa_geografica (tipo, nivel, codigo, nombre, id_fuente, calidad_dato, geom)
    VALUES ('municipio', 2, :codigo, :nombre, :id_fuente, 'alta', ST_SetSRID(ST_GeomFromText(:wkt), 4326))
    ON CONFLICT (tipo, codigo) WHERE vigente DO NOTHING
"""
cargados = 0; errores = 0; err_detalle = []
for _, row in gdf.iterrows():
    try:
        with engine.begin() as conn:
            conn.execute(text(sql), {
                "codigo": str(row["MpCodigo"]),
                "nombre": row["MpNombre"],
                "id_fuente": id_fuente,
                "wkt": row["geometry"].wkt,
            })
        cargados += 1
    except Exception as e:
        errores += 1
        err_detalle.append(f"{row['MpCodigo']}: {e}")

print(f"  -> {cargados} cargadas | {errores} errores")

print("\n[4/5] Registrando el reemplazo en version_dato...")
with engine.begin() as conn:
    conn.execute(text("""
        INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable, id_fuente)
        VALUES ('capa_geografica', 'Reemplazo geometria municipio: GADM (confiabilidad media, provisional) -> DANE limites oficiales sept 2025 (confiabilidad alta). Geometria GADM marcada vigente=false, no borrada.', 'GADM', 'DANE_202509', 'Daniel', :id_fuente)
    """), {"id_fuente": id_fuente})

print("\n[5/5] Validación:")
with engine.connect() as conn:
    vig = conn.execute(text("SELECT COUNT(*) FROM capa_geografica WHERE tipo='municipio' AND vigente=true")).scalar()
    hist = conn.execute(text("SELECT COUNT(*) FROM capa_geografica WHERE tipo='municipio' AND vigente=false")).scalar()
    inv = conn.execute(text("SELECT COUNT(*) FROM capa_geografica WHERE tipo='municipio' AND vigente=true AND NOT ST_IsValid(geom)")).scalar()
    print(f"  Vigentes: {vig} (esperado 42) | Históricas (GADM, no vigentes): {hist} | Inválidas entre vigentes: {inv}")

print("\nErrores (si los hubo):")
for e in err_detalle[:10]:
    print(f"  {e}")

print("\nScript 16 finalizado.")

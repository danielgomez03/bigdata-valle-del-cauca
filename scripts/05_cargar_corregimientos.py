from bigdata_common import ROOT, registrar_fuente, registrar_log_carga  # noqa: E402
import pandas as pd
from sqlalchemy import text
from datetime import date
from db_conn import get_engine

# ── Conexión ──────────────────────────────────────────────────────────────────
engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_procesados/Corregimientos_Valle.xlsx")
)

FUENTE = {
    "entidad":        "Elaboración propia",
    "nombre_dataset": "Corregimientos — Valle del Cauca",
    "url":            "Gobernación Valle del Cauca + Registraduría Nacional",
    "confiabilidad":  "media",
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
print("FASE 1e — Carga de corregimientos")
print("=" * 60)

print(f"\n[1/4] Leyendo Excel...")
df = pd.read_excel(ARCHIVO, header=1)
print(f"      Columnas: {list(df.columns)}")
print(f"      Filas brutas: {len(df)}")

df = df.iloc[:, :3].copy()
df.columns = ["cod_corregimiento", "cod_municipio", "nombre"]
df = df.dropna(subset=["cod_corregimiento"])
df["cod_corregimiento"] = df["cod_corregimiento"].astype(str).str.strip().str.split(".").str[0].str.zfill(8)
df["cod_municipio"]     = df["cod_municipio"].astype(str).str.strip().str.split(".").str[0].str.zfill(5)
df["nombre"]            = df["nombre"].astype(str).str.strip()
df = df[~df["nombre"].str.startswith("VERIFICAR")]

registros_leidos = len(df)
print(f"\n[2/4] Datos limpios: {registros_leidos} registros")
print(f"      Municipios: {df['cod_municipio'].nunique()}")

# ── Diagnóstico previo: municipios que no existen en la BD ───────────────────
with engine.connect() as conn:
    mpios_bd = {r[0] for r in conn.execute(text(
        "SELECT cod_municipio FROM municipio"
    )).fetchall()}

mpios_excel = set(df["cod_municipio"].unique())
mpios_faltantes = mpios_excel - mpios_bd
if mpios_faltantes:
    print(f"\n  ⚠ {len(mpios_faltantes)} cod_municipio del Excel NO existen en BD:")
    for m in sorted(mpios_faltantes):
        nombres = df[df["cod_municipio"]==m]["nombre"].tolist()
        print(f"    {m} → {len(nombres)} corregimientos afectados: {nombres[:3]}...")
    df_ok  = df[~df["cod_municipio"].isin(mpios_faltantes)]
    df_skip = df[df["cod_municipio"].isin(mpios_faltantes)]
    print(f"\n  Cargaremos: {len(df_ok)} | Saltaremos: {len(df_skip)}")
else:
    df_ok = df
    df_skip = pd.DataFrame()
    print(f"  ✅ Todos los cod_municipio existen en BD")

# ── Inserción — una transacción por fila ─────────────────────────────────────
print("\n[3/4] Insertando en BD...")
id_fuente = obtener_o_insertar_fuente()
cargados = 0; errores = 0; err_detalle = []

for _, row in df_ok.iterrows():
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO corregimiento
                    (cod_corregimiento, cod_municipio, nombre, id_fuente)
                VALUES
                    (:cod_corregimiento, :cod_municipio, :nombre, :id_fuente)
                ON CONFLICT (cod_corregimiento) DO NOTHING
            """), {
                "cod_corregimiento": row["cod_corregimiento"],
                "cod_municipio":     row["cod_municipio"],
                "nombre":            row["nombre"],
                "id_fuente":         id_fuente,
            })
            cargados += 1
    except Exception as e:
        errores += 1
        err_detalle.append(f"{row['cod_corregimiento']} ({row['cod_municipio']}): {e}")

estado = "exitoso" if errores == 0 else ("parcial" if cargados > 0 else "fallido")
registrar_log(id_fuente, "corregimiento", registros_leidos, cargados, errores, estado)
print(f"  → {cargados} cargados | {errores} errores | {len(df_skip)} saltados por FK | estado: {estado}")

# ── Validación ────────────────────────────────────────────────────────────────
print("\n[4/4] Validación:")
with engine.connect() as conn:
    total = conn.execute(text("SELECT COUNT(*) FROM corregimiento")).scalar()
    print(f"  Total corregimiento: {total}")
    por_mpio = conn.execute(text("""
        SELECT c.cod_municipio, m.nombre, COUNT(*) as n
        FROM corregimiento c
        JOIN municipio m ON m.cod_municipio = c.cod_municipio
        GROUP BY c.cod_municipio, m.nombre
        ORDER BY c.cod_municipio
    """)).fetchall()
    print(f"  Municipios con corregimientos cargados: {len(por_mpio)}")
    for cod, nom, n in por_mpio:
        print(f"    {cod} {nom:<28} {n}")

if err_detalle:
    print(f"\n⚠ Errores en inserción ({len(err_detalle)}):")
    for e in err_detalle[:10]: print(f"  {e}")

if not df_skip.empty:
    print(f"\n⚠ Saltados por cod_municipio inválido ({len(df_skip)}):")
    for mpio, grp in df_skip.groupby("cod_municipio"):
        print(f"  {mpio}: {list(grp['nombre'])[:5]}")

print("\n✅ Script 05 finalizado.")

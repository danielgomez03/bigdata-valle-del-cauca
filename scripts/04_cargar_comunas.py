from bigdata_common import ROOT, registrar_fuente, registrar_log_carga  # noqa: E402
import pandas as pd
from sqlalchemy import text
from datetime import date
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_procesados/Comunas_Valle.xlsx")
)

FUENTE = {
    "entidad":        "Elaboración propia",
    "nombre_dataset": "Comunas y Localidades — Valle del Cauca",
    "url":            "Registraduría Nacional + Gobernación Valle del Cauca",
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
print("FASE 1d — Carga de comunas y localidades")
print("=" * 60)

print(f"\n[1/4] Leyendo Excel...")
df = pd.read_excel(ARCHIVO, header=1)
print(f"      Columnas: {list(df.columns)}")
print(f"      Filas brutas: {len(df)}")

df = df.iloc[:, :4].copy()
df.columns = ["cod_comuna", "cod_municipio", "nombre_o_numero", "tipo"]

df = df.dropna(subset=["cod_comuna"])
# Filtrar fila de totales y cualquier fila no numérica
df = df[pd.to_numeric(df["cod_municipio"], errors="coerce").notna()]

df["cod_comuna"]      = df["cod_comuna"].astype(str).str.strip().str.split(".").str[0].str.zfill(7)
df["cod_municipio"]   = df["cod_municipio"].astype(str).str.strip().str.split(".").str[0].str.zfill(5)
df["nombre_o_numero"] = df["nombre_o_numero"].astype(str).str.strip()
df["tipo"]            = df["tipo"].astype(str).str.strip().str.lower()

registros_leidos = len(df)
print(f"\n[2/4] Datos limpios: {registros_leidos} registros")
print(f"      Por tipo: {df['tipo'].value_counts().to_dict()}")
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
                INSERT INTO comuna
                    (cod_comuna, cod_municipio, nombre_o_numero, tipo, id_fuente)
                VALUES
                    (:cod_comuna, :cod_municipio, :nombre_o_numero, :tipo, :id_fuente)
                ON CONFLICT (cod_comuna) DO NOTHING
            """), {
                "cod_comuna":      row["cod_comuna"],
                "cod_municipio":   row["cod_municipio"],
                "nombre_o_numero": row["nombre_o_numero"],
                "tipo":            row["tipo"],
                "id_fuente":       id_fuente,
            })
            cargados += 1
    except Exception as e:
        errores += 1
        err_detalle.append(f"{row['cod_comuna']}: {e}")

estado = "exitoso" if errores == 0 else ("parcial" if cargados > 0 else "fallido")
registrar_log(id_fuente, "comuna", registros_leidos, cargados, errores, estado)
print(f"  → {cargados} cargados | {errores} errores | estado: {estado}")

# ── Validación ────────────────────────────────────────────────────────────────
print("\n[4/4] Validación:")
with engine.connect() as conn:
    total = conn.execute(text("SELECT COUNT(*) FROM comuna")).scalar()
    print(f"  Total comuna: {total}  (esperado: {registros_leidos})")
    for tipo, n in conn.execute(text(
        "SELECT tipo, COUNT(*) FROM comuna GROUP BY tipo ORDER BY tipo"
    )).fetchall():
        print(f"    {tipo}: {n}")

if err_detalle:
    print("\n⚠ Errores:")
    for e in err_detalle[:10]: print(f"  {e}")

print("\n✅ Script 04 finalizado.")

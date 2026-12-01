"""
Carga los 57 corregimientos que ya estaban en el archivo crudo de division
politico-administrativa (formato de grilla, 30 columnas en 10 grupos de 3:
CODIGO/NOMBRE/MANZANAS) pero nunca se habian insertado en la tabla corregimiento.
Cubre 5 municipios: Dagua(34), La Union(11), Bolivar(10), Caicedonia(1), El Dovio(1).

Patron de fila real de corregimiento en la grilla: codigo con 3 partes separadas
por punto (dpto.municipio.corregimiento) y la ultima parte distinta de '000'
(codigo terminado en .000 es la cabecera del municipio, no un corregimiento).
"""
from bigdata_common import ROOT, registrar_fuente, registrar_log_carga  # noqa: E402
import pandas as pd
from sqlalchemy import text
from datetime import date
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "datos_raw/gobernacion_o_dane_verificar/División_Político-Administrativa_Del_Valle_Del_Cauca_20260625.csv")

FUENTE = {
    "entidad":        "Gobernación del Valle del Cauca (origen sin confirmar del todo, ver memoria)",
    "nombre_dataset": "División Político-Administrativa del Valle del Cauca (corregimientos pendientes)",
    "url":            "datos_raw/gobernacion_o_dane_verificar/",
    "confiabilidad":  "media",
    "fecha_descarga": date.today(),
    "fecha_dato":     None,
}

OBJETIVO = {"76233": "Dagua", "76400": "La Union", "76100": "Bolivar", "76122": "Caicedonia", "76250": "El Dovio"}


def obtener_o_insertar_fuente():
    with engine.begin() as conn:
        return registrar_fuente(conn, FUENTE)


def registrar_log(id_fuente, tabla, leidos, cargados, errores, estado):
    registrar_log_carga(engine, id_fuente, tabla, ARCHIVO, leidos, cargados, errores, estado)


print("=" * 60)
print("FASE 1e (relleno) - Corregimientos pendientes (5 municipios)")
print("=" * 60)

print("\n[1/4] Leyendo y aplanando la grilla...")
df = pd.read_csv(ARCHIVO, encoding="utf-8", sep=None, engine="python", dtype=str)
codigo_cols = [c for c in df.columns if c.startswith("CÓDIGO")]
nombre_cols = [c for c in df.columns if c.startswith("NOMBRE")]

filas = []
for ccol, ncol in zip(codigo_cols, nombre_cols):
    for cod, nom in zip(df[ccol], df[ncol]):
        if pd.notna(cod) and pd.notna(nom):
            filas.append((cod.strip(), nom.strip()))
flat = pd.DataFrame(filas, columns=["codigo", "nombre"]).drop_duplicates()

partes = flat["codigo"].str.split(".")
flat = flat[(partes.str.len() == 3) & (~flat["codigo"].str.endswith(".000"))].copy()
flat["cod_municipio"] = flat["codigo"].str.replace(".", "", regex=False).str[:5]
flat["num_correg"] = flat["codigo"].str.split(".").str[2]
flat["cod_corregimiento"] = flat["cod_municipio"] + flat["num_correg"]

df_nuevos = flat[flat["cod_municipio"].isin(OBJETIVO.keys())].copy()
registros_leidos = len(df_nuevos)
print(f"      Candidatos en los 5 municipios objetivo: {registros_leidos}")

# Diagnostico FK previo (municipio + no duplicar lo que ya existe)
with engine.connect() as conn:
    mpios_bd = {r[0] for r in conn.execute(text("SELECT cod_municipio FROM municipio")).fetchall()}
    existentes = {r[0] for r in conn.execute(text("SELECT cod_corregimiento FROM corregimiento")).fetchall()}

faltantes = set(df_nuevos["cod_municipio"].unique()) - mpios_bd
if faltantes:
    print(f"  ADVERTENCIA cod_municipio no encontrados en BD: {faltantes}")
    df_nuevos = df_nuevos[~df_nuevos["cod_municipio"].isin(faltantes)]

ya_cargados = df_nuevos["cod_corregimiento"].isin(existentes).sum()
print(f"      Ya existian en BD (se omiten via ON CONFLICT): {ya_cargados}")

id_fuente = obtener_o_insertar_fuente()

print("\n[2/4] Insertando en corregimiento...")
cargados = 0; errores = 0; err_detalle = []
for _, row in df_nuevos.iterrows():
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO corregimiento (cod_corregimiento, cod_municipio, nombre, id_fuente)
                VALUES (:cod_corregimiento, :cod_municipio, :nombre, :id_fuente)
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
        err_detalle.append(f"{row['cod_corregimiento']}: {e}")

estado = "exitoso" if errores == 0 else ("parcial" if cargados > 0 else "fallido")
registrar_log(id_fuente, "corregimiento", registros_leidos, cargados, errores, estado)
print(f"  -> {cargados} procesados | {errores} errores | estado: {estado}")

print("\n[3/4] Validacion:")
with engine.connect() as conn:
    total = conn.execute(text("SELECT COUNT(*) FROM corregimiento")).scalar()
    for cod, nombre in OBJETIVO.items():
        n = conn.execute(text("SELECT COUNT(*) FROM corregimiento WHERE cod_municipio=:c"), {"c": cod}).scalar()
        print(f"    {nombre} ({cod}): {n} corregimientos en BD")
    print(f"  Total corregimiento: {total}")

print("\n[4/4] Errores (si los hubo):")
for e in err_detalle[:10]:
    print(f"  {e}")

print("\nScript 13 finalizado.")

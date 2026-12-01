"""
Carga el puente DIVIPOLE (Registraduria) <-> DANE para los 42 municipios del Valle
del Cauca. El codigo DIVIPOLE de municipio (MUN) no tiene formula de conversion al
codigo DANE (cod_municipio); se cruzo por nombre normalizado contra la tabla
`municipio` ya cargada, usando el CSV real de resultados electorales que ya estaba
en datos_raw/ (columnas DEP, MUN, MUNNOMBRE). 39/42 cruzaron automatico por nombre
normalizado; 3 excepciones de nomenclatura se resuelven a mano abajo:
  BUGA -> Guadalajara de Buga (76111)
  CALI -> Santiago de Cali (76001)
  CALIMA (DARIEN) -> Calima (76126)
"""
from bigdata_common import ROOT, registrar_fuente, registrar_log_carga  # noqa: E402
import re
import unicodedata
import pandas as pd
from sqlalchemy import text
from datetime import date
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "datos_raw/registraduria/resultados_electorales/2026_presidencial_2da_vuelta/MMV_XXX_31_000_XXX_XX_XX_XXX_1020.csv")

FUENTE = {
    "entidad":        "Registraduría Nacional del Estado Civil",
    "nombre_dataset": "DIVIPOLE - Municipios Valle del Cauca (extraído de CSV resultados electorales)",
    "url":            "datos_raw/registraduria/resultados_electorales/2026_presidencial_2da_vuelta/MMV_XXX_31_000_XXX_XX_XX_XXX_1020.csv",
    "confiabilidad":  "alta",
    "fecha_descarga": date.today(),
    "fecha_dato":     None,
}

EXCEPCIONES = {
    "BUGA": "GUADALAJARA DE BUGA",
    "CALI": "SANTIAGO DE CALI",
    "CALIMA (DARIEN)": "CALIMA",
}

def normaliza(s):
    s = str(s).upper().strip()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Z ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def obtener_o_insertar_fuente():
    with engine.begin() as conn:
        return registrar_fuente(conn, FUENTE)

def registrar_log(id_fuente, tabla, leidos, cargados, errores, estado):
    registrar_log_carga(engine, id_fuente, tabla, ARCHIVO, leidos, cargados, errores, estado)

print("=" * 60)
print("FASE 2 - Carga de divipole_municipio")
print("=" * 60)

print("\n[1/4] Leyendo CSV y cruzando por nombre...")
df = pd.read_csv(ARCHIVO, sep=";", encoding="latin-1", usecols=["DEP", "MUN", "MUNNOMBRE"]).drop_duplicates()
df["norm"] = df["MUNNOMBRE"].apply(normaliza)
df["norm_ajustado"] = df["MUNNOMBRE"].map(lambda n: EXCEPCIONES.get(n, n)).apply(normaliza)

with engine.connect() as conn:
    mpios = conn.execute(text("SELECT cod_municipio, nombre FROM municipio WHERE cod_departamento='76'")).fetchall()
mdf = pd.DataFrame(mpios, columns=["cod_municipio", "nombre"])
mdf["norm"] = mdf["nombre"].apply(normaliza)

df = df.merge(mdf[["cod_municipio", "norm"]], left_on="norm_ajustado", right_on="norm", how="left")
registros_leidos = len(df)

sin_match = df[df["cod_municipio"].isna()]
if len(sin_match):
    print(f"\n  ADVERTENCIA: {len(sin_match)} municipios sin cruce DANE:")
    print(sin_match[["MUN", "MUNNOMBRE"]].to_string())
else:
    print(f"  OK: los {len(df)} municipios cruzaron con la tabla municipio")

df["cod_divipole_mun"] = df["MUN"].astype(int).astype(str).str.zfill(3)
df["cod_divipole_dep"] = df["DEP"].astype(int).astype(str).str.zfill(2)

id_fuente = obtener_o_insertar_fuente()

print("\n[2/4] Insertando en divipole_municipio...")
cargados = 0; errores = 0; err_detalle = []
for _, row in df.iterrows():
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO divipole_municipio
                    (cod_divipole_mun, cod_divipole_dep, cod_dane_municipio, nombre_municipio)
                VALUES (:cod_divipole_mun, :cod_divipole_dep, :cod_dane_municipio, :nombre_municipio)
                ON CONFLICT (cod_divipole_mun) DO NOTHING
            """), {
                "cod_divipole_mun": row["cod_divipole_mun"],
                "cod_divipole_dep": row["cod_divipole_dep"],
                "cod_dane_municipio": row["cod_municipio"] if pd.notna(row["cod_municipio"]) else None,
                "nombre_municipio": row["MUNNOMBRE"],
            })
            cargados += 1
    except Exception as e:
        errores += 1
        err_detalle.append(f"{row['cod_divipole_mun']}: {e}")

estado = "exitoso" if errores == 0 else ("parcial" if cargados > 0 else "fallido")
registrar_log(id_fuente, "divipole_municipio", registros_leidos, cargados, errores, estado)
print(f"  -> {cargados} cargados | {errores} errores | estado: {estado}")

print("\n[3/4] Validacion:")
with engine.connect() as conn:
    total = conn.execute(text("SELECT COUNT(*) FROM divipole_municipio")).scalar()
    sin_fk = conn.execute(text("SELECT COUNT(*) FROM divipole_municipio WHERE cod_dane_municipio IS NULL")).scalar()
    print(f"  Total divipole_municipio: {total}  (esperado: {registros_leidos})")
    print(f"  Sin cod_dane_municipio (huerfanos): {sin_fk}")

print("\n[4/4] Errores (si los hubo):")
for e in err_detalle[:10]:
    print(f"  {e}")

print("\nScript 12 finalizado.")

"""
Fase 1 (Nivel 1 punto 6 del plan de mejoras, Memoria v6 S3) -- Cruce del
comuna_code de Registraduria contra las tablas propias comuna/corregimiento,
poblando puesto_votacion.cod_comuna_electoral / cod_corregimiento_electoral.

Usa SOLO datos de 2023 (ultima eleccion regional) -- se verifico que
comuna_code/comuna_name NO es estable entre elecciones para el mismo puesto
(91% de los puestos con comuna cambian de asignacion entre 2019 y 2023,
redistritacion real) pero SI es 100% estable dentro de un mismo anio. Ver
sql/14_comuna_electoral_puesto_votacion_20260710.sql para el detalle
completo de esta decision.

Clasificacion del texto de comuna_name (ya limpio del prefijo numerico
duplicado, ej. "05COMUNA 5" -> "COMUNA 5"):
  - "COMUNA N"    -> comuna.tipo='comuna',   match por (cod_municipio, numero)
  - "LOCALIDAD N" -> comuna.tipo='localidad', match por (cod_municipio, numero)
    (Buenaventura reporta a nivel de localidad, no de comuna, en este archivo)
  - "CORREGIMIENTO ..." -> corregimiento, dos estrategias:
      1) Si el nombre limpio empieza con un numero, se construye el codigo
         directo cod_municipio+numero.zfill(3) (los corregimientos
         numerados, ej. Buenaventura, ya usan ese esquema de codigo).
      2) Si no, match por substring de nombre (Cali, Buga, Yumbo --
         corregimientos con nombre propio, no numerados).

No se inventa el cruce donde no hay match: Palmira por ejemplo solo tiene
comunas 1-7 cargadas en nuestra tabla comuna (hueco geografico conocido,
ver Memoria v7 S1.3), pero la fuente electoral reporta hasta la comuna 16 --
esas quedan sin resolver (NULL), no se crean comunas nuevas sin una fuente
oficial real detras.
"""
from bigdata_common import ROOT  # noqa: E402
import re
import unicodedata

import pandas as pd
from sqlalchemy import text
from db_conn import get_engine


def quitar_tildes(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/registraduria/resultados_electorales/2019_regional_consolidado_multideptos_valle/combined_dots_v4_VALLE.csv")
)


def limpiar_prefijo(nombre):
    return re.sub(r"^\d+", "", str(nombre)).strip()


def clasificar(nombre):
    n = nombre.upper()
    if "COMUNA" in n:
        return "comuna"
    if "LOCALIDAD" in n:
        return "localidad"
    if "CORREG" in n:
        return "corregimiento"
    return None


def extraer_numero(nombre):
    m = re.search(r"\d+", nombre)
    return str(int(m.group(0))) if m else None


def limpiar_nombre_corregimiento(nombre):
    n = re.sub(r"^CORREG(IMIENTO|IM)?\.?\s*", "", nombre.upper()).strip()
    n = re.sub(r"\s*\(.*\)", "", n).strip()
    return n


def main():
    print("[1/4] Leyendo comuna_code/name de 2023 (unica anio usado, ver docstring)...")
    df = pd.read_csv(ARCHIVO, sep=";",
                      usecols=["municipality_code", "zone_code", "voting_station_code",
                               "comuna_name", "year"],
                      dtype=str, encoding="utf-8")
    df2023 = df[df["year"] == "2023"].copy()
    df2023["comuna_name_limpio"] = df2023["comuna_name"].apply(limpiar_prefijo)
    puestos = df2023[["municipality_code", "zone_code", "voting_station_code", "comuna_name_limpio"]]
    puestos = puestos.drop_duplicates(subset=["municipality_code", "zone_code", "voting_station_code"])
    puestos["clase"] = puestos["comuna_name_limpio"].apply(clasificar)
    print(f"  Puestos con clase comuna/localidad/corregimiento: {puestos['clase'].notna().sum()} de {len(puestos)}")

    print("[2/4] Cargando divipole_municipio, comuna, corregimiento...")
    with engine.connect() as conn:
        divipole = pd.read_sql(text("SELECT cod_divipole_mun, cod_dane_municipio FROM divipole_municipio"), conn)
        comunas = pd.read_sql(text("SELECT cod_comuna, cod_municipio, nombre_o_numero, tipo FROM comuna"), conn)
        corregimientos = pd.read_sql(text("SELECT cod_corregimiento, cod_municipio, nombre FROM corregimiento"), conn)

    puestos = puestos.merge(divipole, left_on="municipality_code", right_on="cod_divipole_mun", how="left")

    comuna_map = {}
    for _, row in comunas.iterrows():
        num = extraer_numero(row["nombre_o_numero"])
        if num:
            comuna_map[(row["cod_municipio"], row["tipo"], num)] = row["cod_comuna"]

    # Nombres del corregimiento sin tildes, para comparar sin sensibilidad a
    # acentos (bug real encontrado: "Pichinde" en nuestra tabla vs
    # "PICHINDÉ" en la fuente electoral no hacian match).
    correg_por_municipio = {}
    for _, row in corregimientos.iterrows():
        correg_por_municipio.setdefault(row["cod_municipio"], []).append(
            (row["cod_corregimiento"], quitar_tildes(row["nombre"].upper())))
    correg_codigos_validos = set(corregimientos["cod_corregimiento"])

    # Alias conocidos donde el nombre de la fuente electoral no coincide con
    # el nombre oficial que ya tenemos cargado (bug real: "CORR. MELENDEZ
    # (VILLA CARMELO)" -- el nombre fuera del parentesis es un alias
    # historico, el que coincide con nuestra tabla esta DENTRO del parentesis).
    ALIAS_CORREGIMIENTO = {
        "MELENDEZ": "VILLA CARMELO",
    }

    def resolver_comuna(row):
        if row["clase"] not in ("comuna", "localidad") or pd.isna(row["cod_dane_municipio"]):
            return None
        num = extraer_numero(row["comuna_name_limpio"])
        if not num:
            return None
        return comuna_map.get((row["cod_dane_municipio"], row["clase"], num))

    def resolver_corregimiento(row):
        if row["clase"] != "corregimiento" or pd.isna(row["cod_dane_municipio"]):
            return None
        nombre_limpio = limpiar_nombre_corregimiento(row["comuna_name_limpio"])
        num = extraer_numero(nombre_limpio)
        if num:
            candidato = row["cod_dane_municipio"] + num.zfill(3)
            if candidato in correg_codigos_validos:
                return candidato

        # Candidatos a probar: el nombre principal, el alias conocido (si
        # aplica), y el contenido entre parentesis del nombre original (que
        # a veces es el nombre real, no un dato secundario -- ej. "MELENDEZ
        # (VILLA CARMELO)").
        candidatos_nombre = [quitar_tildes(nombre_limpio)]
        candidatos_nombre.append(quitar_tildes(ALIAS_CORREGIMIENTO.get(nombre_limpio, nombre_limpio)))
        m_parentesis = re.search(r"\(([^)]+)\)", row["comuna_name_limpio"].upper())
        if m_parentesis:
            candidatos_nombre.append(quitar_tildes(m_parentesis.group(1).strip()))

        candidatos = correg_por_municipio.get(row["cod_dane_municipio"], [])
        for cand_nombre in candidatos_nombre:
            matches = [cod for cod, nom in candidatos if cand_nombre and cand_nombre in nom]
            if len(matches) == 1:
                return matches[0]
        return None

    print("[3/4] Resolviendo...")
    puestos["cod_comuna_electoral"] = puestos.apply(resolver_comuna, axis=1)
    puestos["cod_corregimiento_electoral"] = puestos.apply(resolver_corregimiento, axis=1)

    con_clase = puestos[puestos["clase"].notna()]
    print(f"  comuna/localidad resueltos: {con_clase['cod_comuna_electoral'].notna().sum()} de "
          f"{con_clase['clase'].isin(['comuna','localidad']).sum()}")
    print(f"  corregimiento resueltos: {con_clase['cod_corregimiento_electoral'].notna().sum()} de "
          f"{(con_clase['clase']=='corregimiento').sum()}")

    print("\n[4/4] Actualizando puesto_votacion...")
    actualizados = 0
    for _, row in puestos.iterrows():
        if pd.isna(row["cod_comuna_electoral"]) and pd.isna(row["cod_corregimiento_electoral"]):
            continue
        id_puesto = f"{row['municipality_code']}-{row['zone_code']}-{row['voting_station_code']}"
        with engine.begin() as conn:
            r = conn.execute(text("""
                UPDATE puesto_votacion
                SET cod_comuna_electoral = :cod_comuna, cod_corregimiento_electoral = :cod_correg
                WHERE id_puesto = :id_puesto
            """), {
                "cod_comuna": row["cod_comuna_electoral"] if pd.notna(row["cod_comuna_electoral"]) else None,
                "cod_correg": row["cod_corregimiento_electoral"] if pd.notna(row["cod_corregimiento_electoral"]) else None,
                "id_puesto": id_puesto,
            })
            if r.rowcount:
                actualizados += 1
    print(f"  puesto_votacion actualizados: {actualizados}")


if __name__ == "__main__":
    main()

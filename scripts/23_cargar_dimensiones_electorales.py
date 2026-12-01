"""
Fase 1 (Nivel 1 del plan de mejoras, Memoria Maestra v6 S3) -- Carga de las
tablas de DIMENSION del modulo electoral: fuente_dato, eleccion, partido,
candidato, zona_electoral, puesto_votacion, mesa_votacion.

Origen: combined_dots_v4_VALLE.csv (Registraduria Nacional, DIVIPOLE),
3.411.402 filas, 4 elecciones (Presidencial 2018/2022, Regional 2019/2023),
42 municipios del Valle. La tabla grande (resultado_electoral, 3.4M filas)
se carga aparte en el script 24 via COPY -- este script solo carga las
dimensiones (miles de filas como mucho), con el patron fila-por-fila +
transaccion independiente ya usado en el resto del proyecto.

Deduplicacion por CODIGO, no por (codigo,nombre): el archivo fuente tiene
el mismo codigo de partido/candidato/puesto con variantes de texto (ej.
political_party_code=00005 aparece como "MOVIMIENTO AUTORIDADES INDIGENAS
DE COLOMBIA AICO" sin tildes, y en otras filas con tildes+comillas
correctamente escapadas por CSV) -- probablemente de años/fuentes distintas
consolidadas en el mismo archivo. Si se deduplicara por (codigo,nombre) se
crearian dos partido distintos para el mismo partido real, y el
UNIQUE(nombre_partido) fallaria en la segunda variante. Se agrupa por
codigo y se toma el nombre MAS LARGO como canonico (heuristica simple: la
variante con tildes/mas completa tiende a ser mas larga que la truncada o
sin tildes).

id_mesa=-1 NO se uso (a diferencia de lo que proponia originalmente el plan
Nivel 1 punto 4 de la Memoria v6): se verifico que voting_table_number
nunca viene vacio en el archivo -- el problema real de NULL esta en
id_candidato/id_partido de los votos especiales (blanco/nulo/no marcada),
resuelto en su lugar con UNIQUE NULLS NOT DISTINCT en
sql/10_electoral_constraints_20260709.sql (ver ese archivo para el
detalle completo del cambio de enfoque).

cod_barrio_aproximado en puesto_votacion: cruce espacial (ST_Within, la
misma tecnica validada en incidente_seguridad/equipamiento_social) SOLO
para Cali (municipality_code='001'), unico municipio con poligonos de
barrio reales. El resto de municipios queda NULL, documentado.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point
from datetime import date
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/registraduria/resultados_electorales/2019_regional_consolidado_multideptos_valle/combined_dots_v4_VALLE.csv")
)
COD_MUNICIPIO_CALI_DIVIPOLE = "001"
CODIGOS_VOTO_ESPECIAL = {"00996", "00997", "00998"}

CORPORACION_A_TIPO = {
    "GOBERNADOR": "gobernador",
    "ASAMBLEA": "asamblea",
    "ALCALDE": "alcalde",
    "CONCEJO": "concejo",
    "JAL": "jal",
    "PRESIDENTE": "presidente",
}

FUENTE = {
    "entidad": "Registraduría Nacional del Estado Civil",
    "nombre_dataset": "Resultados electorales consolidados Valle del Cauca 2018-2023 (DIVIPOLE)",
    "url": "datos_raw/registraduria/resultados_electorales/2019_regional_consolidado_multideptos_valle/combined_dots_v4_VALLE.csv",
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
    "frecuencia_actualizacion": "por_eleccion",
}

COLUMNAS = [
    "municipality_code", "zone_code",
    "voting_station_code", "voting_station_name", "voting_table_number",
    "corporation_name", "political_party_code", "political_party_name",
    "candidate_code", "candidate_name", "year", "latitude", "longitude", "round",
]


def canonico_por_codigo(df, col_codigo, col_nombre):
    tmp = df[[col_codigo, col_nombre]].dropna(subset=[col_codigo]).copy()
    tmp[col_nombre] = tmp[col_nombre].fillna("")
    tmp["_len"] = tmp[col_nombre].str.len()
    tmp = tmp.sort_values("_len", ascending=False).drop_duplicates(col_codigo, keep="first")
    return tmp[[col_codigo, col_nombre]].reset_index(drop=True)


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def cargar_eleccion(df, id_fuente):
    print("\n[1/6] eleccion...")
    # PRESIDENTE tiene 2 vueltas en 2018 y 2022 (round=1/2 en el archivo);
    # el resto de corporaciones no tiene segunda vuelta (round vacio/NaN).
    # Cada (anio, tipo_eleccion, ronda) es un id_eleccion distinto -- ver
    # sql/12_ronda_eleccion_20260709.sql para el porque.
    combos = df[["year", "corporation_name", "round"]].drop_duplicates()
    cargados = 0
    for _, row in combos.iterrows():
        tipo = CORPORACION_A_TIPO.get(row["corporation_name"])
        if tipo is None:
            print(f"  ADVERTENCIA: corporation_name desconocido, se omite: {row['corporation_name']}")
            continue
        anio = int(row["year"])
        ronda = int(row["round"]) if pd.notna(row["round"]) else None
        with engine.begin() as conn:
            r = conn.execute(text("""
                INSERT INTO eleccion (anio, tipo_eleccion, ronda, corporacion, territorio, id_fuente)
                VALUES (:anio, :tipo, :ronda, :corp, 'Valle del Cauca', :id_fuente)
                ON CONFLICT (anio, tipo_eleccion, ronda) DO NOTHING
            """), {"anio": anio, "tipo": tipo, "ronda": ronda, "corp": row["corporation_name"], "id_fuente": id_fuente})
            if r.rowcount:
                cargados += 1
    print(f"  eleccion: {cargados} nuevas")


def cargar_partido(df):
    print("\n[2/6] partido...")
    df_p = df[~df["political_party_code"].isin(["00000"])]
    canon = canonico_por_codigo(df_p, "political_party_code", "political_party_name")
    cargados = 0
    for _, row in canon.iterrows():
        with engine.begin() as conn:
            r = conn.execute(text("""
                INSERT INTO partido (nombre_partido, sigla)
                VALUES (:nombre, NULL)
                ON CONFLICT (nombre_partido) DO NOTHING
            """), {"nombre": row["political_party_name"]})
            if r.rowcount:
                cargados += 1
    print(f"  partido: {cargados} nuevos de {len(canon)} codigos distintos")


def cargar_candidato(df):
    print("\n[3/6] candidato...")
    # OJO: candidate_code NO es un identificador global -- es la posicion en
    # el tarjeton, se reinicia en cada eleccion/municipio (verificado: solo
    # 80 valores distintos de candidate_code en todo el archivo, reusados
    # para miles de personas distintas -- ej. codigo "00006" es a la vez
    # candidato a gobernador y a varios concejos distintos). Por eso aqui NO
    # se usa canonico_por_codigo (a diferencia de partido, donde
    # political_party_code si es un codigo nacional estable: 315 codigos
    # para 328 combinaciones code+nombre, casi 1:1). La identidad real de
    # un candidato en este dataset es su NOMBRE -- se deduplica por nombre,
    # protegido por UNIQUE(nombre_candidato) + ON CONFLICT.
    df_c = df[~df["candidate_code"].isin(CODIGOS_VOTO_ESPECIAL)]
    nombres = df_c["candidate_name"].dropna().unique()
    cargados = 0
    for nombre in nombres:
        with engine.begin() as conn:
            r = conn.execute(text("""
                INSERT INTO candidato (nombre_candidato, id_partido, coalicion, anio)
                VALUES (:nombre, NULL, NULL, NULL)
                ON CONFLICT (nombre_candidato) DO NOTHING
            """), {"nombre": nombre})
            if r.rowcount:
                cargados += 1
    print(f"  candidato: {cargados} nuevos de {len(nombres)} nombres distintos")


def cargar_zona_electoral(df, id_fuente):
    print("\n[4/6] zona_electoral...")
    combos = df[["municipality_code", "zone_code"]].drop_duplicates()
    cargados = 0
    for _, row in combos.iterrows():
        cod_zona = f"{row['municipality_code']}-{row['zone_code']}"
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO zona_electoral (cod_zona, cod_divipole_mun, nombre_zona, id_fuente)
                VALUES (:cod_zona, :cod_mun, :nombre, :id_fuente)
                ON CONFLICT (cod_zona) DO NOTHING
            """), {"cod_zona": cod_zona, "cod_mun": row["municipality_code"],
                    "nombre": f"Zona {row['zone_code']}", "id_fuente": id_fuente})
            cargados += 1
    print(f"  zona_electoral: {cargados} filas (combinaciones distintas)")


def cargar_puesto_votacion(df):
    print("\n[5/6] puesto_votacion...")
    df_p = df[["municipality_code", "zone_code", "voting_station_code",
               "voting_station_name", "latitude", "longitude"]].dropna(
        subset=["municipality_code", "zone_code", "voting_station_code"])
    df_p = df_p.copy()
    df_p["_len"] = df_p["voting_station_name"].fillna("").str.len()
    df_p = df_p.sort_values("_len", ascending=False).drop_duplicates(
        subset=["municipality_code", "zone_code", "voting_station_code"], keep="first")

    print(f"  Puestos unicos: {len(df_p)}")

    # Cruce espacial solo para Cali
    cali = df_p[df_p["municipality_code"] == COD_MUNICIPIO_CALI_DIVIPOLE].copy()
    barrio_por_puesto = {}
    if len(cali):
        with engine.connect() as conn:
            barrios = gpd.read_postgis(text("""
                SELECT codigo AS cod_barrio, geom FROM capa_geografica
                WHERE tipo = 'barrio' AND vigente = true AND codigo LIKE '76001%'
            """), conn, geom_col="geom")
        cali["geometry"] = cali.apply(lambda r: Point(float(r["longitude"]), float(r["latitude"])), axis=1)
        cali_gdf = gpd.GeoDataFrame(cali, geometry="geometry", crs="EPSG:4326")
        join = gpd.sjoin(cali_gdf, barrios, how="left", predicate="within")
        join = join[~join.index.duplicated(keep="first")]
        for _, row in join.iterrows():
            key = (row["municipality_code"], row["zone_code"], row["voting_station_code"])
            barrio_por_puesto[key] = row["cod_barrio"] if pd.notna(row["cod_barrio"]) else None
        print(f"  Cruce espacial Cali: {join['cod_barrio'].notna().sum()} / {len(cali)} con barrio")

    cargados = 0
    for _, row in df_p.iterrows():
        cod_zona = f"{row['municipality_code']}-{row['zone_code']}"
        id_puesto = f"{cod_zona}-{row['voting_station_code']}"
        key = (row["municipality_code"], row["zone_code"], row["voting_station_code"])
        cod_barrio_aprox = barrio_por_puesto.get(key)
        lat = float(row["latitude"]) if pd.notna(row["latitude"]) else None
        lon = float(row["longitude"]) if pd.notna(row["longitude"]) else None
        with engine.begin() as conn:
            if lat is not None and lon is not None:
                conn.execute(text("""
                    INSERT INTO puesto_votacion
                        (id_puesto, cod_zona, nombre_puesto, latitud, longitud, cod_barrio_aproximado, geom)
                    VALUES
                        (:id_puesto, :cod_zona, :nombre, :lat, :lon, :cod_barrio,
                         ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))
                    ON CONFLICT (id_puesto) DO NOTHING
                """), {"id_puesto": id_puesto, "cod_zona": cod_zona, "nombre": row["voting_station_name"],
                       "lat": lat, "lon": lon, "cod_barrio": cod_barrio_aprox})
            else:
                conn.execute(text("""
                    INSERT INTO puesto_votacion (id_puesto, cod_zona, nombre_puesto, cod_barrio_aproximado)
                    VALUES (:id_puesto, :cod_zona, :nombre, :cod_barrio)
                    ON CONFLICT (id_puesto) DO NOTHING
                """), {"id_puesto": id_puesto, "cod_zona": cod_zona, "nombre": row["voting_station_name"],
                       "cod_barrio": cod_barrio_aprox})
            cargados += 1
    print(f"  puesto_votacion: {cargados} filas")


def cargar_mesa_votacion(df):
    print("\n[6/6] mesa_votacion...")
    combos = df[["municipality_code", "zone_code", "voting_station_code", "voting_table_number"]].drop_duplicates()
    print(f"  Combinaciones distintas: {len(combos)}")
    cargados = 0
    errores = 0
    for _, row in combos.iterrows():
        id_puesto = f"{row['municipality_code']}-{row['zone_code']}-{row['voting_station_code']}"
        try:
            with engine.begin() as conn:
                conn.execute(text("""
                    INSERT INTO mesa_votacion (id_puesto, numero_mesa)
                    VALUES (:id_puesto, :numero)
                    ON CONFLICT (id_puesto, numero_mesa) DO NOTHING
                """), {"id_puesto": id_puesto, "numero": int(row["voting_table_number"])})
                cargados += 1
        except Exception as e:
            errores += 1
            print(f"    error en {id_puesto}/{row['voting_table_number']}: {e}")
    print(f"  mesa_votacion: {cargados} cargadas | {errores} errores")


def main():
    print("Leyendo columnas necesarias del CSV (3.4M filas)...")
    df = pd.read_csv(ARCHIVO, sep=";", usecols=COLUMNAS, dtype=str, encoding="utf-8")
    print(f"  Filas leidas: {len(df)}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)

    cargar_eleccion(df, id_fuente)
    cargar_partido(df)
    cargar_candidato(df)
    cargar_zona_electoral(df, id_fuente)
    cargar_puesto_votacion(df)
    cargar_mesa_votacion(df)

    print("\nListo. Dimensiones cargadas.")


if __name__ == "__main__":
    main()

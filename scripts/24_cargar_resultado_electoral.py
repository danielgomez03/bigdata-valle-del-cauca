"""
Fase 1 (Nivel 1 del plan de mejoras) -- Carga masiva de resultado_electoral
(3.411.402 filas de combined_dots_v4_VALLE.csv).

Excepcion deliberada al patron fila-por-fila usado en el resto del proyecto
(scripts 02-23): para este volumen (3,4M filas) un INSERT por fila con
transaccion independiente tardaria horas. En su lugar:

  1. Se construyen en memoria los diccionarios de resolucion de FK (eleccion,
     partido, candidato, mesa) a partir de lo ya cargado por el script 23.
  2. El CSV se lee en chunks de ~200.000 filas (pandas.read_csv chunksize).
  3. Cada chunk se resuelve vectorizado (mapeo de codigos a ids) y se
     escribe con COPY FROM STDIN (psycopg2 copy_expert) a una tabla de
     STAGING temporal (sin constraints, maxima velocidad).
  4. De staging se pasa a resultado_electoral con
     INSERT ... SELECT ... ON CONFLICT DO NOTHING, preservando la
     proteccion contra duplicados (UNIQUE NULLS NOT DISTINCT de
     sql/10_electoral_constraints_20260709.sql) para que reejecutar el
     script sea idempotente igual que el resto de scripts del proyecto.

Resolucion de FK -- IMPORTANTE, ver hallazgo del script 23:
  - id_partido: por political_party_code (codigo nacional estable, 315
    codigos para 328 combinaciones code+nombre en todo el archivo).
  - id_candidato: por candidate_NAME, nunca por candidate_code (el codigo
    es solo la posicion en el tarjeton, se reinicia en cada eleccion y
    municipio -- verificado: solo 80 valores de candidate_code en total,
    reusados para miles de personas distintas).
  - id_mesa: por (id_puesto, numero_mesa) normalizado a entero -- el
    archivo mezcla formatos de mesa entre anios (2018/2022: "001" con
    ceros; 2019/2023: "1" sin ceros), ya resuelto correctamente en
    mesa_votacion por el script 23 (ON CONFLICT fusiono ambos formatos).
  - id_eleccion: por (anio, tipo_eleccion, ronda), tipo_eleccion mapeado
    desde corporation_name con el mismo diccionario que uso el script 23.
    ronda es 1 o 2 solo para PRESIDENTE (2018 y 2022 tuvieron segunda
    vuelta) y NULL para el resto -- ver
    sql/12_ronda_eleccion_20260709.sql. Bug real encontrado y corregido en
    esta sesion: la primera version de este script no distinguia rondas,
    fusionando resultados de 1a y 2a vuelta bajo el mismo id_eleccion
    (22.834 de 26.463 grupos de "duplicados" detectados tenian votos
    DISTINTOS entre si -- eran rondas distintas, no duplicados
    inofensivos). resultado_electoral se truncó y se recargó completo tras
    la correccion.
  - candidate_code en {00996,00997,00998}: id_candidato=NULL,
    id_partido=NULL, tipo_voto correspondiente (nunca se insertan como
    candidato real, ver script 23).
"""
from bigdata_common import ROOT  # noqa: E402
import csv
import io
import sys
import time

import pandas as pd
from db_conn import get_engine

ARCHIVO = (
    str(ROOT / "datos_raw/registraduria/resultados_electorales/2019_regional_consolidado_multideptos_valle/combined_dots_v4_VALLE.csv")
)
CHUNKSIZE = 200_000
CODIGOS_VOTO_ESPECIAL = {"00996": "blanco", "00997": "nulo", "00998": "no_marcada"}
CORPORACION_A_TIPO = {
    "GOBERNADOR": "gobernador", "ASAMBLEA": "asamblea", "ALCALDE": "alcalde",
    "CONCEJO": "concejo", "JAL": "jal", "PRESIDENTE": "presidente",
}
COLUMNAS = [
    "municipality_code", "zone_code", "voting_station_code", "voting_table_number",
    "corporation_name", "political_party_code", "candidate_code", "candidate_name",
    "total_votes", "year", "round",
]


def construir_diccionarios(conn):
    print("Construyendo diccionarios de resolucion de FK...")
    cur = conn.cursor()

    cur.execute("SELECT anio, tipo_eleccion, ronda, id_eleccion FROM eleccion")
    elec_map = {(anio, tipo, ronda): id_el for anio, tipo, ronda, id_el in cur.fetchall()}
    print(f"  eleccion: {len(elec_map)}")

    cur.execute("SELECT nombre_candidato, id_candidato FROM candidato")
    candidato_map = {nombre: id_c for nombre, id_c in cur.fetchall()}
    print(f"  candidato: {len(candidato_map)}")

    cur.execute("SELECT id_puesto, numero_mesa, id_mesa FROM mesa_votacion")
    mesa_map = {(id_p, num): id_m for id_p, num, id_m in cur.fetchall()}
    print(f"  mesa_votacion: {len(mesa_map)}")

    return elec_map, candidato_map, mesa_map


def construir_mapa_partido(conn):
    # Mismo criterio de canonizacion que scripts/23 (codigo -> nombre mas
    # largo -> id_partido), reconstruido leyendo solo estas 2 columnas.
    print("  Leyendo political_party_code/name para mapear a id_partido...")
    df = pd.read_csv(ARCHIVO, sep=";", usecols=["political_party_code", "political_party_name"],
                      dtype=str, encoding="utf-8")
    df = df[df["political_party_code"] != "00000"].dropna(subset=["political_party_code"])
    df["political_party_name"] = df["political_party_name"].fillna("")
    df["_len"] = df["political_party_name"].str.len()
    canon = df.sort_values("_len", ascending=False).drop_duplicates("political_party_code", keep="first")

    cur = conn.cursor()
    cur.execute("SELECT nombre_partido, id_partido FROM partido")
    nombre_a_id = {nombre: id_p for nombre, id_p in cur.fetchall()}

    partido_map = {}
    sin_resolver = 0
    for _, row in canon.iterrows():
        id_p = nombre_a_id.get(row["political_party_name"])
        if id_p is None:
            sin_resolver += 1
            continue
        partido_map[row["political_party_code"]] = id_p
    print(f"  partido: {len(partido_map)} codigos resueltos, {sin_resolver} sin resolver")
    return partido_map


def crear_staging(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TEMP TABLE staging_resultado (
            id_eleccion INTEGER,
            id_puesto VARCHAR(20),
            id_mesa INTEGER,
            id_candidato INTEGER,
            id_partido INTEGER,
            tipo_voto VARCHAR(20),
            votos INTEGER
        ) ON COMMIT PRESERVE ROWS
    """)
    conn.commit()


def procesar_chunk(chunk, elec_map, candidato_map, partido_map, mesa_map):
    chunk = chunk.copy()
    chunk["tipo_eleccion"] = chunk["corporation_name"].map(CORPORACION_A_TIPO)
    chunk["anio"] = chunk["year"].astype(int)
    # ronda: 1/2 solo para PRESIDENTE (2018 y 2022 tuvieron segunda vuelta),
    # None para el resto. IMPORTANTE: NO se asigna como columna de pandas
    # (chunk["ronda"] = ...) -- se detecto en vivo que si un chunk mezcla
    # filas con ronda real (int) y filas sin ronda (None), pandas asciende
    # la columna entera a float64 y convierte los None en NaN. NaN nunca es
    # igual a None en la llave del diccionario (elec_map usa None de
    # verdad, construido con psycopg2), asi que TODAS las filas sin ronda
    # de ese chunk fallaban la resolucion de id_eleccion en silencio (paso
    # exactamente en el chunk que mezclaba Presidencial 2022 con Regional
    # 2023: 191.856 filas descartadas de golpe). Se calcula con una list
    # comprehension pura en Python, sin pasar nunca por una Series de
    # pandas, para que el tipo (int o None) no se vea afectado por lo que
    # haya en el resto del chunk.
    chunk["id_eleccion"] = [
        elec_map.get((anio, tipo, int(ronda) if pd.notna(ronda) else None))
        for anio, tipo, ronda in zip(chunk["anio"], chunk["tipo_eleccion"], chunk["round"])
    ]

    chunk["id_puesto"] = (chunk["municipality_code"] + "-" + chunk["zone_code"]
                           + "-" + chunk["voting_station_code"])
    chunk["numero_mesa"] = chunk["voting_table_number"].astype(int)
    chunk["id_mesa"] = list(map(mesa_map.get, zip(chunk["id_puesto"], chunk["numero_mesa"])))

    chunk["tipo_voto"] = chunk["candidate_code"].map(CODIGOS_VOTO_ESPECIAL).fillna("candidato")
    es_especial = chunk["candidate_code"].isin(CODIGOS_VOTO_ESPECIAL.keys())

    chunk["id_candidato"] = None
    chunk.loc[~es_especial, "id_candidato"] = chunk.loc[~es_especial, "candidate_name"].map(candidato_map)

    chunk["id_partido"] = None
    chunk.loc[~es_especial, "id_partido"] = chunk.loc[~es_especial, "political_party_code"].map(partido_map)

    chunk["votos"] = pd.to_numeric(chunk["total_votes"], errors="coerce")

    # Filas que no lograron resolver alguna FK obligatoria (id_eleccion,
    # id_puesto valido via id_mesa, votos) se descartan y se reportan --
    # no se insertan con NULL en una columna NOT NULL.
    validas = chunk["id_eleccion"].notna() & chunk["id_mesa"].notna() & chunk["votos"].notna()
    descartadas = len(chunk) - validas.sum()

    salida = chunk.loc[validas, [
        "id_eleccion", "id_puesto", "id_mesa", "id_candidato", "id_partido", "tipo_voto", "votos"
    ]]
    return salida, descartadas


def copiar_a_staging(conn, df_chunk):
    buf = io.StringIO()
    writer = csv.writer(buf)
    for row in df_chunk.itertuples(index=False):
        writer.writerow([
            int(row.id_eleccion), row.id_puesto, int(row.id_mesa),
            "" if pd.isna(row.id_candidato) else int(row.id_candidato),
            "" if pd.isna(row.id_partido) else int(row.id_partido),
            row.tipo_voto, int(row.votos),
        ])
    buf.seek(0)
    cur = conn.cursor()
    cur.copy_expert(
        "COPY staging_resultado (id_eleccion,id_puesto,id_mesa,id_candidato,id_partido,tipo_voto,votos) "
        "FROM STDIN WITH (FORMAT csv, NULL '')",
        buf,
    )


def mover_de_staging(conn):
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO resultado_electoral
            (id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto, votos)
        SELECT id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto, votos
        FROM staging_resultado
        ON CONFLICT (id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto) DO NOTHING
    """)
    insertadas = cur.rowcount
    cur.execute("TRUNCATE staging_resultado")
    conn.commit()
    return insertadas


def main():
    engine = get_engine()
    conn = engine.raw_connection()
    try:
        elec_map, candidato_map, mesa_map = construir_diccionarios(conn)
        partido_map = construir_mapa_partido(conn)
        crear_staging(conn)

        print(f"\nLeyendo y cargando {ARCHIVO} en chunks de {CHUNKSIZE}...")
        total_leidas = 0
        total_insertadas = 0
        total_descartadas = 0
        t0 = time.time()

        for i, chunk in enumerate(pd.read_csv(
            ARCHIVO, sep=";", usecols=COLUMNAS, dtype=str, encoding="utf-8", chunksize=CHUNKSIZE
        )):
            total_leidas += len(chunk)
            salida, descartadas = procesar_chunk(chunk, elec_map, candidato_map, partido_map, mesa_map)
            total_descartadas += descartadas
            if len(salida):
                copiar_a_staging(conn, salida)
                insertadas = mover_de_staging(conn)
                total_insertadas += insertadas
            else:
                insertadas = 0
            elapsed = time.time() - t0
            print(f"  chunk {i+1}: leidas={len(chunk)} descartadas={descartadas} "
                  f"insertadas={insertadas} | acumulado leidas={total_leidas} "
                  f"insertadas={total_insertadas} descartadas={total_descartadas} "
                  f"({elapsed:.0f}s)")

        print(f"\nTotal leidas: {total_leidas}")
        print(f"Total insertadas (protegidas por ON CONFLICT): {total_insertadas}")
        print(f"Total descartadas (FK sin resolver): {total_descartadas}")

    finally:
        conn.close()


if __name__ == "__main__":
    main()

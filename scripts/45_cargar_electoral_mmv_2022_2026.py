"""
Carga electoral desde archivos MMV (mesa a mesa, escrutinio oficial de la
Registraduria) — Memoria Maestra v19: Congreso 2022 (Senado + Camara) y
Presidencial 2026 2a vuelta, para el Valle del Cauca.

Fuentes:
  - 2022: MMV_CONGRESO_2022_VALLE.zip descargado del visor de historicos del
    observatorio (observatorio.registraduria.gov.co/congreso22/...). CSV de
    403 MB DENTRO del zip (se lee en streaming sin descomprimir a disco),
    encoding UTF-16, separado por COMAS con comillas. Columnas en espanol
    ("Código Departamento", ..., "Total Votos"). Trae Senado y Camara juntos
    (columna "Nombre Corporación") y ademas comuna y circunscripcion
    (NACIONAL/DEPARTAMENTAL/INDIGENAS/AFRO/CITREP).
  - 2026: MMV_XXX_31_000_XXX_XX_XX_XXX_1020.csv (ya estaba en datos_raw
    desde junio, solo se habia usado para divipole — los RESULTADOS nunca se
    habian cargado). Encoding utf-8-sig, separado por PUNTO Y COMA, columnas
    abreviadas (DEP;MUN;ZONA;PUESTO;MESA;COR...;PAR;CAN;VOTOS). Presidencial
    2a vuelta (Cepeda vs De la Espriella), ronda=2.

Decisiones de modelado (consistentes con scripts 23/24):
  - eleccion: (2022,'senado',NULL), (2022,'camara',NULL), (2026,'presidente',2).
    La CIRCUNSCRIPCION (nacional/indigena/afro/CITREP) NO se modela como
    eleccion aparte — resultado_electoral no tiene esa columna; los
    candidatos de circunscripciones distintas tienen nombres distintos, asi
    que los agregados por candidato siguen siendo correctos. PERO los votos
    especiales (blanco/nulo/no marcada) existen POR CIRCUNSCRIPCION en la
    misma mesa (detectado en la primera carga: 16.273 filas colisionaban) —
    por eso los resultados se AGREGAN con SUM(votos) por llave en staging
    antes del insert (misma leccion que hurtos, script 40): el blanco de una
    mesa queda como el total de todas las circunscripciones de esa
    corporacion. Documentado como decision de modelado.
  - partido: canonizacion por CODIGO de partido tomando el nombre mas largo
    (leccion del script 23), insercion por nombre con ON CONFLICT.
  - candidato: identidad por NOMBRE (candidate_code es posicion de tarjeton).
  - votos especiales: codigo de candidato 996/997/998 -> tipo_voto
    blanco/nulo/no_marcada con id_candidato=id_partido=NULL (en 2026 ademas
    vienen con partido "0000 CANDIDATOS TOTALES", que no se inserta como
    partido real).
  - id_puesto = MUN(3)-ZONA(2)-PUESTO(2) con ceros a la izquierda (mismo
    formato del script 23; los puestos/mesas nuevos se insertan con ON
    CONFLICT, sin lat/lon porque el MMV no la trae).
  - resultado_electoral: staging temporal + COPY + INSERT..ON CONFLICT
    (patron del script 24), idempotente via UNIQUE NULLS NOT DISTINCT.
"""
from bigdata_common import ROOT  # noqa: E402
import csv
import io
import zipfile
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE = str(ROOT / "datos_raw/registraduria/resultados_electorales")

CODIGOS_VOTO_ESPECIAL = {"996": "blanco", "997": "nulo", "998": "no_marcada"}
CORPORACION_A_TIPO = {"SENADO": "senado", "CAMARA": "camara", "PRESIDENTE": "presidente"}
BATCH = 100_000

ARCHIVOS = [
    {
        "etiqueta": "congreso_2022",
        "tipo": "zip_utf16",
        "ruta": rf"{BASE}\2022_congreso\MMV_CONGRESO_2022_VALLE.zip",
        "miembro": "MMV_CONGRESO_2022_VALLE/MMV_2022_31_VALLE.csv",
        "anio": 2022, "ronda": None,
        "fuente": {
            "entidad": "Registraduría Nacional del Estado Civil",
            "nombre_dataset": "Congreso 2022 - Resultados escrutinio mesa a mesa Valle del Cauca (MMV)",
            "url": "https://observatorio.registraduria.gov.co/congreso22/MMV_CONGRESO_2022_VALLE.zip",
        },
        # nombres de columna del CSV 2022 (espanol, utf-16, con tildes)
        "cols": {
            "mun": "Código Municipio", "zona": "Código Zona", "puesto": "Código Puesto",
            "nombre_puesto": "Nombre Puesto", "mesa": "Mesa",
            "corporacion": "Nombre Corporación",
            "cod_partido": "Código Partido", "nombre_partido": "Nombre Partido",
            "cod_candidato": "Código Candidato", "nombre_candidato": "Nombre Candidato",
            "votos": "Total Votos",
        },
    },
    {
        "etiqueta": "presidencial_2026_2v",
        "tipo": "csv_semicolon",
        "ruta": rf"{BASE}\2026_presidencial_2da_vuelta\MMV_XXX_31_000_XXX_XX_XX_XXX_1020.csv",
        "miembro": None,
        "anio": 2026, "ronda": 2,
        "fuente": {
            "entidad": "Registraduría Nacional del Estado Civil",
            "nombre_dataset": "Presidencial 2026 2ª vuelta - Resultados escrutinio mesa a mesa Valle del Cauca (MMV)",
            "url": "datos_raw/registraduria/resultados_electorales/2026_presidencial_2da_vuelta/ (descarga manual junio 2026, portal de escrutinios)",
        },
        "cols": {
            "mun": "MUN", "zona": "ZONA", "puesto": "PUESTO",
            "nombre_puesto": "PUESNOMBRE", "mesa": "MESA",
            "corporacion": "CORNOMBRE",
            "cod_partido": "PAR", "nombre_partido": "PARNOMBRE",
            "cod_candidato": "CAN", "nombre_candidato": "CANNOMBRE",
            "votos": "VOTOS",
        },
    },
]


def abrir_filas(archivo):
    """Itera dicts del CSV segun su formato, sin cargar todo a memoria."""
    if archivo["tipo"] == "zip_utf16":
        z = zipfile.ZipFile(archivo["ruta"])
        f = io.TextIOWrapper(z.open(archivo["miembro"]), encoding="utf-16")
        reader = csv.DictReader(f)
    else:
        f = open(archivo["ruta"], encoding="utf-8-sig", newline="")
        reader = csv.DictReader(f, delimiter=";")
    return reader


def obtener_o_insertar_fuente(conn, fuente):
    comunes = {"confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
               "frecuencia_actualizacion": "por_eleccion"}
    row = conn.execute(text("""
        SELECT id_fuente FROM fuente_dato
        WHERE entidad = :entidad AND nombre_dataset = :nombre_dataset
    """), fuente).fetchone()
    if row:
        print(f"  [fuente_dato] ya existe -> id_fuente={row[0]}")
        return row[0]
    id_f = conn.execute(text("""
        INSERT INTO fuente_dato
            (entidad, nombre_dataset, url, confiabilidad, fecha_descarga, fecha_dato, frecuencia_actualizacion)
        VALUES
            (:entidad, :nombre_dataset, :url, :confiabilidad, :fecha_descarga, :fecha_dato, :frecuencia_actualizacion)
        RETURNING id_fuente
    """), {**fuente, **comunes}).fetchone()[0]
    print(f"  [fuente_dato] creada -> id_fuente={id_f}")
    return id_f


def pasada_dimensiones(archivo):
    """Primera pasada: recolecta elecciones, partidos (canon por codigo),
    candidatos, puestos y mesas. Cabe en memoria (dimensiones, no hechos)."""
    c = archivo["cols"]
    elecciones = set()
    partidos = {}            # cod -> nombre mas largo
    candidatos = set()
    puestos = {}             # id_puesto -> nombre mas largo
    mesas = set()            # (id_puesto, numero_mesa)
    filas_totales = 0

    for r in abrir_filas(archivo):
        filas_totales += 1
        corp = (r[c["corporacion"]] or "").strip().upper()
        tipo = CORPORACION_A_TIPO.get(corp)
        if tipo is None:
            continue
        elecciones.add((archivo["anio"], tipo, archivo["ronda"], corp))

        cod_can = (r[c["cod_candidato"]] or "").strip().lstrip("0") or "0"
        es_especial = cod_can in CODIGOS_VOTO_ESPECIAL
        if not es_especial:
            cod_p = (r[c["cod_partido"]] or "").strip()
            nom_p = (r[c["nombre_partido"]] or "").strip()
            if cod_p and nom_p and len(nom_p) > len(partidos.get(cod_p, "")):
                partidos[cod_p] = nom_p
            nom_c = (r[c["nombre_candidato"]] or "").strip()
            if nom_c:
                candidatos.add(nom_c)

        mun = (r[c["mun"]] or "").strip().zfill(3)
        zona = (r[c["zona"]] or "").strip().zfill(2)
        pto = (r[c["puesto"]] or "").strip().zfill(2)
        id_puesto = f"{mun}-{zona}-{pto}"
        nom_puesto = (r[c["nombre_puesto"]] or "").strip()
        if len(nom_puesto) > len(puestos.get(id_puesto, "")):
            puestos[id_puesto] = nom_puesto
        try:
            mesas.add((id_puesto, int(r[c["mesa"]])))
        except (ValueError, TypeError):
            pass

    print(f"  filas: {filas_totales} | elecciones: {len(elecciones)} | partidos: {len(partidos)}"
          f" | candidatos: {len(candidatos)} | puestos: {len(puestos)} | mesas: {len(mesas)}")
    return elecciones, partidos, candidatos, puestos, mesas, filas_totales


def insertar_dimensiones(id_fuente, elecciones, partidos, candidatos, puestos, mesas):
    with engine.begin() as conn:
        for anio, tipo, ronda, corp in sorted(elecciones):
            conn.execute(text("""
                INSERT INTO eleccion (anio, tipo_eleccion, ronda, corporacion, territorio, id_fuente)
                VALUES (:anio, :tipo, :ronda, :corp, 'Valle del Cauca', :id_fuente)
                ON CONFLICT (anio, tipo_eleccion, ronda) DO NOTHING
            """), {"anio": anio, "tipo": tipo, "ronda": ronda, "corp": corp, "id_fuente": id_fuente})

        for nombre in sorted(set(partidos.values())):
            conn.execute(text("""
                INSERT INTO partido (nombre_partido, sigla) VALUES (:n, NULL)
                ON CONFLICT (nombre_partido) DO NOTHING
            """), {"n": nombre})

        for nombre in sorted(candidatos):
            conn.execute(text("""
                INSERT INTO candidato (nombre_candidato, id_partido, coalicion, anio)
                VALUES (:n, NULL, NULL, NULL)
                ON CONFLICT (nombre_candidato) DO NOTHING
            """), {"n": nombre})

        for id_puesto, nombre in sorted(puestos.items()):
            cod_zona = "-".join(id_puesto.split("-")[:2])
            conn.execute(text("""
                INSERT INTO zona_electoral (cod_zona, cod_divipole_mun, nombre_zona, id_fuente)
                VALUES (:cz, :cm, :nz, :id_fuente)
                ON CONFLICT (cod_zona) DO NOTHING
            """), {"cz": cod_zona, "cm": id_puesto.split("-")[0],
                   "nz": f"Zona {id_puesto.split('-')[1]}", "id_fuente": id_fuente})
            conn.execute(text("""
                INSERT INTO puesto_votacion (id_puesto, cod_zona, nombre_puesto)
                VALUES (:ip, :cz, :np)
                ON CONFLICT (id_puesto) DO NOTHING
            """), {"ip": id_puesto, "cz": cod_zona, "np": nombre or None})

        for id_puesto, numero in sorted(mesas):
            conn.execute(text("""
                INSERT INTO mesa_votacion (id_puesto, numero_mesa) VALUES (:ip, :nm)
                ON CONFLICT (id_puesto, numero_mesa) DO NOTHING
            """), {"ip": id_puesto, "nm": numero})
    print("  dimensiones insertadas (ON CONFLICT).")


def construir_mapas(conn_raw):
    cur = conn_raw.cursor()
    cur.execute("SELECT anio, tipo_eleccion, ronda, id_eleccion FROM eleccion")
    elec_map = {(a, t, r): i for a, t, r, i in cur.fetchall()}
    cur.execute("SELECT nombre_candidato, id_candidato FROM candidato")
    cand_map = {n: i for n, i in cur.fetchall()}
    cur.execute("SELECT nombre_partido, id_partido FROM partido")
    part_map = {n: i for n, i in cur.fetchall()}
    cur.execute("SELECT id_puesto, numero_mesa, id_mesa FROM mesa_votacion")
    mesa_map = {(p, n): i for p, n, i in cur.fetchall()}
    return elec_map, cand_map, part_map, mesa_map


def cargar_resultados(archivo, partidos_canon, conn_raw, elec_map, cand_map, part_map, mesa_map):
    c = archivo["cols"]
    cur = conn_raw.cursor()
    cur.execute("""
        CREATE TEMP TABLE IF NOT EXISTS staging_resultado (
            id_eleccion INTEGER, id_puesto VARCHAR(20), id_mesa INTEGER,
            id_candidato INTEGER, id_partido INTEGER, tipo_voto VARCHAR(20), votos INTEGER
        ) ON COMMIT PRESERVE ROWS
    """)
    conn_raw.commit()

    buf = io.StringIO()
    writer = csv.writer(buf)
    en_buf = 0
    total = 0
    insertadas = 0
    descartadas = 0

    def volcar():
        """Solo COPY a staging — el INSERT agregado se hace UNA vez al final,
        porque las filas que comparten llave (votos especiales por
        circunscripcion) pueden estar en batches distintos del archivo."""
        nonlocal en_buf, buf, writer
        if not en_buf:
            return
        buf.seek(0)
        cur.copy_expert(
            "COPY staging_resultado (id_eleccion,id_puesto,id_mesa,id_candidato,id_partido,tipo_voto,votos) "
            "FROM STDIN WITH (FORMAT csv, NULL '')", buf)
        conn_raw.commit()
        buf = io.StringIO()
        writer = csv.writer(buf)
        en_buf = 0

    for r in abrir_filas(archivo):
        total += 1
        corp = (r[c["corporacion"]] or "").strip().upper()
        tipo = CORPORACION_A_TIPO.get(corp)
        id_eleccion = elec_map.get((archivo["anio"], tipo, archivo["ronda"])) if tipo else None

        mun = (r[c["mun"]] or "").strip().zfill(3)
        zona = (r[c["zona"]] or "").strip().zfill(2)
        pto = (r[c["puesto"]] or "").strip().zfill(2)
        id_puesto = f"{mun}-{zona}-{pto}"
        try:
            id_mesa = mesa_map.get((id_puesto, int(r[c["mesa"]])))
        except (ValueError, TypeError):
            id_mesa = None

        cod_can = (r[c["cod_candidato"]] or "").strip().lstrip("0") or "0"
        tipo_voto = CODIGOS_VOTO_ESPECIAL.get(cod_can, "candidato")
        if tipo_voto == "candidato":
            id_candidato = cand_map.get((r[c["nombre_candidato"]] or "").strip())
            nom_p_canon = partidos_canon.get((r[c["cod_partido"]] or "").strip(), "")
            id_partido = part_map.get(nom_p_canon)
        else:
            id_candidato = None
            id_partido = None

        try:
            votos = int(r[c["votos"]])
        except (ValueError, TypeError):
            votos = None

        if id_eleccion is None or id_mesa is None or votos is None:
            descartadas += 1
            continue

        writer.writerow([id_eleccion, id_puesto, id_mesa,
                         "" if id_candidato is None else id_candidato,
                         "" if id_partido is None else id_partido,
                         tipo_voto, votos])
        en_buf += 1
        if en_buf >= BATCH:
            volcar()
            print(f"    ... {total} filas procesadas (en staging)")

    volcar()
    cur.execute("""
        INSERT INTO resultado_electoral
            (id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto, votos)
        SELECT id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto, SUM(votos)
        FROM staging_resultado
        GROUP BY id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto
        ON CONFLICT (id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto) DO NOTHING
    """)
    insertadas = cur.rowcount
    cur.execute("TRUNCATE staging_resultado")
    conn_raw.commit()
    print(f"  RESULTADOS {archivo['etiqueta']}: leidas={total} insertadas={insertadas} (agregadas por llave) descartadas={descartadas}")
    return total, insertadas, descartadas


def main():
    for archivo in ARCHIVOS:
        print(f"\n=== {archivo['etiqueta']} ===")
        print("  [pasada 1] dimensiones...")
        elecciones, partidos, candidatos, puestos, mesas, _ = pasada_dimensiones(archivo)

        with engine.begin() as conn:
            id_fuente = obtener_o_insertar_fuente(conn, archivo["fuente"])
        insertar_dimensiones(id_fuente, elecciones, partidos, candidatos, puestos, mesas)

        print("  [pasada 2] resultados...")
        conn_raw = engine.raw_connection()
        try:
            elec_map, cand_map, part_map, mesa_map = construir_mapas(conn_raw)
            total, insertadas, descartadas = cargar_resultados(
                archivo, partidos, conn_raw, elec_map, cand_map, part_map, mesa_map)
        finally:
            conn_raw.close()

        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO log_carga
                    (id_fuente, tabla_destino, archivo_original,
                     registros_leidos, registros_cargados, registros_error, estado, observaciones)
                VALUES (:idf, 'resultado_electoral', :arch, :leidos, :cargados, :errores, :estado,
                        'MMV escrutinio mesa a mesa. Circunscripciones fusionadas por corporacion (documentado en script 45).')
            """), {"idf": id_fuente, "arch": archivo["ruta"], "leidos": total,
                   "cargados": insertadas, "errores": descartadas,
                   "estado": "exitoso" if descartadas == 0 else "parcial"})


if __name__ == "__main__":
    main()

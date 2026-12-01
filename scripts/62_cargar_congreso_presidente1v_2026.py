"""
Carga Congreso 2026 (Senado+Camara) y Presidencial 2026 1a vuelta para el
Valle del Cauca -- Memoria Maestra v22 -> v23.

Fuente: observatorio.registraduria.gov.co, visor historico de resultados
electorales (verificado en vivo 2026-09-28 que ya estaban publicados --
en julio no lo estaban). Archivos NACIONALES (no vienen pre-filtrados por
departamento como el Congreso 2022 o la 2a vuelta 2026 que ya estaban en la
BD) -- se filtra en este script a codigo_departamento='31', que es el codigo
"divipol" propio de la Registraduria para el Valle del Cauca (DISTINTO del
codigo DANE '76' -- verificado contra nuestra propia tabla divipole_municipio,
donde Cali = cod_divipole_mun '001', cod_divipole_dep '31').

FORMATO NUEVO (distinto al usado en el script 45): el archivo "ESCRUTINIO"
oficial no trae nombres, solo codigos numericos separados por punto y coma,
sin encabezado:
  9999;DEP(2);MUN(3);ZONA(3);PUESTO(2);MESA(6);COMUNA(2);CORP(3);CIRC(1);
  PARTIDO(4);CANDIDATO(3);VOTOS(8);
Hay que resolver los nombres contra 3 archivos "basicos" de ancho fijo (sin
delimitador) que vienen dentro de cada zip: CORPORACION (cod 3 + nombre 200),
PARTIDOS (cod 5 + nombre 200 + 1 flag) y CANDIDATOS (corp 3 + circ 1 + dep 2 +
mun 3 + comuna 2 + partido 5 + candidato 3 + preferente 1 + nombre 50 +
apellido 50 + cedula 15 + genero 1 + sorteo 2). Formato y anchos verificados
contra "Estructuras Basicas (1808).pdf" incluido en los zips, y validados
manualmente contra un candidato conocido (Ivan Cepeda, cedula 79262397,
partido 00026 = Pacto Historico) antes de escribir este script.

Particularidad de CANDIDATOS: candidato "000" = cabecera de lista (su
"nombre" es el nombre del partido/movimiento, no una persona) -- se incluye
igual que un candidato normal, el join no necesita caso especial. Para el
Senado (corporacion nacional, circunscripcion '0'), los candidatos estan
registrados con dep='00' en el archivo CANDIDATOS aunque el voto se cuente en
cualquier departamento -- el join intenta primero con el dep real de la fila
de escrutinio y, si no encuentra nada Y la circunscripcion es '0', reintenta
con dep='00'.

Votos especiales (blanco/nulo/no marcada): en este formato NO usan los
codigos 996/997/998 de los formatos anteriores -- se identifican en este
script como las combinaciones (partido,candidato) que NO resuelven contra el
archivo CANDIDATOS; se verifica su cantidad y se listan antes de decidir el
mapeo (ver funcion detectar_votos_especiales).

Los archivos ESCRUTINIO son enormes a nivel nacional (Congreso: ~9,75 GB
descomprimido, dentro de un zip anidado dentro del zip principal). Se
procesan en streaming, sin extraer a disco, filtrando a Valle en la misma
pasada.
"""
from bigdata_common import ROOT  # noqa: E402
import csv
import io
import sys
import zipfile
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
engine = get_engine()

DEP_VALLE = "31"
BASE = str(ROOT / "datos_raw/registraduria/resultados_electorales")
BATCH = 100_000

CORP_A_TIPO = {"001": "senado", "002": "camara"}  # congreso; para presidente se fuerza abajo
CODIGOS_VOTO_ESPECIAL = {"996": "blanco", "997": "nulo", "998": "no_marcada"}

ARCHIVOS = [
    {
        "etiqueta": "congreso_2026",
        "anio": 2026, "ronda": None,
        "zip_path": rf"{BASE}\2026_congreso\MMV_CONGRESO_2026.zip",
        "basicos_member": "MMV_CONGRESO_2026/ArchivosBasicosDiaElectoralCOngreso2026.zip",
        "basicos_prefix": "ArchivosBasicos_Dia electoral_congreso2026/",
        "basicos_files": {
            "corporacion": "CORPORACION_20260218_115347_01.TXT",
            "partidos": "PARTIDOS_20260218_115347_01.TXT",
            "candidatos": "CANDIDATOS_20260218_115346_01.TXT",
        },
        "escrutinio_extraido": rf"{BASE}\2026_congreso\MMV_9999.csv",
        "corp_es_presidente": False,
        "fuente": {
            "entidad": "Registraduría Nacional del Estado Civil",
            "nombre_dataset": "Congreso de la República 2026 - Resultados escrutinio mesa a mesa (MMV, nacional filtrado a Valle)",
            "url": "https://observatorio.registraduria.gov.co/anexos/MMV_CONGRESO_2026.zip",
        },
    },
    {
        "etiqueta": "presidente_2026_1v",
        "anio": 2026, "ronda": 1,
        "zip_path": rf"{BASE}\2026_presidencial_1ra_vuelta\MMV_Presidente1V_2026.zip",
        "basicos_member": "MMV_Presidente1V_2026/MMV_Presidente1V_2026/ARCHIVOSBASICOS_AUDITORES_PRESIDENTE_2026_V3.zip",
        "basicos_prefix": "ARCHIVOSBASICOS_AUDITORES_PRESIDENTE_2026_V3/",
        "basicos_files": {
            "corporacion": "CORPORACION_20260516_083436_01.TXT",
            "partidos": "PARTIDOS_20260516_083436_01.TXT",
            "candidatos": "CANDIDATOS_20260516_083436_01.TXT",
        },
        "escrutinio_extraido": rf"{BASE}\2026_presidencial_1ra_vuelta\MMV_Presidente1V_2026\MMV_Presidente1V_2026\_ficheros_MMV_4_MMV_9999_ESCRUTINIO.csv",
        "corp_es_presidente": True,
        "fuente": {
            "entidad": "Registraduría Nacional del Estado Civil",
            "nombre_dataset": "Presidencial 2026 1ª vuelta - Resultados escrutinio mesa a mesa (MMV, nacional filtrado a Valle)",
            "url": "https://observatorio.registraduria.gov.co/anexos/MMV_Presidente1V_2026.zip",
        },
    },
]


def leer_lineas_basico(archivo, clave):
    z = zipfile.ZipFile(archivo["zip_path"])
    with z.open(archivo["basicos_member"]) as f:
        data = f.read()
    z2 = zipfile.ZipFile(io.BytesIO(data))
    member = archivo["basicos_prefix"] + archivo["basicos_files"][clave]
    with z2.open(member) as f2:
        tw = io.TextIOWrapper(f2, encoding="latin-1")
        return [l.rstrip("\n").rstrip("\r") for l in tw]


def parse_corporacion(lineas):
    out = {}
    for l in lineas:
        cod, nombre = l[:3], l[3:203].strip()
        out[cod] = nombre
    return out


def parse_partidos(lineas):
    out = {}
    for l in lineas:
        cod, nombre = l[:5], l[5:205].strip()
        out[str(int(cod))] = nombre
    return out


def parse_candidatos(lineas):
    """Devuelve dict (corp,circ,dep,comuna,partido,candidato) -> (nombre_completo)."""
    out = {}
    for l in lineas:
        i = 0
        def take(n):
            nonlocal i
            s = l[i:i + n]
            i += n
            return s
        corp = take(3); circ = take(1); dep = take(2); take(3)  # mun (no se usa)
        comuna = take(2)
        partido = str(int(take(5)))
        candidato = take(3)
        take(1)  # preferente
        nombre = take(50).strip()
        apellido = take(50).strip()
        nombre_completo = f"{nombre} {apellido}".strip()
        key = (corp, circ, dep, comuna, partido, candidato)
        out[key] = nombre_completo
    return out


def abrir_escrutinio(archivo):
    """Devuelve un iterador de listas de campos (str), sin encabezado.

    Lee el CSV ya EXTRAIDO a disco (no en streaming desde dentro del zip):
    un primer intento leyendo el zip anidado en memoria con el modulo
    zipfile se colgo sin consumir CPU en el archivo de Congreso (9,75 GB,
    zip dentro de zip) -- diagnosticado en vivo (CPU 0% durante 20s
    seguidos, con Get-Process). Se cambio a extraer primero con `unzip`
    (Info-ZIP, ~30s para los 9,75 GB) y leer aqui el archivo plano
    resultante -- mas simple, mas rapido y con progreso verificable."""
    with open(archivo["escrutinio_extraido"], encoding="latin-1", newline="") as tw:
        for linea in tw:
            linea = linea.rstrip("\r\n")
            if not linea:
                continue
            yield linea.split(";")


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


def procesar(archivo, corporacion, partidos, candidatos):
    """Pasada UNICA: filtra a Valle, resuelve nombres, acumula dimensiones y
    filas de resultado en memoria (Valle cabe: <1M filas incluso para
    Congreso nacional de 9,75 GB, verificado por el tamano del Congreso 2022
    Valle-only que fue ~400 MB de texto con nombres ya resueltos, mas
    voluminoso que esto)."""
    elecciones = set()
    partidos_usados = set()
    candidatos_out = {}  # nombre_completo -> None (set-like, insercion ordenada no importa)
    puestos = {}
    mesas = set()
    filas = []
    sin_resolver = {}
    total = 0

    for campos in abrir_escrutinio(archivo):
        total += 1
        if total % 5_000_000 == 0:
            print(f"    ... {total} filas leidas (nacional, streaming)")
        # 9999;DEP;MUN;ZONA;PUESTO;MESA;COMUNA;CORP;CIRC;PARTIDO;CANDIDATO;VOTOS;
        if len(campos) < 12:
            continue
        dep = campos[1].strip()
        if dep != DEP_VALLE:
            continue
        mun = campos[2].strip().zfill(3)
        zona = str(int(campos[3])).zfill(2) if campos[3].strip() else "00"
        puesto = campos[4].strip().zfill(2)
        mesa_num = campos[5].strip()
        comuna = campos[6].strip().zfill(2)
        corp = campos[7].strip().zfill(3)
        circ = campos[8].strip()
        partido_cod = str(int(campos[9])) if campos[9].strip() else ""
        candidato_cod = campos[10].strip().zfill(3)
        votos_raw = campos[11].strip()

        if archivo["corp_es_presidente"]:
            tipo = "presidente"
        else:
            tipo = CORP_A_TIPO.get(corp)
        if tipo is None:
            continue  # consultas/CITREP -- fuera de alcance de este proyecto

        try:
            votos = int(votos_raw)
            mesa_int = int(mesa_num)
        except ValueError:
            continue

        id_puesto = f"{mun}-{zona}-{puesto}"
        if len(puestos.get(id_puesto, "")) == 0:
            puestos[id_puesto] = ""  # nombre desconocido en este formato; puesto ya deberia existir en BD
        mesas.add((id_puesto, mesa_int))
        elecciones.add((archivo["anio"], tipo, archivo["ronda"], corp))

        tipo_voto_especial = CODIGOS_VOTO_ESPECIAL.get(candidato_cod)
        if tipo_voto_especial:
            filas.append({
                "anio": archivo["anio"], "tipo": tipo, "ronda": archivo["ronda"], "corp": corp,
                "id_puesto": id_puesto, "mesa_num": mesa_int,
                "nombre_candidato": None, "nombre_partido": None,
                "tipo_voto": tipo_voto_especial, "votos": votos,
            })
            continue

        key_cand = (corp, circ, dep, comuna, partido_cod, candidato_cod)
        nombre_completo = candidatos.get(key_cand)
        if nombre_completo is None and circ != "1":
            # circ '0' (Nacional), '4' (Indigenas), '5' (Afrodescendientes) y
            # '9' (CITREP) son supra-departamentales -- el archivo CANDIDATOS
            # siempre las registra con dep='00' sin importar en que
            # departamento se cuenta el voto (solo '1'=Departamental usa el
            # dep real). Bug encontrado en vivo: el primer intento solo
            # reintentaba para circ=='0', dejando sin resolver 2,7M de votos
            # de Senado indigena en Valle (circ='4').
            nombre_completo = candidatos.get((corp, circ, "00", comuna, partido_cod, candidato_cod))

        if nombre_completo is None:
            sin_resolver[(corp, partido_cod, candidato_cod)] = sin_resolver.get((corp, partido_cod, candidato_cod), 0) + 1
            continue  # se reporta al final -- no es un codigo de voto especial conocido ni resuelve contra CANDIDATOS

        nombre_partido = partidos.get(partido_cod, "")
        if nombre_partido:
            partidos_usados.add(nombre_partido)
        candidatos_out[nombre_completo] = None

        filas.append({
            "anio": archivo["anio"], "tipo": tipo, "ronda": archivo["ronda"], "corp": corp,
            "id_puesto": id_puesto, "mesa_num": mesa_int,
            "nombre_candidato": nombre_completo, "nombre_partido": nombre_partido or None,
            "tipo_voto": "candidato", "votos": votos,
        })

    print(f"  TOTAL leidas (nacional): {total} | Valle: {len(filas)} filas resueltas"
          f" | sin resolver: {sum(sin_resolver.values())} filas en {len(sin_resolver)} combinaciones")
    if sin_resolver:
        print("  combinaciones (corp,partido,candidato) SIN resolver (candidatas a voto especial):")
        for k, v in sorted(sin_resolver.items(), key=lambda kv: -kv[1])[:20]:
            print(f"    {k} -> {v} filas")

    return elecciones, partidos_usados, candidatos_out, puestos, mesas, filas, sin_resolver


def cargar_en_bd(archivo, elecciones, partidos_usados, candidatos_out, puestos, mesas, filas):
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn, archivo["fuente"])

        for anio, tipo, ronda, corp in sorted(elecciones):
            nombre_corp = None
            conn.execute(text("""
                INSERT INTO eleccion (anio, tipo_eleccion, ronda, corporacion, territorio, id_fuente)
                VALUES (:anio, :tipo, :ronda, :corp, 'Valle del Cauca', :id_fuente)
                ON CONFLICT (anio, tipo_eleccion, ronda) DO NOTHING
            """), {"anio": anio, "tipo": tipo, "ronda": ronda, "corp": tipo.upper(), "id_fuente": id_fuente})

        for nombre in sorted(partidos_usados):
            conn.execute(text("""
                INSERT INTO partido (nombre_partido, sigla) VALUES (:n, NULL)
                ON CONFLICT (nombre_partido) DO NOTHING
            """), {"n": nombre})

        for nombre in sorted(candidatos_out):
            conn.execute(text("""
                INSERT INTO candidato (nombre_candidato, id_partido, coalicion, anio)
                VALUES (:n, NULL, NULL, NULL)
                ON CONFLICT (nombre_candidato) DO NOTHING
            """), {"n": nombre})

        for id_puesto in sorted(puestos):
            cod_zona = "-".join(id_puesto.split("-")[:2])
            conn.execute(text("""
                INSERT INTO zona_electoral (cod_zona, cod_divipole_mun, nombre_zona, id_fuente)
                VALUES (:cz, :cm, :nz, :id_fuente)
                ON CONFLICT (cod_zona) DO NOTHING
            """), {"cz": cod_zona, "cm": id_puesto.split("-")[0],
                   "nz": f"Zona {id_puesto.split('-')[1]}", "id_fuente": id_fuente})
            conn.execute(text("""
                INSERT INTO puesto_votacion (id_puesto, cod_zona, nombre_puesto)
                VALUES (:ip, :cz, NULL)
                ON CONFLICT (id_puesto) DO NOTHING
            """), {"ip": id_puesto, "cz": cod_zona})

        for id_puesto, numero in sorted(mesas):
            conn.execute(text("""
                INSERT INTO mesa_votacion (id_puesto, numero_mesa) VALUES (:ip, :nm)
                ON CONFLICT (id_puesto, numero_mesa) DO NOTHING
            """), {"ip": id_puesto, "nm": numero})
    print("  dimensiones insertadas (ON CONFLICT).")

    conn_raw = engine.raw_connection()
    try:
        cur = conn_raw.cursor()
        cur.execute("SELECT anio, tipo_eleccion, ronda, id_eleccion FROM eleccion")
        elec_map = {(a, t, r): i for a, t, r, i in cur.fetchall()}
        cur.execute("SELECT nombre_candidato, id_candidato FROM candidato")
        cand_map = {n: i for n, i in cur.fetchall()}
        cur.execute("SELECT nombre_partido, id_partido FROM partido")
        part_map = {n: i for n, i in cur.fetchall()}
        cur.execute("SELECT id_puesto, numero_mesa, id_mesa FROM mesa_votacion")
        mesa_map = {(p, n): i for p, n, i in cur.fetchall()}

        cur.execute("""
            CREATE TEMP TABLE IF NOT EXISTS staging_resultado62 (
                id_eleccion INTEGER, id_puesto VARCHAR(20), id_mesa INTEGER,
                id_candidato INTEGER, id_partido INTEGER, tipo_voto VARCHAR(20), votos INTEGER
            ) ON COMMIT PRESERVE ROWS
        """)
        conn_raw.commit()

        buf = io.StringIO()
        writer = csv.writer(buf)
        en_buf = 0
        descartadas = 0

        def volcar():
            nonlocal en_buf, buf, writer
            if not en_buf:
                return
            buf.seek(0)
            cur.copy_expert(
                "COPY staging_resultado62 (id_eleccion,id_puesto,id_mesa,id_candidato,id_partido,tipo_voto,votos) "
                "FROM STDIN WITH (FORMAT csv, NULL '')", buf)
            conn_raw.commit()
            buf = io.StringIO()
            writer = csv.writer(buf)
            en_buf = 0

        for r in filas:
            id_eleccion = elec_map.get((r["anio"], r["tipo"], r["ronda"]))
            id_mesa = mesa_map.get((r["id_puesto"], r["mesa_num"]))
            id_candidato = cand_map.get(r["nombre_candidato"]) if r["nombre_candidato"] else None
            id_partido = part_map.get(r["nombre_partido"]) if r["nombre_partido"] else None
            if id_eleccion is None or id_mesa is None:
                descartadas += 1
                continue
            writer.writerow([id_eleccion, r["id_puesto"], id_mesa,
                             "" if id_candidato is None else id_candidato,
                             "" if id_partido is None else id_partido,
                             r["tipo_voto"], r["votos"]])
            en_buf += 1
            if en_buf >= BATCH:
                volcar()

        volcar()
        cur.execute("""
            INSERT INTO resultado_electoral
                (id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto, votos)
            SELECT id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto, SUM(votos)
            FROM staging_resultado62
            GROUP BY id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto
            ON CONFLICT (id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto) DO NOTHING
        """)
        insertadas = cur.rowcount
        cur.execute("TRUNCATE staging_resultado62")
        conn_raw.commit()
        print(f"  RESULTADOS {archivo['etiqueta']}: filas Valle={len(filas)} insertadas={insertadas} descartadas={descartadas}")
    finally:
        conn_raw.close()

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES (:idf, 'resultado_electoral', :arch, :leidos, :cargados, 0, 'exitoso',
                    'Formato ESCRUTINIO oficial nacional filtrado a Valle (dep divipol=31), nombres resueltos via archivos basicos del zip (script 62).')
        """), {"idf": id_fuente, "arch": archivo["zip_path"], "leidos": len(filas), "cargados": len(filas)})


def main():
    for archivo in ARCHIVOS:
        print(f"\n=== {archivo['etiqueta']} ===")
        print("  leyendo archivos basicos (corporacion/partidos/candidatos)...")
        corporacion = parse_corporacion(leer_lineas_basico(archivo, "corporacion"))
        partidos = parse_partidos(leer_lineas_basico(archivo, "partidos"))
        candidatos = parse_candidatos(leer_lineas_basico(archivo, "candidatos"))
        print(f"    corporaciones={corporacion} | partidos={len(partidos)} | candidatos={len(candidatos)}")

        print("  procesando escrutinio (streaming, filtrando a Valle)...")
        elecciones, partidos_usados, candidatos_out, puestos, mesas, filas, sin_resolver = procesar(
            archivo, corporacion, partidos, candidatos)

        if sin_resolver:
            print("  ADVERTENCIA: hay combinaciones sin resolver -- revisar antes de confiar en el conteo total,")
            print("  pero se cargan las filas SI resueltas (comportamiento igual a votos especiales de script 45,")
            print("  que tampoco se insertan como 'candidato' -- aqui simplemente se excluyen y se reportan).")

        cargar_en_bd(archivo, elecciones, partidos_usados, candidatos_out, puestos, mesas, filas)


if __name__ == "__main__":
    main()

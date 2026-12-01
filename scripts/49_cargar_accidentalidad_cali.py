# -*- coding: utf-8 -*-
"""
Cierre del hueco de accidentalidad vial CON UBICACION (Memoria Maestra v19 ->
continuidad, 2026-08-04). Hasta ahora solo existia "Homicidio en accidente de
transito" de la Policia Nacional, pre-agregado a nivel MUNICIPIO (sin
direccion). La Secretaria de Movilidad de Cali (datos.cali.gov.co) publica
dos datasets con DIRECCION de cada caso:

  - lesionados-en-santiago-de-cali-del-2016-2025.csv (51.236 filas, 2016 a
    jul-2025, TODOS con lesionados por diseño del dataset) -- 60% con
    direccion utilizable (30.727), tiene banderas de actor vial (auto/moto/
    ciclista/peaton).
  - siniestralidad_2016_2024.csv (219.070 filas) -- OJO: pese al nombre del
    archivo, las fechas reales solo van de 2016 a jul-2019 (verificado antes
    de cargar); no es un error de carga, es como viene la fuente. Trae
    "Negativo" (denuncia que resulto no ser accidente real, 149.379 filas,
    NO se carga), "Solo daños", "Con lesionado" y "Con fallecido". Solo
    39% de los NO-negativos trae direccion utilizable.

Ambos archivos duplican columnas con el mismo nombre en el header (dos
"Tipo confirmado", dos "Tipo clase de accidente") -- csv.DictReader pierde
la primera al sobreescribirla; se lee con csv.reader posicional.

Normalizacion de direccion -> hasta 2 "vias" (via_1/via_2): regex que
detecta CALLE/CARRERA/AVENIDA/TRANSVERSAL/DIAGONAL (+ abreviaturas
CL/CRA/CR/AV/TV/DG) seguido de numero y sufijo de letra opcional, ignorando
"OESTE/NORTE", numeros de casa ("7 - 00") y demas ruido. ~90% de las
direcciones de lesionados resuelven a 2 vias; el resto son referencias a
clinicas/CAI/hospitales (destino de la ambulancia, no el sitio del choque)
y se cargan con via_1/via_2 = NULL, direccion_reporte igual se guarda.

id_externo: no hay codigo de fila estable en fuente (los correlativos de
"Codigo" de siniestralidad no cubren lesionados) -- se usa un hash
deterministico de fecha+hora+direccion+tipo, exclusivo por dataset (dos
fuente_dato distintas), para que ON CONFLICT proteja una recarga.

LECCION CRITICA DE CALIDAD DE DATOS (encontrada al auditar el ranking de
muertes por via, no antes de cargar -- verificar SIEMPRE el ranking de
"top" contra las direcciones crudas antes de reportarlo): en los casos
"con_fallecido", varios agentes de transito registran la direccion de la
CLINICA donde se confirmo la muerte, no el sitio real del choque.
Confirmado con evidencia textual explicita ("Carrera 46 Con Calle 9C-85
CLINICA COLOMBIA", "Calle 18-48 CLINICA VALLE LILI Con Carrera 98") y
patron de repeticion anomala (Carrera 46 x Calle 9C: 72 de 113 registros
en esa interseccion puntual marcados como fallecido -- una tasa de
mortalidad del 64%, imposible para una interseccion real; el resto del
dataset promedia <1%). Vias/pares identificados como contaminados:
CARRERA 46 x CALLE 9(C/D) (Clinica Colombia), CARRERA 98 x CALLE 18
(Fundacion Valle del Lili), AVENIDA 4 x CALLE 22 NORTE (clinica sin
confirmar cual). NO se intento una limpieza automatica completa (exigiria
una lista exhaustiva de direcciones de clinicas de Cali, fuera de alcance)
-- el ranking por CANTIDAD TOTAL de accidentes no esta afectado de forma
material (estos 3 pares contaminados no aparecen en el top 20 por volumen,
solo distorsionan el ranking por MUERTES). Cualquier analisis futuro de
"vias mas mortales" debe excluir estos pares o usar la fuente ANSV
(ya solicitada por peticion) en vez de esta.
"""
from bigdata_common import ROOT  # noqa: E402
import csv
import hashlib
import re
from datetime import date, datetime

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE = str(ROOT / "datos_raw/cali_movilidad_accidentalidad")
COD_MUNICIPIO_CALI = "76001"

PAT_VIA = re.compile(
    r"\b(CALLE|CARRERA|AVENIDA|TRANSVERSAL|DIAGONAL|AUTOPISTA|CIRCUNVALAR|CRA|CR|CL|AV|TV|DG)\.?"
    r"\s*(\d+)\s*([A-Z])?(?![A-Z])"
)
TIPOS_VIA = {"CRA": "CARRERA", "CR": "CARRERA", "CL": "CALLE", "AV": "AVENIDA",
             "TV": "TRANSVERSAL", "DG": "DIAGONAL"}


def normalizar_vias(direccion):
    vias = []
    for m in PAT_VIA.finditer(direccion.upper()):
        tipo, num, letra = m.groups()
        tipo = TIPOS_VIA.get(tipo, tipo)
        nombre = f"{tipo} {int(num)}" + (f" {letra}" if letra else "")
        if nombre not in vias:
            vias.append(nombre)
    return (vias[0] if len(vias) > 0 else None, vias[1] if len(vias) > 1 else None)


def parse_fecha(raw):
    try:
        return datetime.strptime(raw.strip(), "%d/%m/%Y").date()
    except (ValueError, AttributeError):
        return None


def id_externo_de(*partes):
    return hashlib.sha1("|".join(str(p) for p in partes).encode("utf-8")).hexdigest()[:40]


def obtener_o_insertar_fuente(conn, fuente):
    row = conn.execute(text("""
        SELECT id_fuente FROM fuente_dato
        WHERE entidad = :entidad AND nombre_dataset = :nombre_dataset
    """), fuente).fetchone()
    if row:
        print(f"  [fuente_dato] ya existe -> id_fuente={row[0]}")
        return row[0]
    comunes = {"confiabilidad": "alta", "fecha_descarga": date.today(),
               "fecha_dato": None, "frecuencia_actualizacion": "sin_definir"}
    id_f = conn.execute(text("""
        INSERT INTO fuente_dato
            (entidad, nombre_dataset, url, confiabilidad, fecha_descarga, fecha_dato, frecuencia_actualizacion)
        VALUES
            (:entidad, :nombre_dataset, :url, :confiabilidad, :fecha_descarga, :fecha_dato, :frecuencia_actualizacion)
        RETURNING id_fuente
    """), {**fuente, **comunes}).fetchone()[0]
    print(f"  [fuente_dato] creada -> id_fuente={id_f}")
    return id_f


def insertar_lote(conn, id_fuente, filas, archivo, tabla_destino="accidente_transito"):
    cargados = 0
    for r in filas:
        conn.execute(text("""
            INSERT INTO accidente_transito
                (cod_municipio, fecha_ocurrencia, anio_dato, tipo_accidente, clase_accidente,
                 direccion_reporte, via_1, via_2, actor_automovil, actor_moto, actor_ciclista,
                 actor_peaton, id_fuente, id_externo)
            VALUES
                (:cod_municipio, :fecha_ocurrencia, :anio_dato, :tipo_accidente, :clase_accidente,
                 :direccion_reporte, :via_1, :via_2, :actor_automovil, :actor_moto, :actor_ciclista,
                 :actor_peaton, :id_fuente, :id_externo)
            ON CONFLICT (id_fuente, id_externo) DO NOTHING
        """), {**r, "id_fuente": id_fuente})
        cargados += 1
    conn.execute(text("""
        INSERT INTO log_carga
            (id_fuente, tabla_destino, archivo_original,
             registros_leidos, registros_cargados, registros_error, estado, observaciones)
        VALUES
            (:id_fuente, :tabla, :archivo, :leidos, :cargados, 0, 'exitoso',
             'Vía normalizada por regex desde dirección en texto libre, sin geocodificación.')
    """), {"id_fuente": id_fuente, "tabla": tabla_destino, "archivo": archivo,
           "leidos": len(filas), "cargados": cargados})
    return cargados


def cargar_lesionados():
    print("\n--- lesionados_2016_2025.csv ---")
    with open(f"{BASE}\\lesionados_2016_2025.csv", encoding="latin-1", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        next(rd)
        filas_raw = list(rd)
    print(f"  filas leidas: {len(filas_raw)}")

    filas = []
    for r in filas_raw:
        fecha, hora, _tipo1, _placa, direccion, clase = r[0], r[1], r[2], r[3], r[4], r[5]
        f_date = parse_fecha(fecha)
        direccion = direccion.strip()
        via_1, via_2 = normalizar_vias(direccion) if direccion and direccion != "." else (None, None)
        filas.append({
            "cod_municipio": COD_MUNICIPIO_CALI,
            "fecha_ocurrencia": f_date,
            "anio_dato": f_date.year if f_date else None,
            "tipo_accidente": "con_lesionado",
            "clase_accidente": clase.strip() if clase and clase != "." else None,
            "direccion_reporte": direccion if direccion != "." else None,
            "via_1": via_1, "via_2": via_2,
            "actor_automovil": r[6].strip() == "1",
            "actor_moto": r[7].strip() == "1",
            "actor_ciclista": r[8].strip() == "1",
            "actor_peaton": r[9].strip() == "1",
            "id_externo": id_externo_de(fecha, hora, direccion, clase),
        })

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn, {
            "entidad": "Alcaldía de Santiago de Cali (Secretaría de Movilidad)",
            "nombre_dataset": "Lesionados en accidentes de tránsito, Santiago de Cali 2016-2025",
            "url": "https://datos.cali.gov.co/dataset/lesionados-en-accidentes-de-transito",
        })
        cargados = insertar_lote(conn, id_fuente, filas, "lesionados_2016_2025.csv")
    print(f"  Insertados (protegidos por ON CONFLICT): {cargados}")


def cargar_siniestralidad():
    print("\n--- siniestralidad_2016_2024.csv (real: 2016 a jul-2019) ---")
    with open(f"{BASE}\\siniestralidad_2016_2024.csv", encoding="latin-1", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        next(rd)
        filas_raw = list(rd)
    print(f"  filas leidas: {len(filas_raw)}")

    MAPA_TIPO = {
        "Con fallecido": "con_fallecido",
        "Con lesionado": "con_lesionado",
        "Solo daños": "solo_danos",
    }
    filas = []
    sin_confirmar = 0
    for r in filas_raw:
        codigo, fecha, tipo_amplio, direccion, clase = r[0], r[1], r[2], r[3], r[4]
        tipo = MAPA_TIPO.get(tipo_amplio.strip())
        if tipo is None:  # 'Negativo': denuncia que no fue un accidente real
            sin_confirmar += 1
            continue
        f_date = parse_fecha(fecha)
        direccion = direccion.strip()
        via_1, via_2 = normalizar_vias(direccion) if direccion and direccion != "." else (None, None)
        filas.append({
            "cod_municipio": COD_MUNICIPIO_CALI,
            "fecha_ocurrencia": f_date,
            "anio_dato": f_date.year if f_date else None,
            "tipo_accidente": tipo,
            "clase_accidente": clase.strip() if clase and clase != "." else None,
            "direccion_reporte": direccion if direccion != "." else None,
            "via_1": via_1, "via_2": via_2,
            "actor_automovil": None, "actor_moto": None,
            "actor_ciclista": None, "actor_peaton": None,
            "id_externo": id_externo_de("sin", codigo),
        })
    print(f"  confirmados (excluye 'Negativo'): {len(filas)} | negativos descartados: {sin_confirmar}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn, {
            "entidad": "Alcaldía de Santiago de Cali (Secretaría de Movilidad)",
            "nombre_dataset": "Siniestralidad en Santiago de Cali (reporte de accidentes según tipo)",
            "url": "https://datos.cali.gov.co/dataset/reporte-de-accidentes-segun-tipo-ano-2018-al-2020",
        })
        cargados = insertar_lote(conn, id_fuente, filas, "siniestralidad_2016_2024.csv")
    print(f"  Insertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    cargar_lesionados()
    cargar_siniestralidad()

"""
Carga 2014 (Presidencial 1a/2a vuelta, Senado, Camara) y 2015 (Alcaldia,
Gobernacion, Asamblea, Concejo) para el Valle del Cauca -- Memoria Maestra
v22 -> v23, a peticion del usuario ("todas las elecciones desde el 2014").

Fuente: CEDAE / Datasketch (cedae.dskt.ch), que republica resultados
oficiales de la Registraduria en CSV desde 1958. Se prefirio a la fuente
oficial porque el observatorio de la Registraduria SOLO distribuye 2014 y
2015 como instaladores .exe de una app de escritorio de esa epoca (ver
sql/36_resultado_electoral_municipio_20260928.sql para el detalle de esa
investigacion) -- no hay CSV/MMV oficial descargable para esos anios.

LIMITACION REAL de esta fuente (por eso usa tabla nueva
resultado_electoral_municipio en vez de resultado_electoral): viene a nivel
de MUNICIPIO, no trae puesto ni mesa. No se inventa esa granularidad.

Tambien sin resolver: el codigo_partido (numerico) no trae un archivo de
equivalencia nombre en esta fuente -- se deja id_partido en NULL para todas
estas filas (no se adivina el nombre del partido). El nombre del
candidato/lista (nombre_candidato) SI se construye completo (apellidos +
nombres, o solo "nombres" cuando es un total de lista/partido sin persona
individual -- mismo patron que las cabeceras de lista del script 45/62).

Votos especiales: codigo_lista 996/997/998 = blanco/nulo/no_marcada (mismos
codigos que el resto del proyecto, verificado en la fuente antes de cargar).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import csv
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE = str(ROOT / "datos_raw/registraduria/resultados_electorales")
CODIGOS_VOTO_ESPECIAL = {"996": "blanco", "997": "nulo", "998": "no_marcada"}
TIPO_MAP = {
    "Presidencia": "presidente",
    "Senado": "senado",
    "Cámara de Representantes": "camara",
    "Alcaldía Municipal": "alcalde",
    "Gobernación": "gobernador",
    "Asamblea Departamental": "asamblea",
    "Concejo Municipal": "concejo",
}

ARCHIVOS = [
    {"path": rf"{BASE}\2014_presidente_congreso\2014_presidencia_primera_vuelta.dta.csv",
     "anio": 2014, "ronda": 1, "etiqueta": "presidencia_2014_1v"},
    {"path": rf"{BASE}\2014_presidente_congreso\2014_presidencia_segunda_vuelta.dta.csv",
     "anio": 2014, "ronda": 2, "etiqueta": "presidencia_2014_2v"},
    {"path": rf"{BASE}\2014_presidente_congreso\2014_senado.dta.csv",
     "anio": 2014, "ronda": None, "etiqueta": "senado_2014"},
    {"path": rf"{BASE}\2014_presidente_congreso\2014_camara.dta.csv",
     "anio": 2014, "ronda": None, "etiqueta": "camara_2014"},
    {"path": rf"{BASE}\2015_territoriales\2015_alcaldia.dta.csv",
     "anio": 2015, "ronda": None, "etiqueta": "alcaldia_2015"},
    {"path": rf"{BASE}\2015_territoriales\2015_gobernacion.dta.csv",
     "anio": 2015, "ronda": None, "etiqueta": "gobernacion_2015"},
    {"path": rf"{BASE}\2015_territoriales\2015_asamblea.dta.csv",
     "anio": 2015, "ronda": None, "etiqueta": "asamblea_2015"},
    {"path": rf"{BASE}\2015_territoriales\2015_concejo.dta.csv",
     "anio": 2015, "ronda": None, "etiqueta": "concejo_2015"},
]

FUENTE = {
    "entidad": "CEDAE (Datasketch) - republicación de resultados oficiales Registraduría",
    "nombre_dataset": "Resultados electorales históricos por municipio (1958-2019)",
    "url": "https://cedae.datasketch.co/datos-democracia/resultados-electorales/descarga-los-datos/",
    "licencia": None,
    "confiabilidad": "media",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
    "frecuencia_actualizacion": "no_aplica",
    "observaciones": (
        "Fuente secundaria (republicación), no la Registraduría directamente -- se usó porque "
        "el observatorio oficial de la Registraduría solo distribuye 2014/2015 como instaladores "
        ".exe de una aplicación de escritorio obsoleta, sin CSV/API. Granularidad: MUNICIPIO, no "
        "mesa ni puesto (a diferencia de resultado_electoral). id_partido queda NULL para estas "
        "filas: la fuente no trae un archivo de equivalencia código->nombre de partido."
    ),
}


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def detectar_encoding(path):
    """Los 8 CSV de CEDAE NO comparten encoding (verificado: camara/alcaldia
    son UTF-8, gobernacion es cp1252 -- un primer intento con latin-1 fijo
    para todos produjo nombres y tipo_eleccion mal decodificados, ver
    docstring del modulo). Se detecta por archivo probando UTF-8 estricto."""
    with open(path, "rb") as f:
        muestra = f.read(200_000)
    try:
        muestra.decode("utf-8")
        return "utf-8-sig"
    except UnicodeDecodeError:
        return "cp1252"


def leer_filas_valle(archivo):
    enc = detectar_encoding(archivo["path"])
    print(f"  encoding detectado: {enc}")
    with open(archivo["path"], encoding=enc, newline="") as f:
        reader = csv.DictReader(f)
        return [r for r in reader if (r.get("departamento") or "").strip().upper() == "VALLE DEL CAUCA"]


def main():
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)

    for archivo in ARCHIVOS:
        print(f"\n=== {archivo['etiqueta']} ===")
        filas_raw = leer_filas_valle(archivo)
        print(f"  filas Valle del Cauca: {len(filas_raw)}")

        elecciones = set()
        candidatos = set()
        procesadas = []
        for r in filas_raw:
            tipo = TIPO_MAP.get((r.get("tipo_eleccion") or "").strip())
            if tipo is None:
                continue
            cod_municipio = (r.get("codmpio") or "").strip().zfill(5)
            codigo_lista = (r.get("codigo_lista") or "").strip()
            tipo_voto = CODIGOS_VOTO_ESPECIAL.get(codigo_lista, "candidato")
            votos_raw = (r.get("votos") or "").strip()
            try:
                votos = int(votos_raw)
                curules = int((r.get("curules") or "0").strip() or 0)
            except ValueError:
                continue

            nombre_candidato = None
            if tipo_voto == "candidato":
                partes = [r.get("primer_apellido", ""), r.get("segundo_apellido", ""), r.get("nombres", "")]
                nombre_candidato = " ".join(p.strip() for p in partes if p and p.strip())
                nombre_candidato = " ".join(nombre_candidato.split())  # colapsar espacios
                if not nombre_candidato:
                    continue
                candidatos.add(nombre_candidato)

            elecciones.add((archivo["anio"], tipo, archivo["ronda"]))
            procesadas.append({
                "anio": archivo["anio"], "tipo": tipo, "ronda": archivo["ronda"],
                "cod_municipio": cod_municipio, "nombre_candidato": nombre_candidato,
                "tipo_voto": tipo_voto, "votos": votos, "curules": curules,
            })

        with engine.begin() as conn:
            for anio, tipo, ronda in sorted(elecciones):
                conn.execute(text("""
                    INSERT INTO eleccion (anio, tipo_eleccion, ronda, corporacion, territorio, id_fuente)
                    VALUES (:anio, :tipo, :ronda, :corp, 'Valle del Cauca', :id_fuente)
                    ON CONFLICT (anio, tipo_eleccion, ronda) DO NOTHING
                """), {"anio": anio, "tipo": tipo, "ronda": ronda, "corp": tipo.upper(), "id_fuente": id_fuente})
            for nombre in sorted(candidatos):
                conn.execute(text("""
                    INSERT INTO candidato (nombre_candidato, id_partido, coalicion, anio)
                    VALUES (:n, NULL, NULL, NULL)
                    ON CONFLICT (nombre_candidato) DO NOTHING
                """), {"n": nombre})

            elec_map = {(a, t, r): i for a, t, r, i in conn.execute(
                text("SELECT anio, tipo_eleccion, ronda, id_eleccion FROM eleccion")).fetchall()}
            cand_map = {n: i for n, i in conn.execute(
                text("SELECT nombre_candidato, id_candidato FROM candidato")).fetchall()}

            cargadas = 0
            for p in procesadas:
                id_eleccion = elec_map.get((p["anio"], p["tipo"], p["ronda"]))
                id_candidato = cand_map.get(p["nombre_candidato"]) if p["nombre_candidato"] else None
                if id_eleccion is None:
                    continue
                res = conn.execute(text("""
                    INSERT INTO resultado_electoral_municipio
                        (id_eleccion, cod_municipio, id_candidato, id_partido, tipo_voto, votos, curules, id_fuente)
                    VALUES
                        (:id_eleccion, :cod_municipio, :id_candidato, NULL, :tipo_voto, :votos, :curules, :id_fuente)
                    ON CONFLICT (id_eleccion, cod_municipio, id_candidato, id_partido, tipo_voto) DO NOTHING
                """), {"id_eleccion": id_eleccion, "cod_municipio": p["cod_municipio"],
                       "id_candidato": id_candidato, "tipo_voto": p["tipo_voto"],
                       "votos": p["votos"], "curules": p["curules"], "id_fuente": id_fuente})
                if res.rowcount:
                    cargadas += 1

            conn.execute(text("""
                INSERT INTO log_carga
                    (id_fuente, tabla_destino, archivo_original,
                     registros_leidos, registros_cargados, registros_error, estado, observaciones)
                VALUES (:idf, 'resultado_electoral_municipio', :arch, :leidos, :cargados, 0, 'exitoso',
                        'Nivel municipio, no mesa (script 63).')
            """), {"idf": id_fuente, "arch": archivo["path"], "leidos": len(procesadas), "cargados": cargadas})
        print(f"  insertadas (nuevas): {cargadas}")


if __name__ == "__main__":
    main()

"""
Carga electoral de Congreso 2018 (Senado + Camara) para el Valle del Cauca,
desde los datasets Socrata de la Registraduria en datos.gov.co (Senado
75f2-fe2s, Camara vkjr-c6fe) — Memoria Maestra v19. Cierra el hueco de
Congreso que la Memoria v18 daba por "requiere browser automation".

Descarga previa: scripts/descargar_congreso_2018_socrata.py ->
datos_raw/registraduria/resultados_electorales/2018_congreso/*.json
(513.792 filas Senado + 493.227 Camara... el conteo real de Senado en la
descarga fue el que reporte el log de descarga).

Diferencias vs el formato MMV (script 45):
  - Todo NOMBRES, sin codigos: el municipio viene como nmpio (nombre) y se
    resuelve a codigo divipole via divipole_municipio (verificado 42/42
    match exacto por nombre antes de descargar).
  - zz (zona) viene SIN cero a la izquierda ("1") -> zfill(2) para calzar
    con el formato id_puesto MMM-ZZ-PP del script 23.
  - Votos especiales identificados por el NOMBRE del candidato (VOTOS EN
    BLANCO / VOTOS NULOS / VOTOS NO MARCADOS).
  - partido puede venir vacio (en especiales); no hay codigo de partido, se
    deduplica directo por nombre.

Misma decision de circunscripcion que el script 45: ncircunscripcion
(NACIONAL/INDIGENAS/AFRODESCENDIENTES/...) no se modela — los resultados se
AGREGAN con SUM(votos) por llave en staging antes del insert, porque los
votos especiales existen por circunscripcion en la misma mesa.

Idempotente: dimensiones con ON CONFLICT; resultados via staging + INSERT
agregado ON CONFLICT (UNIQUE NULLS NOT DISTINCT de sql/10).
"""
from bigdata_common import ROOT  # noqa: E402
import csv
import io
import json
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE = (
    str(ROOT / "datos_raw/registraduria/resultados_electorales/2018_congreso")
)
ESPECIALES = {
    "VOTOS EN BLANCO": "blanco",
    "VOTOS NULOS": "nulo",
    "VOTOS NO MARCADOS": "no_marcada",
}
BATCH = 100_000

ARCHIVOS = [
    {
        "etiqueta": "senado_2018", "archivo": "senado_2018.json",
        "tipo_eleccion": "senado", "corporacion": "SENADO",
        "fuente": {
            "entidad": "Registraduría Nacional del Estado Civil",
            "nombre_dataset": "Resultados Electorales 2018 Senado de la República (mesa a mesa, Valle)",
            "url": "https://www.datos.gov.co/dataset/RESULTADOS-ELECTORALES-2018-SENADO-DE-LA-REPUBLICA/75f2-fe2s",
        },
    },
    {
        "etiqueta": "camara_2018", "archivo": "camara_2018.json",
        "tipo_eleccion": "camara", "corporacion": "CAMARA",
        "fuente": {
            "entidad": "Registraduría Nacional del Estado Civil",
            "nombre_dataset": "Resultados Electorales 2018 Cámara de Representantes (mesa a mesa, Valle)",
            "url": "https://www.datos.gov.co/dataset/RESULTADOS-ELECTORALES-2018-CAMARA-DE-REPRESENTANTES/vkjr-c6fe",
        },
    },
]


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


def cargar_mapa_municipios(conn):
    return {r[1]: r[0] for r in conn.execute(text(
        "SELECT cod_divipole_mun, nombre_municipio FROM divipole_municipio"
    ))}


def normalizar(r, mun_map):
    """Devuelve (id_puesto, numero_mesa, nombre_puesto, tipo_voto,
    nombre_candidato, nombre_partido, votos) o None si el municipio no cruza."""
    cod_mun = mun_map.get((r.get("nmpio") or "").strip())
    if cod_mun is None:
        return None
    zona = (r.get("zz") or "").strip().zfill(2)
    pto = (r.get("pp") or "").strip().zfill(2)
    id_puesto = f"{cod_mun}-{zona}-{pto}"
    try:
        numero_mesa = int(r.get("mesa"))
        votos = int(r.get("votos"))
    except (ValueError, TypeError):
        return None
    candidato = (r.get("candidato") or "").strip()
    tipo_voto = ESPECIALES.get(candidato.upper(), "candidato")
    partido = (r.get("partido") or "").strip()
    nombre_puesto = (r.get("npuesto") or "").strip()
    return id_puesto, numero_mesa, nombre_puesto, tipo_voto, candidato, partido, votos


def main():
    with engine.begin() as conn:
        mun_map = cargar_mapa_municipios(conn)

    for a in ARCHIVOS:
        print(f"\n=== {a['etiqueta']} ===")
        with open(f"{BASE}\\{a['archivo']}", encoding="utf-8") as f:
            registros = json.load(f)
        print(f"  filas leidas: {len(registros)}")

        # ---- pasada 1: dimensiones ----
        candidatos, partidos, puestos, mesas = set(), set(), {}, set()
        sin_cruce = 0
        for r in registros:
            n = normalizar(r, mun_map)
            if n is None:
                sin_cruce += 1
                continue
            id_puesto, numero_mesa, nombre_puesto, tipo_voto, candidato, partido, _ = n
            if tipo_voto == "candidato":
                if candidato:
                    candidatos.add(candidato)
                if partido:
                    partidos.add(partido)
            if len(nombre_puesto) > len(puestos.get(id_puesto, "")):
                puestos[id_puesto] = nombre_puesto
            mesas.add((id_puesto, numero_mesa))
        print(f"  candidatos: {len(candidatos)} | partidos: {len(partidos)} | puestos: {len(puestos)}"
              f" | mesas: {len(mesas)} | sin cruce: {sin_cruce}")

        with engine.begin() as conn:
            id_fuente = obtener_o_insertar_fuente(conn, a["fuente"])
            conn.execute(text("""
                INSERT INTO eleccion (anio, tipo_eleccion, ronda, corporacion, territorio, id_fuente)
                VALUES (2018, :tipo, NULL, :corp, 'Valle del Cauca', :idf)
                ON CONFLICT (anio, tipo_eleccion, ronda) DO NOTHING
            """), {"tipo": a["tipo_eleccion"], "corp": a["corporacion"], "idf": id_fuente})
            for nombre in sorted(partidos):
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
                    VALUES (:cz, :cm, :nz, :idf) ON CONFLICT (cod_zona) DO NOTHING
                """), {"cz": cod_zona, "cm": id_puesto.split("-")[0],
                       "nz": f"Zona {id_puesto.split('-')[1]}", "idf": id_fuente})
                conn.execute(text("""
                    INSERT INTO puesto_votacion (id_puesto, cod_zona, nombre_puesto)
                    VALUES (:ip, :cz, :np) ON CONFLICT (id_puesto) DO NOTHING
                """), {"ip": id_puesto, "cz": cod_zona, "np": nombre or None})
            for id_puesto, numero in sorted(mesas):
                conn.execute(text("""
                    INSERT INTO mesa_votacion (id_puesto, numero_mesa) VALUES (:ip, :nm)
                    ON CONFLICT (id_puesto, numero_mesa) DO NOTHING
                """), {"ip": id_puesto, "nm": numero})
        print("  dimensiones insertadas (ON CONFLICT).")

        # ---- pasada 2: resultados via staging agregado ----
        conn_raw = engine.raw_connection()
        try:
            cur = conn_raw.cursor()
            cur.execute("SELECT id_eleccion FROM eleccion WHERE anio=2018 AND tipo_eleccion=%s",
                        (a["tipo_eleccion"],))
            id_eleccion = cur.fetchone()[0]
            cur.execute("SELECT nombre_candidato, id_candidato FROM candidato")
            cand_map = {n: i for n, i in cur.fetchall()}
            cur.execute("SELECT nombre_partido, id_partido FROM partido")
            part_map = {n: i for n, i in cur.fetchall()}
            cur.execute("SELECT id_puesto, numero_mesa, id_mesa FROM mesa_votacion")
            mesa_map = {(p, n): i for p, n, i in cur.fetchall()}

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
            descartadas = 0

            def volcar():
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

            for r in registros:
                n = normalizar(r, mun_map)
                if n is None:
                    descartadas += 1
                    continue
                id_puesto, numero_mesa, _, tipo_voto, candidato, partido, votos = n
                id_mesa = mesa_map.get((id_puesto, numero_mesa))
                if id_mesa is None:
                    descartadas += 1
                    continue
                if tipo_voto == "candidato":
                    id_candidato = cand_map.get(candidato)
                    id_partido = part_map.get(partido)
                else:
                    id_candidato = None
                    id_partido = None
                writer.writerow([id_eleccion, id_puesto, id_mesa,
                                 "" if id_candidato is None else id_candidato,
                                 "" if id_partido is None else id_partido,
                                 tipo_voto, votos])
                en_buf += 1
                if en_buf >= BATCH:
                    volcar()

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
        finally:
            conn_raw.close()
        print(f"  RESULTADOS {a['etiqueta']}: leidas={len(registros)} insertadas={insertadas}"
              f" (agregadas por llave) descartadas={descartadas}")

        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO log_carga
                    (id_fuente, tabla_destino, archivo_original,
                     registros_leidos, registros_cargados, registros_error, estado, observaciones)
                VALUES (:idf, 'resultado_electoral', :arch, :leidos, :cargados, :errores, :estado,
                        'Socrata datos.gov.co mesa a mesa. Municipio resuelto por nombre via divipole_municipio. Circunscripciones agregadas por SUM (ver docstring).')
            """), {"idf": id_fuente, "arch": f"{BASE}\\{a['archivo']}", "leidos": len(registros),
                   "cargados": insertadas, "errores": descartadas,
                   "estado": "exitoso" if descartadas == 0 else "parcial"})


if __name__ == "__main__":
    main()

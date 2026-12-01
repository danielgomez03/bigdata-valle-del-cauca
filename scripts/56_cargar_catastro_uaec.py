"""
Primera carga de la base inmobiliaria/catastral (Memoria Maestra v20 -> v21).
Catastro alfanumerico de la UAEC del Valle del Cauca (gestor catastral
habilitado desde nov-2020 para 24 de los 42 municipios -- IGAC no interviene
aqui desde esa fecha, investigado y confirmado en v20). Fuente: Socrata
jwc8-hfx2, licencia CC BY-SA 4.0.

Descarga previa: scripts/descargar_catastro_uaec.py ->
datos_raw/uaec_catastro/predios_valle_2024.json (366.611 filas).

LIMITACIONES DE LA FUENTE (repetidas aqui, ver tambien sql/30): sin
geometria, sin avaluo catastral, solo 24/42 municipios, snapshot 2024 (no
serie temporal). NO resuelve el hueco de avaluo de la base inmobiliaria --
solo aporta predios (NPN, area, destinacion economica).

Volumen (366.611 filas) sigue el patron del proyecto para cargas grandes:
staging temporal + COPY FROM STDIN en vez de INSERT fila por fila (mismo
patron de resultado_electoral, script 24).

cod_municipio: el dato fuente NO trae el codigo DANE de 5 digitos directo --
codigo_dpto_mpio viene SIN el prefijo de departamento y sin ceros a la
izquierda (ej. Yumbo="892" -> "76892", Alcala="20" -> "76020"). Se
reconstruye como codigo_departamento.zfill(2) + codigo_dpto_mpio.zfill(3).
Verificado contra los primeros 5 digitos del NPN de la propia fuente (que SI
trae el codigo DANE completo): coincide exactamente en la muestra revisada.

id_externo = npn directo (verificado unico: 366.611 valores distintos =
366.611 filas, sin necesidad de hash) + UNIQUE(id_fuente, id_externo) para
que ON CONFLICT proteja una recarga.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import csv
import io
import json
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "datos_raw/uaec_catastro/predios_valle_2024.json")
BATCH = 50_000

FUENTE = {
    "entidad": "Gobernación del Valle del Cauca - UAEC (gestor catastral habilitado)",
    "nombre_dataset": "Información catastral - Gestor Catastral Departamento del Valle del Cauca",
    "url": "https://www.datos.gov.co/Vivienda-Ciudad-y-Territorio/Informaci-n-catastral-Gestor-Catastral-Departament/jwc8-hfx2",
    "licencia": "CC BY-SA 4.0",  # obligatorio por la licencia: atribuir a "Gobernación del Valle del Cauca"
    "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
    "frecuencia_actualizacion": "sin_definir",  # metadato de la fuente: abril-2024, no verificable como mensual
    "observaciones": (
        "Atribución requerida por CC BY-SA 4.0: 'Gobernación del Valle del Cauca' "
        "(https://creativecommons.org/licenses/by-sa/4.0/deed.es). "
        "Limitaciones: SIN geometría (alfanumérico, no cruza con capa_geografica), "
        "SIN avalúo catastral (no resuelve el hueco de avaluo_inmobiliario), "
        "cobertura SOLO 24/42 municipios (gestor UAEC; Cali y otros 17 municipios "
        "tienen gestor catastral propio, no incluidos), snapshot año 2024 (no serie "
        "temporal), actualización no verificable como mensual (metadato: abril-2024)."
    ),
}


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def a_num(v):
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def a_int(v):
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def main():
    with open(ARCHIVO, encoding="utf-8") as f:
        registros = json.load(f)
    print(f"Registros leidos: {len(registros)}")

    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = '76'"
        ))}
        id_fuente = obtener_o_insertar_fuente(conn)

    conn_raw = engine.raw_connection()
    try:
        cur = conn_raw.cursor()
        cur.execute("""
            CREATE TEMP TABLE staging_predio (
                cod_municipio VARCHAR(5), npn VARCHAR(30), destinacion_economica VARCHAR(60),
                area_terreno_m2 NUMERIC, area_construida_m2 NUMERIC, anio_dato INTEGER,
                id_externo VARCHAR(30)
            ) ON COMMIT PRESERVE ROWS
        """)
        conn_raw.commit()

        buf = io.StringIO()
        writer = csv.writer(buf)
        en_buf = 0
        total = 0
        sin_cruce = 0

        def volcar():
            nonlocal en_buf, buf, writer
            if not en_buf:
                return
            buf.seek(0)
            cur.copy_expert(
                "COPY staging_predio (cod_municipio,npn,destinacion_economica,area_terreno_m2,"
                "area_construida_m2,anio_dato,id_externo) FROM STDIN WITH (FORMAT csv, NULL '')", buf)
            conn_raw.commit()
            buf = io.StringIO()
            writer = csv.writer(buf)
            en_buf = 0

        for r in registros:
            total += 1
            cod_dpto = (r.get("codigo_departamento") or "").strip().zfill(2)
            cod_mpio_raw = (r.get("codigo_dpto_mpio") or "").strip().zfill(3)
            cod_municipio = cod_dpto + cod_mpio_raw
            if cod_municipio not in municipios_bd:
                sin_cruce += 1
                continue
            npn = (r.get("npn") or "").strip()
            if not npn:
                sin_cruce += 1
                continue
            writer.writerow([
                cod_municipio, npn, (r.get("destinacion_economica_id") or "").strip()[:60],
                a_num(r.get("area_terreno_digitada")), a_num(r.get("area_construida_digitada")),
                a_int(r.get("a_o")), npn,
            ])
            en_buf += 1
            if en_buf >= BATCH:
                volcar()
                print(f"    ... {total} procesados")

        volcar()
        cur.execute("""
            INSERT INTO predio_catastral
                (cod_municipio, npn, destinacion_economica, area_terreno_m2, area_construida_m2,
                 anio_dato, id_fuente, id_externo)
            SELECT cod_municipio, npn, destinacion_economica, area_terreno_m2, area_construida_m2,
                   anio_dato, %s, id_externo
            FROM staging_predio
            ON CONFLICT (id_fuente, id_externo) DO NOTHING
        """, (id_fuente,))
        insertados = cur.rowcount
        cur.execute("TRUNCATE staging_predio")
        conn_raw.commit()
    finally:
        conn_raw.close()

    print(f"Leidos: {total} | Insertados: {insertados} | Sin cruce a municipio/npn vacio: {sin_cruce}")

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original, registros_leidos, registros_cargados,
                 registros_error, estado, observaciones)
            VALUES (:idf, 'predio_catastral', :arch, :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "idf": id_fuente, "arch": ARCHIVO, "leidos": total, "cargados": insertados,
            "errores": sin_cruce, "estado": "exitoso" if sin_cruce == 0 else "parcial",
            "obs": "Solo 24/42 municipios (gestor UAEC). Sin geometría, sin avalúo catastral. Snapshot año 2024.",
        })


if __name__ == "__main__":
    main()

"""
Memoria Maestra v21 -> v22, Tarea 2 (empresarial). Carga del extracto
abierto de RUES/Confecamaras para las 7 camaras de comercio con
jurisdiccion en el Valle del Cauca -- ver
sql/34_empresa_rues_20260903.sql para el detalle completo de la fuente,
la limitacion real (camara_comercio no es municipio) y por que no se
reutilizo la tabla `empresa` (PK=nit, no soporta los duplicados reales de
numero_identificacion que trae el dato abierto).

Patron staging + COPY por el volumen (861.119 filas).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import csv
import io
import json
from datetime import date, datetime

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

RAW_DIR = str(ROOT / "datos_raw/rues_empresas")
CAMARAS = ["CALI", "BUGA", "TULUA", "CARTAGO", "PALMIRA", "SEVILLA", "BUENAVENTURA"]

FUENTE = {
    "entidad": "Confecámaras - Registro Único Empresarial y Social (RUES)",
    "nombre_dataset": "Personas Naturales, Personas Jurídicas y Entidades Sin Ánimo de Lucro",
    "url": "https://www.datos.gov.co/Comercio-Industria-y-Turismo/Personas-Naturales-Personas-Jur-dicas-y-Entidades-/c82u-588k",
    "licencia": "CC BY-SA 4.0",
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
    "frecuencia_actualizacion": "sin_definir",
    "observaciones": (
        "9.354.931 filas a nivel nacional; se cargo el subconjunto de las 7 camaras con "
        "jurisdiccion en el Valle del Cauca (CALI, BUGA, TULUA, CARTAGO, PALMIRA, SEVILLA, "
        "BUENAVENTURA). LIMITACION: no trae direccion ni municipio -- camara_comercio es la "
        "unica geografia disponible y una camara puede cubrir varios municipios (CC Cali: Cali, "
        "Jamundi, Yumbo, Dagua, La Cumbre, Vijes). No se fuerza cod_municipio. Incluye todos los "
        "estados de matricula (activa, cancelada, etc.), sin filtrar."
    ),
}


def a_fecha(v):
    if not v or len(str(v)) != 8:
        return None
    s = str(v)
    if s in ("99991231", "00000000"):
        return None
    try:
        return datetime.strptime(s, "%Y%m%d").date().isoformat()
    except ValueError:
        return None


def a_timestamp(v):
    if not v:
        return None
    try:
        return datetime.strptime(v[:19], "%Y/%m/%d %H:%M:%S").isoformat()
    except (ValueError, TypeError):
        return None


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


COLUMNAS = [
    "camara_comercio", "codigo_camara", "matricula", "razon_social",
    "clase_identificacion", "numero_identificacion", "cod_ciiu_actividad_principal",
    "tipo_sociedad", "organizacion_juridica", "categoria_matricula", "estado_matricula",
    "fecha_matricula", "fecha_cancelacion", "fecha_actualizacion_fuente",
    "id_fuente", "id_externo",
]


def filas_de(camara, id_fuente):
    path = f"{RAW_DIR}\\rues_{camara}.json"
    with open(path, encoding="utf-8") as f:
        datos = json.load(f)
    for r in datos:
        codigo_camara = (r.get("codigo_camara") or "").strip()
        matricula = (r.get("matricula") or "").strip()
        if not matricula:
            continue
        yield {
            "camara_comercio": r.get("camara_comercio"),
            "codigo_camara": codigo_camara or None,
            "matricula": matricula,
            "razon_social": (r.get("razon_social") or "")[:300] or None,
            "clase_identificacion": r.get("clase_identificacion"),
            "numero_identificacion": r.get("numero_identificacion"),
            "cod_ciiu_actividad_principal": r.get("cod_ciiu_act_econ_pri"),
            "tipo_sociedad": r.get("tipo_sociedad"),
            "organizacion_juridica": (r.get("organizacion_juridica") or "")[:200] or None,
            "categoria_matricula": r.get("categoria_matricula"),
            "estado_matricula": r.get("estado_matricula"),
            "fecha_matricula": a_fecha(r.get("fecha_matricula")),
            "fecha_cancelacion": a_fecha(r.get("fecha_cancelacion")),
            "fecha_actualizacion_fuente": a_timestamp(r.get("fecha_actualizacion")),
            "id_fuente": id_fuente,
            "id_externo": f"{codigo_camara}-{matricula}"[:30],
        }


def main():
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)

        conn.execute(text("""
            CREATE TEMP TABLE staging_empresa_rues (
                camara_comercio VARCHAR(60), codigo_camara VARCHAR(5), matricula VARCHAR(20),
                razon_social VARCHAR(300), clase_identificacion VARCHAR(60),
                numero_identificacion VARCHAR(20), cod_ciiu_actividad_principal VARCHAR(10),
                tipo_sociedad VARCHAR(80), organizacion_juridica VARCHAR(200),
                categoria_matricula VARCHAR(80), estado_matricula VARCHAR(80),
                fecha_matricula DATE, fecha_cancelacion DATE,
                fecha_actualizacion_fuente TIMESTAMP, id_fuente INTEGER, id_externo VARCHAR(30)
            ) ON COMMIT PRESERVE ROWS
        """))

        total_leidas = 0
        raw_conn = conn.connection
        cur = raw_conn.cursor()
        for camara in CAMARAS:
            print(f"--- {camara} ---")
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=COLUMNAS)
            n = 0
            for fila in filas_de(camara, id_fuente):
                writer.writerow(fila)
                n += 1
            buf.seek(0)
            cur.copy_expert(
                f"COPY staging_empresa_rues ({','.join(COLUMNAS)}) FROM STDIN WITH (FORMAT csv, NULL '')",
                buf,
            )
            total_leidas += n
            print(f"  {n} filas -> staging")

        res = conn.execute(text("""
            INSERT INTO empresa_rues
                (camara_comercio, codigo_camara, matricula, razon_social, clase_identificacion,
                 numero_identificacion, cod_ciiu_actividad_principal, tipo_sociedad,
                 organizacion_juridica, categoria_matricula, estado_matricula, fecha_matricula,
                 fecha_cancelacion, fecha_actualizacion_fuente, id_fuente, id_externo)
            SELECT camara_comercio, codigo_camara, matricula, razon_social, clase_identificacion,
                   numero_identificacion, cod_ciiu_actividad_principal, tipo_sociedad,
                   organizacion_juridica, categoria_matricula, estado_matricula, fecha_matricula,
                   fecha_cancelacion, fecha_actualizacion_fuente, id_fuente, id_externo
            FROM staging_empresa_rues
            ON CONFLICT (id_fuente, id_externo) DO NOTHING
        """))
        cargados = res.rowcount

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'empresa_rues', '7 camaras (CALI, BUGA, TULUA, CARTAGO, PALMIRA, SEVILLA, BUENAVENTURA)',
                 :leidos, :cargados, 0, 'exitoso', 'camara_comercio no es municipio -- ver fuente_dato.observaciones')
        """), {"id_fuente": id_fuente, "leidos": total_leidas, "cargados": cargados})

        conn.execute(text("TRUNCATE staging_empresa_rues"))

    print(f"\nTotal leidas: {total_leidas} | Insertadas (nuevas): {cargados}")


if __name__ == "__main__":
    main()

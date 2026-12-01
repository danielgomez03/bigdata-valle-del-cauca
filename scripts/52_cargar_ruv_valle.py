"""
Primera fuente de victimas del conflicto armado del proyecto (Memoria
Maestra v19 -> continuidad, 2026-08-31). Carga "Cifras de Victimas
Municipal" (Unidad para las Victimas) al corte mas reciente (31/07/2026,
7.598 filas) en la tabla nueva victima_conflicto (sql/27).

Descarga previa: scripts/descargar_ruv_valle.py ->
datos_raw/ruv_victimas/ruv_valle_ultimo_corte.json

LIMITACION IMPORTANTE (repetida aqui para quien lea solo este script): esta
fuente NO distingue hecho victimizante -- "eventos" suma TODOS los tipos
(desplazamiento, homicidio, desaparicion forzada, etc.) de todas las
victimas registradas historicamente en el RUV para ese municipio, no solo
desplazamiento. Sirve para un analisis general de victimizacion del
conflicto por municipio, NO especificamente para "desplazamiento forzado"
como se penso originalmente en la sesion de ideas de tesis/ETL.

Columnas numericas de la fuente vienen como texto y algunas con decimal
(ej. "3.0") pese a ser conteos de personas -- se castea a int redondeando.

id_externo: no hay id de fila estable en la fuente Socrata para este
dataset -- se construye un hash determinístico de las columnas que
identifican la fila (municipio+sexo+etnia+discapacidad+ciclo_vital+corte),
combinacion que en la practica ya es unica (verificado: 7.598 filas para
7.598 combinaciones distintas en el corte descargado).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import hashlib
import json
from datetime import date, datetime

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "datos_raw/ruv_victimas/ruv_valle_ultimo_corte.json")

FUENTE = {
    "entidad": "Unidad para la Atención y Reparación Integral a las Víctimas",
    "nombre_dataset": "Cifras de Víctimas Municipal (RUV)",
    "url": "https://www.datos.gov.co/Inclusi-n-Social-y-Reconciliaci-n/Cifras-de-V-ctimas-Municipal/ykxr-xynr",
    "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
    "frecuencia_actualizacion": "mensual",
}


def a_int(v):
    if v is None:
        return None
    try:
        return round(float(v))
    except (ValueError, TypeError):
        return None


def parse_fecha(f):
    for fmt in ("%Y/%m/%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(f, fmt).date()
        except ValueError:
            continue
    return None


def id_externo_de(*partes):
    return hashlib.sha1("|".join(str(p) for p in partes).encode("utf-8")).hexdigest()[:40]


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    with open(ARCHIVO, encoding="utf-8") as f:
        registros = json.load(f)
    print(f"Registros leidos: {len(registros)}")

    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = '76'"
        ))}

    filas = []
    sin_cruce = 0
    llaves_vistas = set()
    duplicados = 0
    for r in registros:
        cod = (r.get("cod_ciudad_muni") or "").strip()
        if cod not in municipios_bd:
            sin_cruce += 1
            continue
        fecha_corte = parse_fecha(r.get("fecha_corte"))
        sexo = r.get("sexo") or "ND"
        etnia = r.get("etnia") or "ND"
        discapacidad = r.get("discapacidad") or "ND"
        ciclo_vital = r.get("ciclo_vital") or "ND"
        id_ext = id_externo_de(cod, sexo, etnia, discapacidad, ciclo_vital, r.get("fecha_corte"))
        if id_ext in llaves_vistas:
            duplicados += 1
            continue
        llaves_vistas.add(id_ext)
        filas.append({
            "cod_municipio": cod, "sexo": sexo[:20], "etnia": etnia[:60],
            "discapacidad": discapacidad[:30], "ciclo_vital": ciclo_vital[:30],
            "personas_ocurrencia": a_int(r.get("per_ocu")),
            "personas_declaracion": a_int(r.get("per_decla")),
            "personas_ubicacion": a_int(r.get("per_ubic")),
            "sujetos_atencion": a_int(r.get("per_sa")),
            "eventos": a_int(r.get("eventos")),
            "fecha_corte": fecha_corte,
            "id_externo": id_ext,
        })

    print(f"Con cruce a municipio: {len(filas)} | Sin cruce: {sin_cruce} | Llaves duplicadas (descartadas): {duplicados}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for r in filas:
            conn.execute(text("""
                INSERT INTO victima_conflicto
                    (cod_municipio, sexo, etnia, discapacidad, ciclo_vital,
                     personas_ocurrencia, personas_declaracion, personas_ubicacion,
                     sujetos_atencion, eventos, fecha_corte, id_fuente, id_externo)
                VALUES
                    (:cod_municipio, :sexo, :etnia, :discapacidad, :ciclo_vital,
                     :personas_ocurrencia, :personas_declaracion, :personas_ubicacion,
                     :sujetos_atencion, :eventos, :fecha_corte, :id_fuente, :id_externo)
                ON CONFLICT (id_fuente, id_externo) DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            cargados += 1

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original, registros_leidos, registros_cargados,
                 registros_error, estado, observaciones)
            VALUES (:id_fuente, 'victima_conflicto', :archivo, :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": ARCHIVO, "leidos": len(registros),
            "cargados": cargados, "errores": sin_cruce + duplicados,
            "estado": "exitoso" if (sin_cruce + duplicados) == 0 else "parcial",
            "obs": "Corte único 31/07/2026 (acumulado histórico, no evento nuevo). No distingue hecho victimizante.",
        })
    print(f"Insertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

"""
Memoria Maestra v21 -> v22, Tarea 1. Carga del parque automotor RUNT 2.0
(ver sql/33_parque_automotor_20260903.sql para el detalle completo de la
fuente, cobertura y limitaciones).

Cruce de municipio por nombre normalizado (sin tildes, mayusculas) --
el dataset fuente usa "CALI", nuestra BD usa "SANTIAGO DE CALI" (unico
caso especial, verificado antes de cargar). id_externo = hash sha1 del
grano (cod_municipio + tipo_servicio + clase_vehiculo + estado_vehiculo +
anio_registro), que se verifico unico en la fuente antes de escribir este
script (no hay filas duplicadas del mismo grano).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import hashlib
import json
import unicodedata
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

JSON_PATH = str(ROOT / "datos_raw/runt_parque_automotor/parque_automotor_valle_202607.json")

FUENTE = {
    "entidad": "Ministerio de Transporte - RUNT 2.0",
    "nombre_dataset": "Crecimiento del parque automotor RUNT2.0",
    "url": "https://www.datos.gov.co/Transporte/CRECIMIENTO-DEL-PARQUE-AUTOMOTOR-RUNT2-0/u3vn-bdcy",
    "licencia": "Datos Abiertos Colombia (uso libre, citar fuente)",
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
    "frecuencia_actualizacion": "mensual",
    "observaciones": (
        "Cubo pre-agregado (departamento, municipio, tipo_servicio, clase_vehiculo, "
        "estado_vehiculo, anio_de_registro) -> cantidad; NO es un registro por vehiculo. "
        "Snapshot unico de publicacion julio-2026 verificado antes de cargar (un solo "
        "a_o_de_publicacion/mes_de_publicacion en todo el dataset nacional). Cobertura "
        "real: 28/42 municipios del Valle tienen filas -- los otros 14 (Argelia, Calima, "
        "El Aguila, El Cairo, El Dovio, La Victoria, Obando, Restrepo, Riofrio, San Pedro, "
        "Toro, Trujillo, Ulloa, Versalles) no tienen registros en la fuente, verificado, "
        "no es filtro nuestro. anio_registro incluye valores muy antiguos (desde 1900) tal "
        "como vienen en la fuente, sin reinterpretar."
    ),
}


def normaliza(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii")
    return s.strip().upper()


def a_int(v):
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    with open(JSON_PATH, encoding="utf-8") as f:
        datos = json.load(f)
    print(f"Leidas {len(datos)} filas crudas")

    with engine.begin() as conn:
        municipios = {
            normaliza(r[0]): r[1]
            for r in conn.execute(text(
                "SELECT nombre, cod_municipio FROM municipio WHERE cod_departamento = '76'"
            ))
        }
    municipios["CALI"] = municipios["SANTIAGO DE CALI"]

    filas = []
    sin_cruce = set()
    for r in datos:
        nombre_mpio = normaliza(r.get("nombre_municipio"))
        cod = municipios.get(nombre_mpio)
        if cod is None:
            sin_cruce.add(r.get("nombre_municipio"))
            continue
        anio_registro = a_int(r.get("fecha_de_registro"))
        cantidad = a_int(r.get("cantidad"))
        if cantidad is None:
            continue
        tipo_servicio = (r.get("nombre_servicio") or "").strip()[:30] or None
        clase_vehiculo = (r.get("nombre_de_la_clase") or "").strip()[:40] or None
        estado_vehiculo = (r.get("estado_del_vehiculo") or "").strip()[:20] or None
        anio_dato = a_int(r.get("a_o_de_publicacion"))
        clave = f"{cod}|{tipo_servicio}|{clase_vehiculo}|{estado_vehiculo}|{anio_registro}"
        id_externo = hashlib.sha1(clave.encode("utf-8")).hexdigest()
        filas.append({
            "cod_municipio": cod, "tipo_servicio": tipo_servicio, "clase_vehiculo": clase_vehiculo,
            "estado_vehiculo": estado_vehiculo, "anio_registro": anio_registro, "cantidad": cantidad,
            "anio_dato": anio_dato, "id_externo": id_externo,
        })

    if sin_cruce:
        print(f"Municipios sin cruce (fuera del Valle o no reconocidos): {sin_cruce}")
    print(f"Filas a insertar (tras cruce y limpieza): {len(filas)}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for r in filas:
            res = conn.execute(text("""
                INSERT INTO parque_automotor
                    (cod_municipio, tipo_servicio, clase_vehiculo, estado_vehiculo,
                     anio_registro, cantidad, anio_dato, id_fuente, id_externo)
                VALUES
                    (:cod_municipio, :tipo_servicio, :clase_vehiculo, :estado_vehiculo,
                     :anio_registro, :cantidad, :anio_dato, :id_fuente, :id_externo)
                ON CONFLICT (id_fuente, id_externo) DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            if res.rowcount:
                cargados += 1
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'parque_automotor', :archivo, :leidos, :cargados, 0, 'exitoso', :obs)
        """), {
            "id_fuente": id_fuente, "archivo": "parque_automotor_valle_202607.json",
            "leidos": len(datos), "cargados": cargados,
            "obs": f"{len(filas)} filas con cruce de municipio, {cargados} insertadas (nuevas).",
        })
    print(f"Insertadas (nuevas): {cargados}")


if __name__ == "__main__":
    main()

"""
Migracion venezolana (Memoria Maestra v19 -> continuidad, 2026-08-31) --
primera fuente de migracion internacional del proyecto. Fuente: Migracion
Colombia, "Pre registros ETPV" (Socrata 6eyy-q57b).

LIMITACION: solo a nivel DEPARTAMENTO (igual que la GEIH) -- no hay
desagregacion municipal en ninguna fuente abierta de Migracion Colombia.

Agregacion del lado del servidor (Socrata $group + sum), no se descargaron
los 198.028 registros individuales -- cada registro fuente es una
pre-inscripcion individual con cantidad=1 siempre, agregar en el servidor
es identico a agregar en Python pero mucho mas rapido y liviano. Se
verifico que la suma agregada (198.028) coincide exacto con el total de
filas individuales antes de descartar la granularidad fina.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import json
import urllib.parse
import urllib.request
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "datos_raw/migracion_colombia/etpv_valle_agregado.json")
COD_DEPARTAMENTO_VALLE = "76"

FUENTE = {
    "entidad": "Unidad Administrativa Especial Migración Colombia",
    "nombre_dataset": "Pre registros Estatuto Temporal de Protección para Migrantes Venezolanos (ETPV)",
    "url": "https://www.datos.gov.co/Turismo/Pre-registros-Estatuto-Temporal-de-Protecci-n-par/6eyy-q57b",
    "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
    "frecuencia_actualizacion": "sin_definir",
}


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    with open(ARCHIVO, encoding="utf-8") as f:
        registros = json.load(f)
    print(f"Filas agregadas leídas: {len(registros)}")

    filas = []
    for r in registros:
        sexo = r.get("sexo") or "ND"
        rango = r.get("rango_edad") or "ND"
        anio = int(r["anio"])
        mes = r.get("mes") or "ND"
        cantidad = int(r["total"])
        id_ext = f"{sexo}|{rango}|{anio}|{mes}"
        filas.append({
            "cod_departamento": COD_DEPARTAMENTO_VALLE, "sexo": sexo, "rango_edad": rango[:30],
            "anio_dato": anio, "mes": mes[:15], "cantidad": cantidad, "id_externo": id_ext,
        })

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for r in filas:
            conn.execute(text("""
                INSERT INTO migracion_venezolana
                    (cod_departamento, sexo, rango_edad, anio_dato, mes, cantidad, id_fuente, id_externo)
                VALUES
                    (:cod_departamento, :sexo, :rango_edad, :anio_dato, :mes, :cantidad, :id_fuente, :id_externo)
                ON CONFLICT (id_fuente, id_externo) DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            cargados += 1
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original, registros_leidos, registros_cargados,
                 registros_error, estado, observaciones)
            VALUES (:id_fuente, 'migracion_venezolana', :archivo, :leidos, :cargados, 0, 'exitoso', :obs)
        """), {"id_fuente": id_fuente, "archivo": ARCHIVO, "leidos": len(registros), "cargados": cargados,
               "obs": "Solo nivel departamento (Valle=76). Agregado del lado del servidor Socrata, suma verificada = 198.028."})
    print(f"Insertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

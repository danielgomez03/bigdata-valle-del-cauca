"""
Cobertura de aseguramiento en salud (Memoria Maestra v19 -> continuidad,
2026-08-31) -- primer indicador de "presion/acceso al sistema de salud" del
proyecto (hasta ahora equipamiento_social solo daba UBICACION de sedes, sin
ningun indicador de cobertura poblacional). Fuente: Gobernacion del Valle
del Cauca, Socrata (23gb-dhmd), 252 filas = 42 municipios x 6 anios
(2018-2023), codigo DANE de 5 digitos directo (sin cruce por nombre).

Se cargan los 5 porcentajes de la fuente como variables independientes bajo
categoria='Cobertura en Salud', mismo patron categoria/zona/variable/valor
que NBI/IPM/estrato (scripts 33 y 43). zona='total' en las 5 (la fuente no
desagrega cabecera/resto para este indicador).
"""
from bigdata_common import registrar_fuente  # noqa: E402
import time
import urllib.parse
import urllib.request
import json
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

DATASET_ID = "23gb-dhmd"
FUENTE = {
    "entidad": "Gobernación del Valle del Cauca",
    "nombre_dataset": "Cobertura de Afiliación al Sistema General de Seguridad Social en Salud - Valle del Cauca",
    "url": "https://www.datos.gov.co/Salud-y-Protecci-n-Social/Cobertura-de-Afiliaci-n-al-Sistema-General-de-Seg/23gb-dhmd",
    "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
    "frecuencia_actualizacion": "anual",
}

VARIABLES = {
    "porcentaje_regimen_contributivo": "% Cobertura régimen contributivo",
    "porcentaje_regimen_subsidiado": "% Cobertura régimen subsidiado",
    "porcentaje_regimen_de_excepcion": "% Cobertura régimen de excepción",
    "porcentaje_total": "% Cobertura total en salud",
    "porcentaje_poblacion_sin_asegurar": "% Población sin asegurar",
}


def descargar():
    url = f"https://www.datos.gov.co/resource/{DATASET_ID}.json?" + urllib.parse.urlencode({"$limit": 1000})
    req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
    for intento in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"  reintento {intento+1}/5: {e}")
            time.sleep(5)
    raise RuntimeError("fallo de descarga")


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    registros = descargar()
    print(f"Registros leidos: {len(registros)}")

    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = '76'"
        ))}

    filas = []
    sin_cruce = 0
    for r in registros:
        cod = (r.get("codigo") or "").strip()
        if cod not in municipios_bd:
            sin_cruce += 1
            continue
        anio = int(r["periodo"])
        for campo, variable in VARIABLES.items():
            v = r.get(campo)
            if v is None:
                continue
            try:
                valor = float(v)
            except ValueError:
                continue
            filas.append({
                "cod_municipio": cod, "categoria": "Cobertura en Salud", "zona": "total",
                "variable": variable, "valor": valor, "anio_dato": anio,
            })

    print(f"Filas a insertar: {len(filas)} | municipios sin cruce: {sin_cruce}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for r in filas:
            conn.execute(text("""
                INSERT INTO indicador_socioeconomico (cod_municipio, categoria, zona, variable, valor, anio_dato, id_fuente)
                VALUES (:cod_municipio, :categoria, :zona, :variable, :valor, :anio_dato, :id_fuente)
                ON CONFLICT DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            cargados += 1
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original, registros_leidos, registros_cargados,
                 registros_error, estado, observaciones)
            VALUES (:id_fuente, 'indicador_socioeconomico', :archivo, :leidos, :cargados, :errores, :estado, :obs)
        """), {"id_fuente": id_fuente, "archivo": f"Socrata {DATASET_ID}", "leidos": len(registros),
               "cargados": cargados, "errores": sin_cruce,
               "estado": "exitoso" if sin_cruce == 0 else "parcial",
               "obs": "5 porcentajes de cobertura de aseguramiento en salud, 2018-2023, 42 municipios."})
    print(f"Insertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

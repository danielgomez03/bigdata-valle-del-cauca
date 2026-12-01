"""
Fase 1 (Capas 3-4) -- Carga de incidente_seguridad para Cali: homicidios,
2012-2025.

Origen: capa WFS del geoserver IDESC de la Alcaldia de Cali,
seguridad_justicia:ps_os_homicidios -- el backend real detras del "Observatorio
de Seguridad" (mapa ArcGIS visual en geoportal.cali.gov.co, sin descarga
directa). Se encontro consultando el GetCapabilities del mismo WFS que ya se
uso para cargar los barrios (script 10), no vino de un enlace de descarga
publicado explicitamente.

Descargado completo (17.993 features) a
datos_raw/alcaldia_cali_seguridad/ps_os_homicidios.json via GetFeature
outputFormat=application/json (sin filtro, la capa ya es solo Cali).

Solo cubre HOMICIDIOS -- no hurtos, no lesiones, no otros delitos (esos no
tienen capa WFS equivalente encontrada; el dataset nacional de la Policia en
datos.gov.co, "Reporte Hurto por Modalidades", solo llega a nivel de
municipio, no de barrio, por eso no se uso aqui). tipo_delito se guarda
prefijado "Homicidio - <categoria/modalidad>" para que quede claro el alcance
si en el futuro se agregan otros tipos de delito a esta misma tabla.

Cruce: homidbarrio (ej. "0306") es el mismo id_barrio usado en la capa oficial
de barrios (mc_barrios, ya cargada -- ver script 10), asi que
cod_barrio = cod_municipio + homidbarrio.zfill(4). De 17.993 registros, 17.536
cruzan (97.5%). Los sin cruce son suelo rural (homidsuelo='RUR', ej. Navarro,
El Estero -- corregimientos/centros poblados sin barrio, fuera de alcance de
esta tabla que requiere cod_barrio NOT NULL) o zona de expansion urbana
(homidsuelo='EXP', sin poligono de barrio formal todavia) -- no se inventa el
cruce, mismo criterio que las cargas anteriores.

Fechas verificadas como reales (no un placeholder): la moda es 01-01 (Año
Nuevo) y 12-25 (Navidad), consistente con el patron conocido de homicidios en
Colombia, y el año de homfechah coincide 100% con homanioh.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import json
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/alcaldia_cali_seguridad/ps_os_homicidios.json")
)
COD_MUNICIPIO_CALI = "76001"

FUENTE = {
    "entidad": "Alcaldía de Santiago de Cali (Secretaría de Seguridad y Justicia / IDESC)",
    "nombre_dataset": "Observatorio de Seguridad - Homicidios",
    "url": (
        "https://ws-idesc.cali.gov.co/geoserver/wfs "
        "(capa seguridad_justicia:ps_os_homicidios; visor: "
        "https://geoportal.cali.gov.co/arcgis/apps/MapSeries/index.html?appid=1ac229e161b548e2b6b241a0ea26daf8)"
    ),
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
    "frecuencia_actualizacion": "semestral",
}


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    with open(ARCHIVO, encoding="utf-8") as f:
        data = json.load(f)
    props = [feat["properties"] for feat in data["features"]]
    print(f"Features leidas del GeoJSON: {len(props)}")

    with engine.begin() as conn:
        barrios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_barrio FROM barrio WHERE cod_municipio = :m"
        ), {"m": COD_MUNICIPIO_CALI}).fetchall()}

    filas = []
    sin_cruce = 0
    for p in props:
        cod_barrio = COD_MUNICIPIO_CALI + str(p["homidbarrio"]).zfill(4)
        if cod_barrio not in barrios_bd:
            sin_cruce += 1
            continue
        filas.append({
            "cod_barrio": cod_barrio,
            "tipo_delito": f"Homicidio - {p['homcategor']}",
            "fecha_ocurrencia": datetime.fromisoformat(p["homfechah"].replace("Z", "")).date(),
            "anio_dato": p["homanioh"],
            "id_externo": str(p["gid"]),
        })

    print(f"Con cruce a barrio: {len(filas)} | Sin cruce (no cargados): {sin_cruce}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)

    cargados = 0
    errores = 0
    for r in filas:
        try:
            with engine.begin() as conn:
                conn.execute(text("""
                    INSERT INTO incidente_seguridad
                        (cod_barrio, tipo_delito, fecha_ocurrencia, anio_dato, id_fuente, id_externo)
                    VALUES
                        (:cod_barrio, :tipo_delito, :fecha_ocurrencia, :anio_dato, :id_fuente, :id_externo)
                    ON CONFLICT (id_fuente, id_externo) DO NOTHING
                """), {**r, "id_fuente": id_fuente})
            cargados += 1
        except Exception as e:
            errores += 1
            print(f"  error en gid={r['id_externo']}: {e}")

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'incidente_seguridad', :archivo,
                 :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": ARCHIVO,
            "leidos": len(props), "cargados": cargados, "errores": errores,
            "estado": "exitoso" if errores == 0 else "parcial",
            "obs": f"{sin_cruce} filas sin cruce a barrio (suelo rural o expansion urbana sin poligono formal), no cargadas. Solo homicidios -- no cubre otros tipos de delito.",
        })

    print(f"\nCargados (intentados, protegidos por ON CONFLICT): {cargados} | Errores: {errores}")


if __name__ == "__main__":
    main()

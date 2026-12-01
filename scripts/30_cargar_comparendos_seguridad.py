"""
Fase A del plan (Memoria Maestra v16 S4) -- Carga de incidente_seguridad para
Cali: comparendos (Codigo Nacional de Policia), 2022-2026.

Origen: capa WFS del geoserver IDESC, seguridad_justicia:ps_os_comparendos --
mismo geoservidor y mismo patron de cruce que homicidios (script 20), esta vez
con 673.772 features (confirmado con GetFeature&count=1 el 2026-07-15).
Paginada en la descarga (scripts/descargar_comparendos_idesc.py) porque el
layer no tiene PK definida en GeoServer y requiere sortBy=gid explicito para
poder usar startIndex.

A diferencia de homicidios (17.993 filas, cargadas fila por fila con
transaccion independiente cada una), este volumen usa el patron de staging +
INSERT masivo de script 29 (una sola conexion de principio a fin -- ver el bug
de TEMP TABLE + engine.begin() repetido documentado ahi, corregido aqui desde
el principio).

Cruce a barrio: comidbarver (ej. "1210") es el mismo id_barrio usado en la
capa oficial de barrios (mc_barrios, script 10), igual que homidbarrio en
homicidios -- cod_barrio = cod_municipio + comidbarver.zfill(4).

tipo_delito = "Comparendo - <comartic>" (articulo del Codigo de Policia
infringido, ej. "Art. 27 - Comportamientos que ponen en riesgo la vida e
integridad") -- prefijado igual que homicidios para que quede claro el
alcance si se agregan mas tipos de incidente a esta tabla despues.

Mejora sobre el patron de homicidios: geom se puebla EN LA CARGA INICIAL, no
retroactivamente en un script aparte (script 25) -- la capa trae comlatitud/
comlongit ya en grados decimales WGS84 (coordenadas reales de Cali, ~3.4N
-76.5W), no hace falta reproyectar desde el CRS nativo del WFS como si tocaba
con homicidios (EPSG:6249).

Proteccion de duplicados: id_externo (gid) + UNIQUE(id_fuente, id_externo),
ya existe en el esquema desde sql/07_id_externo_incidente_seguridad_20260708.sql
(reutilizado, no hace falta migracion nueva).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import json
from datetime import date, datetime

import pandas as pd
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/alcaldia_cali_seguridad/ps_os_comparendos.json")
)
COD_MUNICIPIO_CALI = "76001"
CHUNKSIZE = 100_000

FUENTE = {
    "entidad": "Alcaldía de Santiago de Cali (Secretaría de Seguridad y Justicia / IDESC)",
    "nombre_dataset": "Observatorio de Seguridad - Comparendos",
    "url": (
        "https://ws-idesc.cali.gov.co/geoserver/wfs "
        "(capa seguridad_justicia:ps_os_comparendos)"
    ),
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
    "frecuencia_actualizacion": "semestral",
}


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def parse_fecha(raw):
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "")).date()
    except Exception:
        return None


def main():
    print("[1/4] Leyendo JSON...")
    with open(ARCHIVO, encoding="utf-8") as f:
        data = json.load(f)
    props = [feat["properties"] for feat in data["features"]]
    print(f"  Features leidas: {len(props)}")

    with engine.connect() as conn:
        barrios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_barrio FROM barrio WHERE cod_municipio = :m"
        ), {"m": COD_MUNICIPIO_CALI}).fetchall()}
        id_fuente = obtener_o_insertar_fuente(conn)
        conn.commit()

    print("[2/4] Preparando filas...")
    filas = []
    sin_cruce = 0
    sin_coord = 0
    for p in props:
        cod_barrio = COD_MUNICIPIO_CALI + str(p["comidbarver"]).zfill(4)
        if cod_barrio not in barrios_bd:
            sin_cruce += 1
            continue
        lat, lon = p.get("comlatitud"), p.get("comlongit")
        if lat is None or lon is None:
            sin_coord += 1
        filas.append({
            "cod_barrio": cod_barrio,
            "tipo_delito": f"Comparendo - {p.get('comartic') or 'Sin articulo'}"[:100],
            "fecha_ocurrencia": parse_fecha(p.get("comfecha")),
            "anio_dato": p.get("comanio"),
            "id_externo": str(p["gid"]),
            "lat": lat,
            "lon": lon,
        })
    print(f"  Con cruce a barrio: {len(filas)} | Sin cruce (no cargados): {sin_cruce} | Sin coordenada: {sin_coord}")

    print("[3/4] Cargando via staging + INSERT masivo...")
    conn = engine.connect()
    conn.execute(text("DROP TABLE IF EXISTS stg_comparendo"))
    conn.execute(text("""
        CREATE TEMP TABLE stg_comparendo (
            cod_barrio VARCHAR(30), tipo_delito VARCHAR(100), fecha_ocurrencia DATE,
            anio_dato INTEGER, id_externo VARCHAR(50), lat DOUBLE PRECISION, lon DOUBLE PRECISION
        )
    """))
    conn.commit()

    total = 0
    for i in range(0, len(filas), CHUNKSIZE):
        chunk = filas[i:i + CHUNKSIZE]
        df = pd.DataFrame(chunk)
        df.to_sql("stg_comparendo", conn, if_exists="append", index=False, method="multi", chunksize=10_000)
        conn.commit()
        total += len(chunk)
        print(f"  staged {total} comparendos...")

    result = conn.execute(text("""
        INSERT INTO incidente_seguridad
            (cod_barrio, tipo_delito, fecha_ocurrencia, anio_dato, id_fuente, id_externo, geom)
        SELECT cod_barrio, tipo_delito, fecha_ocurrencia, anio_dato, :id_fuente, id_externo,
               CASE WHEN lat IS NOT NULL AND lon IS NOT NULL
                    THEN ST_SetSRID(ST_MakePoint(lon, lat), 4326) END
        FROM stg_comparendo
        ON CONFLICT (id_fuente, id_externo) DO NOTHING
    """), {"id_fuente": id_fuente})
    cargados = result.rowcount
    conn.commit()

    conn.execute(text("DROP TABLE IF EXISTS stg_comparendo"))
    conn.commit()
    conn.close()

    print("\n[4/4] Registrando log_carga...")
    with engine.begin() as c2:
        c2.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'incidente_seguridad', :archivo,
                 :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": ARCHIVO,
            "leidos": len(props), "cargados": cargados, "errores": sin_cruce,
            "estado": "exitoso" if sin_cruce == 0 else "parcial",
            "obs": f"{sin_cruce} filas sin cruce a barrio (suelo rural/expansion urbana sin poligono), no cargadas. "
                   f"{sin_coord} sin coordenada (geom NULL). Solo comparendos -- no cubre otros tipos de delito.",
        })

    print(f"\nLeidos: {len(props)} | Insertados: {cargados} | Sin cruce: {sin_cruce} | Sin coordenada: {sin_coord}")


if __name__ == "__main__":
    main()

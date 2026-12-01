"""
Fase 1 (Capas 3-4) -- Carga de equipamiento_social para Cali: educacion,
bibliotecas e infraestructura cultural.

Origen: 3 capas WFS del geoservidor IDESC de la Alcaldia de Cali
(https://ws-idesc.cali.gov.co/geoserver/wfs), encontradas en el mismo
GetCapabilities que ya se uso para incidente_seguridad (script 20):
  - educacion:esf_establecimiento_educativo (356 sedes educativas)
  - cultura:pbic_inc_bibliotecas (63 bibliotecas)
  - cultura:pbic_inc_infraestructura_cultural_general (76 museos/teatros/etc.)
Descargadas completas a datos_raw/alcaldia_cali_equipamiento/.

Se dejaron FUERA de esta carga otras 3 capas candidatas del mismo geoservidor
por no traer un codigo de barrio directo (a diferencia de las de arriba, que
si lo traen igual que mc_barrios): salud:ads_ips_servicios (solo nombre de
barrio en texto libre, 10.249 filas a nivel de servicio, no de sede),
deporte_recreacion:escenarios_deportivos (sin ningun campo de
comuna/barrio) y bienestar_social:oapi_usaii_icbf (solo "comuna" en texto,
con valores incluso invalidos como "Comuna 64"). Cargarlas requeriria cruce
espacial (ST_Within contra los poligonos de barrio ya en capa_geografica),
tecnica distinta a la de cruce por codigo que se uso aqui -- queda pendiente
para una carga futura si se decide hacer ese trabajo.

Cruce: mismo patron que homicidios (script 20) -- cada capa trae su propio
codigo de barrio/vereda (eeidbarver, idbarbib, icgidbarrio) en el mismo
esquema que id_barrio de mc_barrios, asi que
cod_barrio = cod_municipio + codigo.zfill(4). Los sin cruce son
corregimientos rurales (Pance, Hormiguero, Navarro, La Buitrera, Felidia,
etc. -- cabeceras de corregimiento, no barrios) y sectores de Comuna 22 sin
poligono formal todavia -- mismo hueco ya documentado en scripts 19 y 20, no
se inventa el cruce:
  - educacion: 303/356 (85.1%)
  - bibliotecas: 46/63 (73.0%)
  - infraestructura cultural: 72/76 (94.7%)

anio_dato: educacion trae eefecact (fecha de actualizacion real del dato,
2023) y se usa tal cual. Bibliotecas trae annobib, pero es el AÑO DE
FUNDACION de la biblioteca (rango 1910-2019), no una fecha de actualizacion
del dato -- usarlo como anio_dato seria enga�oso (parecería que el dato es
de esa fecha). Por eso bibliotecas e infraestructura cultural (que no trae
ningun campo de fecha) quedan con anio_dato = a�o de la descarga (snapshot
del inventario vigente, no un a�o censal).

tipo: 'Educación' y 'Biblioteca' fijos; para infraestructura cultural se usa
la categoria propia de la fuente (icgservic: Museo, Teatro, Cine, etc.), mas
especifica y ya limpia.

Proteccion de duplicados: id_externo (gid de cada capa) + UNIQUE(id_fuente,
id_externo) -- sql/09_id_externo_equipamiento_social_20260708.sql, aplicado
antes de esta carga. Cada capa registra su propia fila en fuente_dato, asi
que gid=1 de educacion y gid=1 de bibliotecas no colisionan.
"""
from bigdata_common import ROOT  # noqa: E402
import json
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE = Path(str(ROOT / "datos_raw/alcaldia_cali_equipamiento"))
COD_MUNICIPIO_CALI = "76001"
ANIO_SNAPSHOT = date.today().year

WFS_BASE_URL = "https://ws-idesc.cali.gov.co/geoserver/wfs"


def obtener_o_insertar_fuente(conn, fuente):
    row = conn.execute(text("""
        SELECT id_fuente FROM fuente_dato
        WHERE entidad = :entidad AND nombre_dataset = :nombre_dataset
    """), {"entidad": fuente["entidad"], "nombre_dataset": fuente["nombre_dataset"]}).fetchone()
    if row:
        print(f"  [fuente_dato] ya existe -> id_fuente={row[0]}")
        return row[0]
    id_f = conn.execute(text("""
        INSERT INTO fuente_dato
            (entidad, nombre_dataset, url, confiabilidad, fecha_descarga, fecha_dato, frecuencia_actualizacion)
        VALUES
            (:entidad, :nombre_dataset, :url, :confiabilidad, :fecha_descarga, :fecha_dato, :frecuencia_actualizacion)
        RETURNING id_fuente
    """), fuente).fetchone()[0]
    print(f"  [fuente_dato] creada -> id_fuente={id_f}")
    return id_f


def leer_json(fname):
    with open(BASE / fname, encoding="utf-8") as f:
        data = json.load(f)
    return [feat["properties"] for feat in data["features"]]


def cargar_capa(nombre_capa, filas, fuente):
    """filas: lista de dicts con cod_barrio, tipo, nombre, anio_dato, id_externo"""
    print(f"\n--- {nombre_capa} ---")
    with engine.begin() as conn:
        barrios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_barrio FROM barrio WHERE cod_municipio = :m"
        ), {"m": COD_MUNICIPIO_CALI}).fetchall()}
        id_fuente = obtener_o_insertar_fuente(conn, fuente)

    con_cruce = [f for f in filas if f["cod_barrio"] in barrios_bd]
    sin_cruce = len(filas) - len(con_cruce)
    print(f"  Con cruce a barrio: {len(con_cruce)} | Sin cruce (no cargados): {sin_cruce}")

    cargados = 0
    errores = 0
    for r in con_cruce:
        try:
            with engine.begin() as conn:
                conn.execute(text("""
                    INSERT INTO equipamiento_social
                        (cod_barrio, tipo, nombre, anio_dato, id_fuente, id_externo)
                    VALUES
                        (:cod_barrio, :tipo, :nombre, :anio_dato, :id_fuente, :id_externo)
                    ON CONFLICT (id_fuente, id_externo) DO NOTHING
                """), {**r, "id_fuente": id_fuente})
            cargados += 1
        except Exception as e:
            errores += 1
            print(f"    error en gid={r['id_externo']}: {e}")

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'equipamiento_social', :archivo,
                 :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": nombre_capa,
            "leidos": len(filas), "cargados": cargados, "errores": errores,
            "estado": "exitoso" if errores == 0 else "parcial",
            "obs": f"{sin_cruce} filas sin cruce a barrio (corregimiento rural o zona sin poligono formal), no cargadas.",
        })

    print(f"  Cargados: {cargados} | Errores: {errores}")


def main():
    # -- Educacion --------------------------------------------------------
    edu_raw = leer_json("esf_establecimiento_educativo.json")
    edu_filas = []
    for p in edu_raw:
        nombre = p["eenomins"] if p["eeclasede"] == "Principal" else f"{p['eenomins']} - {p['eenomsede']}"
        edu_filas.append({
            "cod_barrio": COD_MUNICIPIO_CALI + str(p["eeidbarver"]).zfill(4),
            "tipo": "Educación",
            "nombre": nombre[:200],
            "anio_dato": int(str(p["eefecact"])[:4]),
            "id_externo": str(p["gid"]),
        })
    cargar_capa("educacion:esf_establecimiento_educativo", edu_filas, {
        "entidad": "Alcaldía de Santiago de Cali (Secretaría de Educación / IDESC)",
        "nombre_dataset": "Establecimientos Educativos - Sedes",
        "url": f"{WFS_BASE_URL} (capa educacion:esf_establecimiento_educativo)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": date(2023, 6, 30),
        "frecuencia_actualizacion": "anual",
    })

    # -- Bibliotecas --------------------------------------------------------
    bib_raw = leer_json("pbic_inc_bibliotecas.json")
    bib_filas = [{
        "cod_barrio": COD_MUNICIPIO_CALI + str(p["idbarbib"]).zfill(4),
        "tipo": "Biblioteca",
        "nombre": str(p["nombib"])[:200],
        "anio_dato": ANIO_SNAPSHOT,
        "id_externo": str(p["gid"]),
    } for p in bib_raw]
    cargar_capa("cultura:pbic_inc_bibliotecas", bib_filas, {
        "entidad": "Alcaldía de Santiago de Cali (Secretaría de Cultura / IDESC)",
        "nombre_dataset": "Bibliotecas Públicas y Comunitarias",
        "url": f"{WFS_BASE_URL} (capa cultura:pbic_inc_bibliotecas)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
        "frecuencia_actualizacion": "sin_definir",
    })

    # -- Infraestructura cultural general ------------------------------------
    cul_raw = leer_json("pbic_inc_infraestructura_cultural_general.json")
    cul_filas = [{
        "cod_barrio": COD_MUNICIPIO_CALI + str(p["icgidbarrio"]).zfill(4),
        "tipo": p["icgservic"],
        "nombre": str(p["icgnombre"])[:200],
        "anio_dato": ANIO_SNAPSHOT,
        "id_externo": str(p["gid"]),
    } for p in cul_raw]
    cargar_capa("cultura:pbic_inc_infraestructura_cultural_general", cul_filas, {
        "entidad": "Alcaldía de Santiago de Cali (Secretaría de Cultura / IDESC)",
        "nombre_dataset": "Infraestructura Cultural General",
        "url": f"{WFS_BASE_URL} (capa cultura:pbic_inc_infraestructura_cultural_general)",
        "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
        "frecuencia_actualizacion": "sin_definir",
    })


if __name__ == "__main__":
    main()

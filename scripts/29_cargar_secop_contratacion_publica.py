"""
Fase B del plan (Memoria Maestra v15 S2) -- Carga masiva de entidad_publica,
contratista y contrato_publico desde SECOP II filtrado a Valle del Cauca
(departamento='Valle del Cauca'), dataset "SECOP II - Contratos Electronicos"
(jbjy-vk9h) de datos.gov.co / Colombia Compra Eficiente, via API Socrata.

562.439 filas (confirmado con $select=count(*) el 2026-07-14). Igual que
resultado_electoral (script 24), este volumen usa staging + INSERT masivo en
vez de INSERT fila por fila para contrato_publico. entidad_publica y
contratista se deduplican primero en memoria (su cardinalidad es ordenes de
magnitud menor que la de contratos) y se insertan en un solo lote cada uno.

Descarga previa (no en este script, no se llama a la API en tiempo de carga):
scripts/descargar_secop_ii_valle.py -> datos_raw/secop_ii/secop_ii_valle_del_cauca.csv
(solo 22 columnas necesarias, no las ~90 del dataset completo).

Decisiones de mapeo (documentadas aqui porque no son 1:1 con el esquema):

- entidad_publica.nivel: SECOP II no tiene columna equivalente directa
  ('orden' distingue Nacional/Territorial, no departamental/municipal). Se
  infiere por texto:
    nombre_entidad contiene "GOBERNACION" -> departamental
    orden == "Nacional" -> nacional
    resto (alcaldias, hospitales, IE, empresas publicas municipales -- la
    inmensa mayoria bajo orden=Territorial) -> municipal
  Es heuristica, no un catalogo oficial -- si aparece mal clasificado en el
  futuro, corregir aqui.

- entidad_publica.cod_municipio / contrato_publico.cod_municipio: por el
  campo 'ciudad' de SECOP, normalizado contra municipio.nombre con el mismo
  criterio y las mismas excepciones (CALI/BUGA/CALIMA) que el script 12.
  'ciudad' = "No Definido" o sin cruce -> cod_municipio NULL (p.ej.
  contratos de la Gobernacion sin sede especifica en el dato origen).

- contratista.tipo: por tipodocproveedor:
    "NIT" -> empresa (o consorcio si es_grupo='Si')
    "Cedula de Ciudadania"/"Cedula de Extranjeria" -> persona_natural
    resto -> otro
  El 'nit' de una persona natural en esta tabla es su cedula (documento del
  proveedor) -- consistente con el comentario original de la tabla ("no
  todos son empresas").

- contrato_publico.estado_contrato: el CHECK de la tabla solo admite
  {activo,terminado,liquidado,suspendido,otro}; SECOP trae mas granularidad
  (Cerrado, Modificado, Adjudicado, Cedido, En ejecucion, Suspendido...).
  Ver ESTADO_MAP abajo; cualquier valor no listado cae en 'otro'.

- id_contrato de SECOP (ej "CO1.PCCNTR.5962208") se usa tal cual como PK de
  contrato_publico -- cabe en VARCHAR(50), es estable y unico por diseno de
  la plataforma. ON CONFLICT (id_contrato) DO NOTHING protege reejecuciones.

- entidad_publica/contratista sin NIT identificable ("No Definido" o vacio):
  se deduplican en memoria por nombre normalizado (para no insertar miles de
  filas repetidas del mismo caso dentro de esta misma carga), pero el UNIQUE
  de BD es solo sobre nit -- Postgres no compara NULLs entre si, asi que
  estas filas no protegen contra duplicados en una recarga futura. Aceptado
  porque son una minoria (entidades del Estado casi siempre traen NIT).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import re
import unicodedata
from datetime import date

import pandas as pd
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/secop_ii/secop_ii_valle_del_cauca.csv")
)
CHUNKSIZE = 100_000

FUENTE = {
    "entidad": "Colombia Compra Eficiente (ANCP-CCE)",
    "nombre_dataset": "SECOP II - Contratos Electrónicos (filtrado a Valle del Cauca)",
    "url": "https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-II-Contratos-Electr-nicos/jbjy-vk9h",
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
    "frecuencia_actualizacion": "diaria",
}

EXCEPCIONES_MUNICIPIO = {
    "BUGA": "GUADALAJARA DE BUGA",
    "CALI": "SANTIAGO DE CALI",
    "CALIMA (DARIEN)": "CALIMA",
}

ESTADO_MAP = {
    "SUSPENDIDO": "suspendido",
    "LIQUIDADO": "liquidado",
    "CERRADO": "terminado",
    "TERMINADO": "terminado",
    "ACTIVO": "activo",
    "MODIFICADO": "activo",
    "EN EJECUCION": "activo",
    "ADJUDICADO": "activo",
    "CEDIDO": "activo",
}


def normaliza(s):
    s = str(s).upper().strip()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def limpia_nit(raw):
    original = "" if raw is None else str(raw).strip()
    if not original or original.upper() in ("NO DEFINIDO", "NAN", "NONE", ""):
        return None, None
    limpio = re.sub(r"[^0-9]", "", original.split("-")[0])
    if not limpio:
        return None, original
    return limpio, original


def infiere_nivel(nombre_entidad, orden):
    n = normaliza(nombre_entidad)
    if "GOBERNACION" in n:
        return "departamental"
    if normaliza(orden) == "NACIONAL":
        return "nacional"
    return "municipal"


def infiere_tipo_contratista(tipodoc, es_grupo):
    if normaliza(es_grupo) == "SI":
        return "consorcio"
    t = normaliza(tipodoc)
    if "NIT" in t:
        return "empresa"
    if "CEDULA" in t:
        return "persona_natural"
    return "otro"


def mapea_estado(raw):
    return ESTADO_MAP.get(normaliza(raw), "otro")


def parse_fecha(raw):
    if raw is None or (isinstance(raw, float) and pd.isna(raw)) or str(raw).strip() == "":
        return None
    try:
        ts = pd.to_datetime(raw, errors="coerce")
        return None if pd.isna(ts) else ts.date()
    except Exception:
        return None


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def construir_mapa_municipios():
    with engine.connect() as conn:
        mpios = conn.execute(text(
            "SELECT cod_municipio, nombre FROM municipio WHERE cod_departamento='76'"
        )).fetchall()
    return {normaliza(nombre): cod for cod, nombre in mpios}


def municipio_de(ciudad, mapa_municipios):
    clave = str(ciudad).strip().upper()
    ajustado = EXCEPCIONES_MUNICIPIO.get(clave, ciudad)
    return mapa_municipios.get(normaliza(ajustado))


def clave_entidad(nit, nombre):
    return nit if nit else f"NOMBRE::{normaliza(nombre)}"


def clave_contratista(nit, nombre):
    return nit if nit else f"NOMBRE::{normaliza(nombre)}"


def main():
    mapa_municipios = construir_mapa_municipios()

    print("[1/5] Barrido del CSV para deduplicar entidades y contratistas...")
    entidades = {}
    contratistas = {}
    total_leidos = 0
    for chunk in pd.read_csv(ARCHIVO, dtype=str, chunksize=CHUNKSIZE, keep_default_na=False):
        total_leidos += len(chunk)
        for _, r in chunk.iterrows():
            nit_e, _ = limpia_nit(r["nit_entidad"])
            k_e = clave_entidad(nit_e, r["nombre_entidad"])
            if k_e not in entidades:
                entidades[k_e] = {
                    "nombre": r["nombre_entidad"][:300],
                    "nit": nit_e[:20] if nit_e else None,
                    "nivel": infiere_nivel(r["nombre_entidad"], r["orden"]),
                    "cod_municipio": municipio_de(r["ciudad"], mapa_municipios),
                }

            nit_c, nit_orig_c = limpia_nit(r["documento_proveedor"])
            k_c = clave_contratista(nit_c, r["proveedor_adjudicado"])
            if k_c not in contratistas:
                contratistas[k_c] = {
                    "tipo": infiere_tipo_contratista(r["tipodocproveedor"], r["es_grupo"]),
                    "nombre": (r["proveedor_adjudicado"] or "SIN NOMBRE")[:300],
                    "nit": nit_c[:20] if nit_c else None,
                    "nit_original": nit_orig_c[:30] if nit_orig_c else None,
                }
        print(f"  leidas {total_leidos} filas | entidades unicas: {len(entidades)} | contratistas unicos: {len(contratistas)}")

    print(f"\n[2/5] Insertando {len(entidades)} entidades y {len(contratistas)} contratistas...")
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)

        # ON CONFLICT sin target explicito: cubre tanto uq_entidad_publica_nit /
        # uq_contratista_nit (nit no nulo) como uq_..._nombre_sin_nit (nit
        # NULL, sql/17_indices_y_unique_secop_20260714.sql) -- con target
        # explicito "(nit)" las filas sin NIT nunca "chocan" (NULL <> NULL en
        # Postgres) y se duplican en cada reejecucion; asi paso en la primera
        # version de este script (1283 contratistas duplicados detectados en
        # la prueba de idempotencia de esta sesion).
        for e in entidades.values():
            conn.execute(text("""
                INSERT INTO entidad_publica (nombre, nit, nivel, cod_municipio)
                VALUES (:nombre, :nit, :nivel, :cod_municipio)
                ON CONFLICT DO NOTHING
            """), e)

        for c in contratistas.values():
            conn.execute(text("""
                INSERT INTO contratista (tipo, nombre, nit, nit_original)
                VALUES (:tipo, :nombre, :nit, :nit_original)
                ON CONFLICT DO NOTHING
            """), c)

    print("  [3/5] Reconstruyendo mapas nit -> id desde la BD...")
    with engine.connect() as conn:
        rows_e = conn.execute(text("SELECT id_entidad, nombre, nit FROM entidad_publica")).fetchall()
        rows_c = conn.execute(text("SELECT id_contratista, nombre, nit FROM contratista")).fetchall()
    mapa_entidad = {}
    for id_e, nombre, nit in rows_e:
        mapa_entidad[clave_entidad(nit, nombre)] = id_e
    mapa_contratista = {}
    for id_c, nombre, nit in rows_c:
        mapa_contratista[clave_contratista(nit, nombre)] = id_c

    print("\n[4/5] Cargando contrato_publico via staging + INSERT masivo...")
    # IMPORTANTE: todo este bloque usa UNA sola conexion (engine.connect(), no
    # engine.begin() repetido). TEMP TABLE es visible solo dentro de la sesion
    # que la creo -- con engine.begin() cada bloque `with` puede tomar una
    # conexion distinta del pool, y "ON COMMIT DROP" borra la tabla apenas
    # termina esa primera transaccion. Bug real encontrado en esta sesion: la
    # primera version uso engine.begin() por bloque + ON COMMIT DROP, lo que
    # borro la tabla temporal justo despues de crearla; pandas.to_sql(...,
    # if_exists="append") no fallo, sino que la RECREO como tabla PERMANENTE
    # (pandas no exige que exista con if_exists="append"), dejando una
    # stg_contrato de 562K filas huerfana en el esquema public. Los datos en
    # contrato_publico quedaron correctos (se cargaron desde esa tabla
    # permanente igual), pero se elimino la tabla y se corrigio el patron.
    conn = engine.connect()
    conn.execute(text("DROP TABLE IF EXISTS stg_contrato"))
    conn.execute(text("""
        CREATE TEMP TABLE stg_contrato (
            id_contrato VARCHAR(50), id_entidad INTEGER, id_contratista INTEGER,
            cod_municipio VARCHAR(10), objeto TEXT, valor NUMERIC(18,2),
            fecha_firma DATE, fecha_inicio DATE, fecha_fin DATE,
            modalidad VARCHAR(100), estado_contrato VARCHAR(30),
            sector VARCHAR(100), url_secop TEXT, anio_dato INTEGER
        )
    """))
    conn.commit()

    total_contratos = 0
    total_sin_id = 0
    for chunk in pd.read_csv(ARCHIVO, dtype=str, chunksize=CHUNKSIZE, keep_default_na=False):
        filas = []
        for _, r in chunk.iterrows():
            id_c = str(r["id_contrato"]).strip()
            if not id_c:
                total_sin_id += 1
                continue
            nit_e, _ = limpia_nit(r["nit_entidad"])
            nit_c, _ = limpia_nit(r["documento_proveedor"])
            fecha_firma = parse_fecha(r["fecha_de_firma"])
            try:
                valor = float(r["valor_del_contrato"]) if r["valor_del_contrato"] else None
            except ValueError:
                valor = None
            filas.append({
                "id_contrato": id_c[:50],
                "id_entidad": mapa_entidad.get(clave_entidad(nit_e, r["nombre_entidad"])),
                "id_contratista": mapa_contratista.get(clave_contratista(nit_c, r["proveedor_adjudicado"])),
                "cod_municipio": municipio_de(r["ciudad"], mapa_municipios),
                "objeto": r["objeto_del_contrato"] or r["descripcion_del_proceso"] or None,
                "valor": valor,
                "fecha_firma": fecha_firma,
                "fecha_inicio": parse_fecha(r["fecha_de_inicio_del_contrato"]),
                "fecha_fin": parse_fecha(r["fecha_de_fin_del_contrato"]),
                "modalidad": (r["modalidad_de_contratacion"] or None) and r["modalidad_de_contratacion"][:100],
                "estado_contrato": mapea_estado(r["estado_contrato"]),
                "sector": (r["sector"] or None) and r["sector"][:100],
                "url_secop": r["urlproceso"] or None,
                "anio_dato": fecha_firma.year if fecha_firma else None,
            })

        df = pd.DataFrame(filas)
        df.to_sql("stg_contrato", conn, if_exists="append", index=False, method="multi", chunksize=10_000)
        conn.commit()
        total_contratos += len(filas)
        print(f"  staged {total_contratos} contratos...")

    result = conn.execute(text("""
        INSERT INTO contrato_publico
            (id_contrato, id_entidad, id_contratista, cod_municipio, objeto, valor,
             fecha_firma, fecha_inicio, fecha_fin, modalidad, estado_contrato,
             sector, url_secop, anio_dato, id_fuente)
        SELECT id_contrato, id_entidad, id_contratista, cod_municipio, objeto, valor,
               fecha_firma, fecha_inicio, fecha_fin, modalidad, estado_contrato,
               sector, url_secop, anio_dato, :id_fuente
        FROM stg_contrato
        ON CONFLICT (id_contrato) DO NOTHING
    """), {"id_fuente": id_fuente})
    cargados = result.rowcount
    conn.commit()

    conn.execute(text("DROP TABLE IF EXISTS stg_contrato"))
    conn.commit()
    conn.close()

    print(f"\n[5/5] Registrando log_carga...")
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'contrato_publico', :archivo,
                 :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": ARCHIVO,
            "leidos": total_leidos, "cargados": cargados, "errores": total_sin_id,
            "estado": "exitoso" if total_sin_id == 0 else "parcial",
            "obs": f"{len(entidades)} entidades y {len(contratistas)} contratistas distintos deduplicados por NIT. "
                   f"{total_sin_id} filas sin id_contrato, no cargadas.",
        })

    print(f"\nTotal leidos: {total_leidos} | Insertados en contrato_publico: {cargados} | Sin id_contrato: {total_sin_id}")
    print(f"Entidades: {len(entidades)} | Contratistas: {len(contratistas)}")


if __name__ == "__main__":
    main()

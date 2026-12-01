"""
Cierre del diagnostico de la Tarea 3 (Memoria Maestra v20 -> v21): carga de
contratos de SECOP I para El Cairo, Riofrio y Ulloa -- los 3 municipios que
nunca migraron a SECOP II (diagnosticado y confirmado en v20; contrato_publico
seguia en 39/42 municipios por esta causa real de la fuente, no un bug de
carga). Fuente: Socrata f789-7hwg (Agencia Nacional de Contratacion
Publica), busqueda de texto completo por alcaldia (ver script de descarga).

CONDICION NO NEGOCIABLE de la tarea: columna sistema_origen ('SECOP I' /
'SECOP II', sql/32) para no mezclar valores de metodologia de reporte
distinta sin poder distinguirlos despues -- mismo tipo de error que costo
61.674 casos mal descartados con SIEDCO (Memoria v19).

Filtros aplicados ANTES de cargar (verificados con datos reales, no a ciegas):
  1. nombre_entidad normalizado == la alcaldia exacta (la busqueda de texto
     trae falsos positivos -- p.ej. "Riofrio" tambien aparece en contratos
     de Buenaventura que mencionan el corregimiento en el objeto).
  2. Solo procesos con contratista real identificado (identificacion_del_
     contratista distinto de "No Definido") -- el dataset es de PROCESOS de
     compra, no solo contratos adjudicados; 39 de 323 filas encontradas
     eran procesos "Convocado"/"Terminado Anormalmente"/"Borrador"/
     "Descartado" sin contratista, correctamente excluidos (no serian
     contratos reales).
  3. Deduplicado por uid, quedandose con la primera fila -- se detecto que
     un mismo contrato puede aparecer varias veces (hasta 21 veces en un
     caso) cuando su presupuesto se reparte en varios "rubros" -- son la
     misma fila de contrato_publico repetida, no contratos distintos.

Resultado esperado tras los 3 filtros: 284 de 323 filas originales.

Mapeo de campos (documentado porque no es 1:1 con SECOP II, script 29):
  - valor: valor_contrato_con_adiciones si > 0, si no cuantia_contrato --
    NO cuantia_proceso (esa es la cuantia ESTIMADA del proceso antes de
    adjudicar, no el valor real del contrato).
  - estado_contrato: "Liquidado" -> liquidado, "Terminado sin Liquidar" ->
    terminado, "Celebrado" -> otro (SECOP I no indica si un contrato
    "Celebrado" ya se ejecuto o sigue vigente -- no se adivina).
  - tipo_identifi_del_contratista trae el valor real "Nit de Persona
    Natural" (no solo "NIT" o "Cedula" como en SECOP II) -- se prioriza la
    palabra "PERSONA NATURAL" sobre "NIT" al clasificar.
  - id_contrato = "SECOP1-" + uid (evita cualquier colision con el formato
    "CO1.PCCNTR..." de SECOP II).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import re
import unicodedata
from datetime import date, datetime

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE_DIR = str(ROOT / "datos_raw/secop_i_municipios_pequenos")

MUNICIPIOS = [
    ("El_Cairo", "VALLE DEL CAUCA ALCALDIA MUNICIPIO DE EL CAIRO", "76246"),
    ("Riofrio", "VALLE DEL CAUCA ALCALDIA MUNICIPIO DE RIOFRIO", "76616"),
    ("Ulloa", "VALLE DEL CAUCA ALCALDIA MUNICIPIO DE ULLOA", "76845"),
]

ESTADO_MAP = {
    "LIQUIDADO": "liquidado",
    "TERMINADO SIN LIQUIDAR": "terminado",
}

FUENTE = {
    "entidad": "Agencia Nacional de Contratación Pública (Colombia Compra Eficiente) - SECOP I",
    "nombre_dataset": "SECOP I - Procesos de Compra Pública (filtrado a El Cairo, Riofrío, Ulloa)",
    "url": "https://www.datos.gov.co/Gastos-Gubernamentales/SECOP-I-Procesos-de-Compra-P-blica/f789-7hwg",
    "licencia": None,
    "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
    "frecuencia_actualizacion": "sin_definir",
    "observaciones": (
        "SECOP I (plataforma anterior a SECOP II). Cargado SOLO para El Cairo/Riofrío/Ulloa, los 3 "
        "municipios del Valle que nunca migraron a SECOP II (diagnosticado en Memoria Maestra v20). "
        "IMPORTANTE: valor/cuantía de SECOP I no necesariamente es comparable con SECOP II — usar "
        "columna sistema_origen para separar antes de cualquier análisis agregado por valor."
    ),
}


def normaliza(s):
    s = str(s).upper().strip()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def limpia_nit(raw):
    original = "" if raw is None else str(raw).strip()
    if not original or original.upper() in ("NO DEFINIDO", "NAN", "NONE", ""):
        return None
    return re.sub(r"[^0-9]", "", original.split("-")[0]) or None


def infiere_tipo_contratista(tipo_identifi):
    t = normaliza(tipo_identifi)
    if "PERSONA NATURAL" in t:
        return "persona_natural"
    if "NIT" in t:
        return "empresa"
    if "CEDULA" in t:
        return "persona_natural"
    return "otro"


def mapea_estado(raw):
    return ESTADO_MAP.get(normaliza(raw), "otro")


def parse_fecha(raw):
    if not raw or normaliza(raw) in ("NO DEFINIDO", ""):
        return None
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "")).date()
    except (ValueError, TypeError):
        return None


def a_num(v):
    try:
        n = float(v)
        return n if n > 0 else None
    except (ValueError, TypeError):
        return None


def a_int(v):
    try:
        return int(v)
    except (ValueError, TypeError):
        return None


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def obtener_o_crear_entidad(conn, nombre, nit, cod_municipio):
    nit_limpio = limpia_nit(nit)
    if nit_limpio:
        row = conn.execute(text("SELECT id_entidad FROM entidad_publica WHERE nit = :nit"),
                            {"nit": nit_limpio}).fetchone()
        if row:
            return row[0]
    return conn.execute(text("""
        INSERT INTO entidad_publica (nombre, nit, nivel, cod_municipio)
        VALUES (:nombre, :nit, 'municipal', :cod_municipio)
        RETURNING id_entidad
    """), {"nombre": nombre.title()[:200], "nit": nit_limpio, "cod_municipio": cod_municipio}).fetchone()[0]


def obtener_o_crear_contratista(conn, nombre, nit_raw, tipo):
    nit_limpio = limpia_nit(nit_raw)
    clave = nit_limpio if nit_limpio else f"NOMBRE::{normaliza(nombre)}"
    if nit_limpio:
        row = conn.execute(text("SELECT id_contratista FROM contratista WHERE nit = :nit"),
                            {"nit": nit_limpio}).fetchone()
        if row:
            return row[0]
    return conn.execute(text("""
        INSERT INTO contratista (tipo, nombre, nit, nit_original)
        VALUES (:tipo, :nombre, :nit, :nit_original)
        RETURNING id_contratista
    """), {"tipo": tipo, "nombre": str(nombre).title()[:200], "nit": nit_limpio,
           "nit_original": str(nit_raw)[:30] if nit_raw else None}).fetchone()[0]


def leer_filtrar_dedup(slug, nombre_entidad_objetivo):
    import json
    with open(f"{BASE_DIR}\\raw_{slug}.json", encoding="utf-8") as f:
        crudo = json.load(f)
    objetivo = normaliza(nombre_entidad_objetivo)
    mismos_entidad = [r for r in crudo if normaliza(r.get("nombre_entidad", "")) == objetivo]
    con_contratista = [r for r in mismos_entidad
                        if normaliza(r.get("identificacion_del_contratista", "")) not in ("", "NO DEFINIDO")]
    vistos = set()
    dedup = []
    for r in con_contratista:
        if r["uid"] in vistos:
            continue
        vistos.add(r["uid"])
        dedup.append(r)
    print(f"  {slug}: {len(crudo)} en búsqueda de texto -> {len(mismos_entidad)} de esta entidad "
          f"-> {len(con_contratista)} con contratista -> {len(dedup)} tras deduplicar por uid")
    return dedup


def main():
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)

    total_leidas = total_insertadas = total_errores = 0

    for slug, nombre_entidad, cod_municipio in MUNICIPIOS:
        print(f"\n--- {slug} ---")
        filas_raw = leer_filtrar_dedup(slug, nombre_entidad)
        total_leidas += len(filas_raw)

        with engine.begin() as conn:
            id_entidad = obtener_o_crear_entidad(
                conn, nombre_entidad, filas_raw[0].get("nit_de_la_entidad") if filas_raw else None,
                cod_municipio)

            cargados = 0
            for r in filas_raw:
                tipo_contratista = infiere_tipo_contratista(r.get("tipo_identifi_del_contratista"))
                id_contratista = obtener_o_crear_contratista(
                    conn, r.get("nom_razon_social_contratista"),
                    r.get("identificacion_del_contratista"), tipo_contratista)

                valor = a_num(r.get("valor_contrato_con_adiciones")) or a_num(r.get("cuantia_contrato"))
                objeto = r.get("objeto_del_contrato_a_la")
                if not objeto or normaliza(objeto) == "NO DEFINIDO":
                    objeto = r.get("detalle_del_objeto_a_contratar") or r.get("objeto_a_contratar")
                anio_dato = a_int(r.get("anno_firma_contrato")) or a_int(r.get("anno_cargue_secop"))
                ruta = r.get("ruta_proceso_en_secop_i")
                url_secop = ruta.get("url") if isinstance(ruta, dict) else None

                try:
                    conn.execute(text("""
                        INSERT INTO contrato_publico
                            (id_contrato, id_entidad, id_contratista, cod_municipio, objeto, valor,
                             fecha_firma, fecha_inicio, fecha_fin, modalidad, estado_contrato, sector,
                             url_secop, anio_dato, id_fuente, sistema_origen)
                        VALUES
                            (:id_contrato, :id_entidad, :id_contratista, :cod_municipio, :objeto, :valor,
                             :fecha_firma, :fecha_inicio, :fecha_fin, :modalidad, :estado_contrato, :sector,
                             :url_secop, :anio_dato, :id_fuente, 'SECOP I')
                        ON CONFLICT (id_contrato) DO NOTHING
                    """), {
                        "id_contrato": f"SECOP1-{r['uid']}"[:50],
                        "id_entidad": id_entidad, "id_contratista": id_contratista,
                        "cod_municipio": cod_municipio, "objeto": objeto, "valor": valor,
                        "fecha_firma": parse_fecha(r.get("fecha_de_firma_del_contrato")),
                        "fecha_inicio": parse_fecha(r.get("fecha_ini_ejec_contrato")),
                        "fecha_fin": parse_fecha(r.get("fecha_fin_ejec_contrato")),
                        "modalidad": (r.get("modalidad_de_contratacion") or "")[:100],
                        "estado_contrato": mapea_estado(r.get("estado_del_proceso")),
                        "sector": (r.get("nombre_familia") or "")[:100],
                        "url_secop": url_secop, "anio_dato": anio_dato, "id_fuente": id_fuente,
                    })
                    cargados += 1
                except Exception as e:
                    total_errores += 1
                    print(f"    error en uid={r.get('uid')}: {e}")

            conn.execute(text("""
                INSERT INTO log_carga
                    (id_fuente, tabla_destino, archivo_original, registros_leidos, registros_cargados,
                     registros_error, estado, observaciones)
                VALUES (:idf, 'contrato_publico', :arch, :leidos, :cargados, :errores, :estado, :obs)
            """), {
                "idf": id_fuente, "arch": f"{BASE_DIR}\\raw_{slug}.json", "leidos": len(filas_raw),
                "cargados": cargados, "errores": total_errores,
                "estado": "exitoso" if total_errores == 0 else "parcial",
                "obs": f"SECOP I para {nombre_entidad}. sistema_origen='SECOP I'.",
            })
        total_insertadas += cargados
        print(f"  Insertados (protegidos por ON CONFLICT): {cargados}")

    print(f"\n=== TOTAL: leídas {total_leidas} | insertadas {total_insertadas} | errores {total_errores} ===")


if __name__ == "__main__":
    main()

"""
Fase C del plan (Memoria Maestra v17 S5) -- Carga de hurtos, violencia
intrafamiliar, lesiones personales, extorsion y homicidios en accidente de
transito para Valle del Cauca, via 5 datasets SIEDCO de la Policia Nacional
en datos.gov.co. Cierra los 4 huecos de "seguridad, convivencia y justicia"
que el documento fundacional pedia explicitamente y que Memoria Maestra v16
dejaba "sin fuente identificada" -- mas homicidios en transito como bono
(cubre una porcion de la base de movilidad tambien).

Descarga previa (no en este script):
scripts/descargar_seguridad_policia_nacional.py ->
datos_raw/policia_nacional_siedco/*.json

Todas las fuentes solo resuelven a nivel MUNICIPIO (no barrio) -- requirio
extender el esquema (sql/21_incidente_seguridad_municipio_cantidad_20260715.sql)
para permitir cod_municipio ademas de cod_barrio, y una columna cantidad
porque estas fuentes vienen PRE-AGREGADAS (una fila = N victimas de tal
delito en tal municipio/fecha/perfil, no 1 fila = 1 caso).

Dos formatos de columnas (ver docstring del script de descarga):
  Formato A (hurto_personas, lesiones_personales, extorsion): cod_muni ya es
    el codigo DANE completo de 5 digitos. fecha_hecho en ISO.
  Formato B (violencia_intrafamiliar, homicidios_transito): codigo_dane de 8
    digitos (05 codigo DANE + 3 ceros de relleno, se trunca a 5). fecha_hecho
    en formato DD/MM/YYYY. Traen genero/grupo_etario/armas_medios -- se
    agregan al tipo_delito como sufijo en vez de perderlos, ya que el esquema
    no tiene columnas dedicadas para esas dimensiones.

id_externo: estas fuentes no traen un identificador de fila propio (a
diferencia de los gid de las capas WFS de IDESC) -- se construye una llave
compuesta determinística a partir de las columnas que identifican la fila en
la fuente (fecha + municipio + dimensiones disponibles), no un numero
inventado, para que ON CONFLICT proteja contra duplicados en una recarga.
"""
from bigdata_common import ROOT  # noqa: E402
import hashlib
import json
from datetime import date, datetime

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE_DIR = str(ROOT / "datos_raw/policia_nacional_siedco")

FUENTE_COMUN = {
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
    "frecuencia_actualizacion": "mensual",
}

DATASETS = [
    {
        "nombre": "hurto_personas", "archivo": "hurto_personas.json", "formato": "A",
        "tipo_delito_base": "Hurto a personas (Policía Nacional)",
        "nombre_dataset": "Hurto a Personas - Policía Nacional (SIEDCO)",
        "url": "https://www.datos.gov.co/Seguridad-y-Defensa/HURTO-PERSONAS/4rxi-8m8d",
    },
    {
        "nombre": "lesiones_personales", "archivo": "lesiones_personales.json", "formato": "A_sexo",
        "tipo_delito_base": "Lesiones personales (Policía Nacional)",
        "nombre_dataset": "Lesiones Personales - Policía Nacional (SIEDCO)",
        "url": "https://www.datos.gov.co/dataset/LESIONES-PERSONALES/jr6v-i33g",
    },
    {
        "nombre": "extorsion", "archivo": "extorsion.json", "formato": "A",
        "tipo_delito_base": "Extorsión (Policía Nacional)",
        "nombre_dataset": "Extorsión - Policía Nacional (SIEDCO)",
        "url": "https://www.datos.gov.co/Seguridad-y-Defensa/EXTORSI-N/q2ib-t9am",
    },
    {
        "nombre": "violencia_intrafamiliar", "archivo": "violencia_intrafamiliar.json", "formato": "B",
        "tipo_delito_base": "Violencia intrafamiliar (Policía Nacional)",
        "nombre_dataset": "Violencia Intrafamiliar - Policía Nacional (SIEDCO)",
        "url": "https://www.datos.gov.co/Seguridad-y-Defensa/Reporte-Delito-Violencia-Intrafamiliar-Polic-a-Nac/vuyt-mqpw",
    },
    {
        "nombre": "homicidios_transito", "archivo": "homicidios_transito.json", "formato": "B_conducta",
        "tipo_delito_base": "Homicidio en accidente de tránsito (Policía Nacional)",
        "nombre_dataset": "Homicidios en Accidente de Tránsito - Policía Nacional (SIEDCO)",
        "url": "https://www.datos.gov.co/Seguridad-y-Defensa/Homicidios-accidente-de-tr-nsito-Polic-a-Nacional/ha6j-pa2r",
    },
]


def parse_fecha_iso(raw):
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "")).date()
    except Exception:
        return None


def parse_fecha_ddmmyyyy(raw):
    try:
        return datetime.strptime(str(raw).strip(), "%d/%m/%Y").date()
    except Exception:
        return None


def id_externo_de(*partes):
    txt = "|".join(str(p) for p in partes)
    return hashlib.sha1(txt.encode("utf-8")).hexdigest()[:40]


def obtener_o_insertar_fuente(conn, ds):
    fuente = {**FUENTE_COMUN, "entidad": "Policía Nacional de Colombia (DIJIN / SIEDCO)",
              "nombre_dataset": ds["nombre_dataset"], "url": ds["url"]}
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


def procesar_fila(r, formato, tipo_base):
    """Devuelve (cod_municipio, tipo_delito, fecha, cantidad, id_externo) o None si no se puede usar."""
    cantidad = int(float(r.get("cantidad", 1) or 1))

    if formato in ("A", "A_sexo"):
        cod_municipio = str(r.get("cod_muni", "")).strip()[:5]
        fecha = parse_fecha_iso(r.get("fecha_hecho"))
        sufijo = f" - {r['sexo']}" if formato == "A_sexo" and r.get("sexo") else ""
        tipo_delito = (tipo_base + sufijo)[:100]
        id_ext = id_externo_de(tipo_base, r.get("fecha_hecho"), r.get("cod_muni"), r.get("sexo", ""))
    else:  # B, B_conducta
        cod_municipio = str(r.get("codigo_dane", "")).strip()[:5]
        fecha = parse_fecha_ddmmyyyy(r.get("fecha_hecho"))
        genero = r.get("genero", "")
        grupo = r.get("grupo_etario") or r.get("grupo_etar_o") or ""
        armas = r.get("armas_medios", "")
        sufijo = f" - {genero}/{grupo}".rstrip("/") if (genero or grupo) else ""
        tipo_delito = (tipo_base + sufijo)[:100]
        id_ext = id_externo_de(tipo_base, r.get("fecha_hecho"), r.get("codigo_dane"), genero, grupo, armas,
                                r.get("descripci_n_conducta", ""))

    if not cod_municipio or fecha is None:
        return None
    return cod_municipio, tipo_delito, fecha, cantidad, id_ext


def main():
    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = '76'"
        )).fetchall()}

    total_leidos = 0
    total_cargados = 0
    total_sin_cruce = 0

    for ds in DATASETS:
        print(f"\n--- {ds['nombre']} ---")
        with open(f"{BASE_DIR}\\{ds['archivo']}", encoding="utf-8") as f:
            registros = json.load(f)
        print(f"  Registros leidos: {len(registros)}")

        filas = []
        sin_cruce = 0
        for r in registros:
            procesado = procesar_fila(r, ds["formato"], ds["tipo_delito_base"])
            if procesado is None:
                sin_cruce += 1
                continue
            cod_municipio, tipo_delito, fecha, cantidad, id_ext = procesado
            if cod_municipio not in municipios_bd:
                sin_cruce += 1
                continue
            filas.append({
                "cod_municipio": cod_municipio, "tipo_delito": tipo_delito,
                "fecha_ocurrencia": fecha, "anio_dato": fecha.year,
                "cantidad": cantidad, "id_externo": id_ext,
            })
        print(f"  Con cruce a municipio: {len(filas)} | Sin cruce/sin fecha: {sin_cruce}")

        with engine.begin() as conn:
            id_fuente = obtener_o_insertar_fuente(conn, ds)
            cargados = 0
            for r in filas:
                conn.execute(text("""
                    INSERT INTO incidente_seguridad
                        (cod_municipio, tipo_delito, fecha_ocurrencia, anio_dato, cantidad, id_fuente, id_externo)
                    VALUES
                        (:cod_municipio, :tipo_delito, :fecha_ocurrencia, :anio_dato, :cantidad, :id_fuente, :id_externo)
                    ON CONFLICT (id_fuente, id_externo) DO NOTHING
                """), {**r, "id_fuente": id_fuente})
                cargados += 1

            conn.execute(text("""
                INSERT INTO log_carga
                    (id_fuente, tabla_destino, archivo_original,
                     registros_leidos, registros_cargados, registros_error, estado, observaciones)
                VALUES
                    (:id_fuente, 'incidente_seguridad', :archivo,
                     :leidos, :cargados, :errores, :estado, :obs)
            """), {
                "id_fuente": id_fuente, "archivo": f"{BASE_DIR}\\{ds['archivo']}",
                "leidos": len(registros), "cargados": cargados, "errores": sin_cruce,
                "estado": "exitoso" if sin_cruce == 0 else "parcial",
                "obs": f"Nivel municipio (no barrio), pre-agregado (columna cantidad). {sin_cruce} filas sin cruce a municipio del Valle o sin fecha valida.",
            })

        total_leidos += len(registros)
        total_cargados += cargados
        total_sin_cruce += sin_cruce
        print(f"  Insertados (protegidos por ON CONFLICT): {cargados}")

    print(f"\n=== TOTAL: leidos {total_leidos} | insertados (intentados) {total_cargados} | sin cruce {total_sin_cruce} ===")


if __name__ == "__main__":
    main()

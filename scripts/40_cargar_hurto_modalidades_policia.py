"""
Cierre de la base de seguridad (Memoria Maestra v18 -> v19) -- Carga de las
modalidades de hurto que faltaban del documento fundacional ("a personas,
comercio, residencias y vehiculos"; solo se habia cargado hurto a personas):
automotores, motocicletas, entidades comerciales, residencias, mas abigeato,
entidades financieras y pirateria terrestre como bono. 3 datasets SIEDCO de
la Policia Nacional en datos.gov.co, filtrados a Valle del Cauca.

Descarga previa (no en este script):
scripts/descargar_hurto_modalidades_policia.py ->
datos_raw/policia_nacional_siedco/hurto_*.json

Mismo Formato B de scripts/34_... (codigo_dane de 8 digitos que se trunca a
5, fecha_hecho DD/MM/YYYY, nivel MUNICIPIO nunca barrio) con UNA DIFERENCIA
CRITICA descubierta en la primera carga: estos 3 datasets vienen
EVENTO-POR-EVENTO (cantidad=1 en el 100% de las filas), NO pre-agregados
como VIF/homicidios_transito -- varias filas legitimas comparten exactamente
las mismas dimensiones (fecha+municipio+genero+grupo+armas), asi que este
script PRE-AGREGA el mismo (suma cantidad por llave) antes de insertar. Sin
eso, ON CONFLICT descartaba 61.674 casos reales (38%) como falsos
duplicados. La columna nueva tipo_de_hurto distingue la modalidad dentro de
cada dataset y viene con mojibake en la fuente ("ART?CULO 239. HURTO..." con
la I tilde rota) -- se normaliza a etiquetas limpias via TIPOS_HURTO en vez
de cargar el texto corrupto.

genero/grupo_etario se agregan como sufijo del tipo_delito (igual que VIF y
homicidios_transito en el script 34); el dataset de comercio/residencias y el
de abigeato no traen genero.

id_externo: hash deterministico de la LLAVE AGREGADA (tipo + fecha +
municipio + genero + grupo + armas), para que ON CONFLICT proteja contra
duplicados en una recarga -- valido justamente porque se agrega antes de
insertar y la llave pasa a ser unica de verdad.
"""
from bigdata_common import ROOT  # noqa: E402
import hashlib
import json
from collections import defaultdict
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

# La fuente trae mojibake (Í rota); se detecta por palabra clave, no por igualdad exacta.
TIPOS_HURTO = [
    ("AUTOMOTORES", "Hurto de automotores (Policía Nacional)"),
    ("MOTOCICLETAS", "Hurto de motocicletas (Policía Nacional)"),
    ("COMERCIALES", "Hurto a entidades comerciales (Policía Nacional)"),
    ("RESIDENCIAS", "Hurto a residencias (Policía Nacional)"),
    ("ABIGEATO", "Hurto abigeato (Policía Nacional)"),
    ("FINANCIERAS", "Hurto a entidades financieras (Policía Nacional)"),
    ("PIRATER", "Hurto piratería terrestre (Policía Nacional)"),
]

DATASETS = [
    {
        "nombre": "hurto_automotores_motos", "archivo": "hurto_automotores_motos.json",
        "nombre_dataset": "Hurto por Modalidades (automotores y motocicletas) - Policía Nacional (SIEDCO)",
        "url": "https://www.datos.gov.co/Seguridad-y-Defensa/Reporte-Hurto-por-Modalidades-Polic-a-Nacional/9vha-vh9n",
    },
    {
        "nombre": "hurto_comercio_residencias", "archivo": "hurto_comercio_residencias.json",
        "nombre_dataset": "Hurto por Modalidades (entidades comerciales y residencias) - Policía Nacional (SIEDCO)",
        "url": "https://www.datos.gov.co/Seguridad-y-Defensa/Reporte-Hurto-por-Modalidades-Polic-a-Nacional/6sqw-8cg5",
    },
    {
        "nombre": "hurto_abigeato_bancos_pirateria", "archivo": "hurto_abigeato_bancos_pirateria.json",
        "nombre_dataset": "Hurto por Modalidades (abigeato, entidades financieras y piratería) - Policía Nacional (SIEDCO)",
        "url": "https://www.datos.gov.co/Seguridad-y-Defensa/Reporte-Hurto-por-Modalidades-Polic-a-Nacional/d4fr-sbn2",
    },
]


def tipo_limpio(tipo_de_hurto):
    mayus = (tipo_de_hurto or "").upper()
    for clave, etiqueta in TIPOS_HURTO:
        if clave in mayus:
            return etiqueta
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


def procesar_fila(r):
    """Devuelve (cod_municipio, tipo_delito, fecha, cantidad, id_externo) o None si no se puede usar."""
    tipo_base = tipo_limpio(r.get("tipo_de_hurto"))
    if tipo_base is None:
        return None
    cantidad = int(float(r.get("cantidad", 1) or 1))
    cod_municipio = str(r.get("codigo_dane", "")).strip()[:5]
    fecha = parse_fecha_ddmmyyyy(r.get("fecha_hecho"))
    genero = r.get("genero", "")
    grupo = r.get("grupo_etario", "")
    armas = r.get("armas_medios", "")
    sufijo = f" - {genero}/{grupo}".rstrip("/") if (genero or grupo) else ""
    tipo_delito = (tipo_base + sufijo)[:100]
    id_ext = id_externo_de(tipo_base, r.get("fecha_hecho"), r.get("codigo_dane"), genero, grupo, armas)

    if not cod_municipio or fecha is None:
        return None
    return cod_municipio, tipo_delito, fecha, cantidad, id_ext


def agregar_filas(registros):
    """Pre-agrega los eventos por llave (la fuente viene evento-por-evento,
    ver docstring). Devuelve (filas_agregadas, n_sin_cruce)."""
    acumulado = {}
    cantidades = defaultdict(int)
    sin_cruce = 0
    for r in registros:
        procesado = procesar_fila(r)
        if procesado is None:
            sin_cruce += 1
            continue
        cod_municipio, tipo_delito, fecha, cantidad, id_ext = procesado
        cantidades[id_ext] += cantidad
        acumulado[id_ext] = (cod_municipio, tipo_delito, fecha)
    filas = [
        {
            "cod_municipio": v[0], "tipo_delito": v[1],
            "fecha_ocurrencia": v[2], "anio_dato": v[2].year,
            "cantidad": cantidades[k], "id_externo": k,
        }
        for k, v in acumulado.items()
    ]
    return filas, sin_cruce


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

        filas_crudas, sin_cruce = agregar_filas(registros)
        filas = [f for f in filas_crudas if f["cod_municipio"] in municipios_bd]
        sin_cruce += sum(f["cantidad"] for f in filas_crudas if f["cod_municipio"] not in municipios_bd)
        casos = sum(f["cantidad"] for f in filas)
        print(f"  Filas agregadas: {len(filas)} (casos: {casos}) | Sin cruce/sin fecha/sin tipo: {sin_cruce}")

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
                "obs": f"Nivel municipio (no barrio), pre-agregado (columna cantidad), tipo_de_hurto normalizado por mojibake en la fuente. {sin_cruce} filas sin cruce a municipio del Valle, sin fecha valida o sin tipo reconocido.",
            })

        total_leidos += len(registros)
        total_cargados += cargados
        total_sin_cruce += sin_cruce
        print(f"  Insertados (protegidos por ON CONFLICT): {cargados}")

    print(f"\n=== TOTAL: leidos {total_leidos} | insertados (intentados) {total_cargados} | sin cruce {total_sin_cruce} ===")


if __name__ == "__main__":
    main()

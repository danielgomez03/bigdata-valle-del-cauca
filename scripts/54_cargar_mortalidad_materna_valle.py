"""
Mortalidad materna del Valle del Cauca (Memoria Maestra v19 -> continuidad,
2026-08-31) -- primera fuente de CAUSAS de muerte del proyecto (hasta ahora
solo existian homicidios y accidentes de transito, de la Policia, sin
causas medicas). Carga a la tabla nueva defuncion_causa (sql/28).

Descarga previa: scripts/descargar_mortalidad_materna_valle.py ->
datos_raw/gobernacion_valle_salud/mortalidad_materna.json (167 filas,
grupo='EMBARAZO PARTO Y PUERPERIO', 2019-2024).

LECCION REUTILIZADA (ya aplicada en scripts 40 y 45): esta fuente es
evento-por-evento SIN columna cantidad -- se verifico antes de cargar que
167 filas resuelven a solo 143 llaves unicas (municipio+anio+tipo+cie10+
sexo+curso_de_vida), es decir 24 colisiones legitimas (muertes distintas
con exactamente los mismos atributos categoricos). Se agrega con
SUM(cantidad) por llave antes de insertar -- NO insertar fila por fila con
ON CONFLICT simple, eso descartaria las 24 colisiones como falsos
duplicados.

Denominador para razon de mortalidad materna (RMM = muertes/nacidos vivos x
100.000): NO se calcula aqui porque no hay nacidos vivos cargados en la BD
(esa fuente exige registro en ANDA/DANE, ver Memoria Maestra). Queda como
conteo absoluto de muertes maternas por municipio/anio; quien calcule RMM
mas adelante debe traer nacidos vivos por separado.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import hashlib
import json
from collections import defaultdict
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "datos_raw/gobernacion_valle_salud/mortalidad_materna.json")

FUENTE = {
    "entidad": "Gobernación del Valle del Cauca",
    "nombre_dataset": "Características demográficas de las defunciones en el Valle del Cauca (mortalidad materna)",
    "url": "https://www.datos.gov.co/Salud-y-Protecci-n-Social/Caracter-sticas-demogr-ficas-de-las-defunciones-e/89ga-8srr",
    "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
    "frecuencia_actualizacion": "anual",
}


def id_externo_de(*partes):
    return hashlib.sha1("|".join(str(p) for p in partes).encode("utf-8")).hexdigest()[:40]


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    with open(ARCHIVO, encoding="utf-8") as f:
        registros = json.load(f)
    print(f"Registros leidos: {len(registros)}")

    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = '76'"
        ))}

    acumulado = {}
    sin_cruce = 0
    for r in registros:
        cod = (r.get("codigo_municipio_residencia") or "").strip()
        if cod not in municipios_bd:
            sin_cruce += 1
            continue
        anio = int(r["anio"])
        tipo = r.get("tipo") or "ND"
        cie10 = r.get("codigo_cie10") or "ND"
        sexo = r.get("sexo") or "ND"
        curso = r.get("curso_de_vida") or "ND"
        subgrupo = r.get("subgrupo") or "ND"
        llave = id_externo_de(cod, anio, tipo, cie10, sexo, curso)
        if llave not in acumulado:
            acumulado[llave] = {
                "cod_municipio": cod, "anio_dato": anio, "tipo": tipo,
                "grupo_diagnostico": r.get("grupo"), "subgrupo_diagnostico": subgrupo[:150],
                "codigo_cie10": cie10, "sexo": sexo, "curso_de_vida": curso[:40],
                "cantidad": 0, "id_externo": llave,
            }
        acumulado[llave]["cantidad"] += 1

    filas = list(acumulado.values())
    print(f"Filas agregadas: {len(filas)} | sin cruce a municipio: {sin_cruce}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for r in filas:
            conn.execute(text("""
                INSERT INTO defuncion_causa
                    (cod_municipio, anio_dato, tipo, grupo_diagnostico, subgrupo_diagnostico,
                     codigo_cie10, sexo, curso_de_vida, cantidad, id_fuente, id_externo)
                VALUES
                    (:cod_municipio, :anio_dato, :tipo, :grupo_diagnostico, :subgrupo_diagnostico,
                     :codigo_cie10, :sexo, :curso_de_vida, :cantidad, :id_fuente, :id_externo)
                ON CONFLICT (id_fuente, id_externo) DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            cargados += 1
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original, registros_leidos, registros_cargados,
                 registros_error, estado, observaciones)
            VALUES (:id_fuente, 'defuncion_causa', :archivo, :leidos, :cargados, :errores, :estado, :obs)
        """), {"id_fuente": id_fuente, "archivo": ARCHIVO, "leidos": len(registros),
               "cargados": cargados, "errores": sin_cruce,
               "estado": "exitoso" if sin_cruce == 0 else "parcial",
               "obs": "Mortalidad materna (grupo EMBARAZO PARTO Y PUERPERIO), agregado por llave (evento-por-evento en la fuente)."})
    print(f"Insertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

"""
Cierre de "salud" del documento fundacional (Memoria Maestra v19 ->
continuidad, 2026-08-31) -- carga del REPS del Ministerio de Salud a
equipamiento_social con cod_municipio (nueva columna, sql/26), llevando
"Salud" de 1/42 a 42/42 municipios del Valle.

Descarga previa: scripts/descargar_reps_valle.py ->
datos_raw/reps_minsalud/reps_valle.json (7.500 sedes).

claseprestador se traduce a tipo con prefijo "Salud - " (mismo patron de
"Seguridad - " del script 41), preservando las 4 categorias de la fuente en
vez de colapsarlas: IPS, Profesional Independiente, Transporte Especial de
Pacientes, Objeto Social Diferente. No se filtra ninguna -- todas son sedes
habilitadas reales, y colapsarlas perderia informacion que alguien podria
querer despues (ej. contar solo IPS para un mapa de "hospitales").

id_externo = codigohabilitacionsede (verificado unico dentro del Valle antes
de descargar, no hace falta hash). municipiosede ya viene en codigo DANE de
5 digitos, cruce directo sin tabla intermedia (a diferencia de SIEDCO/MMV
que traian nombre o DIVIPOLE).

anio_dato: la fuente es un snapshot vigente (fecha_corte_reps trae fecha de
corte del REPS, no fecha de apertura de la sede) -- se usa el anio de la
fecha de corte, no el anio de descarga, para que si se recarga en otra
sesion con un corte mas reciente, ambos snapshots queden distinguibles.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import json
import re
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "datos_raw/reps_minsalud/reps_valle.json")

TIPOS_PRESTADOR = {
    "Instituciones Prestadoras de Servicios de Salud - IPS": "Salud - IPS",
    "Profesional Independiente": "Salud - Profesional Independiente",
    "Transporte Especial de Pacientes": "Salud - Transporte de Pacientes",
    "Objeto Social Diferente a la Prestación de Servicios de Salud": "Salud - Objeto Social Diferente",
}

FUENTE = {
    "entidad": "Ministerio de Salud y Protección Social",
    "nombre_dataset": "Registro Especial de Prestadores y Sedes de Servicios de Salud (REPS)",
    "url": "https://www.datos.gov.co/Salud-y-Protecci-n-Social/Registro-Especial-de-Prestadores-de-Servicios-de-/c36g-9fc2",
    "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
    "frecuencia_actualizacion": "sin_definir",
}


def anio_de_corte(texto):
    """'Fecha corte REPS: Mar 12 2026  3:11PM' -> 2026."""
    m = re.search(r"\b(20\d{2})\b", texto or "")
    return int(m.group(1)) if m else date.today().year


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

    filas = []
    sin_cruce = 0
    tipos_desconocidos = set()
    for r in registros:
        cod_municipio = (r.get("municipiosede") or "").strip()
        if cod_municipio not in municipios_bd:
            sin_cruce += 1
            continue
        tipo_base = TIPOS_PRESTADOR.get(r.get("claseprestador"))
        if tipo_base is None:
            tipos_desconocidos.add(r.get("claseprestador"))
            tipo_base = "Salud - Otro"
        nombre = (r.get("nombresede") or r.get("nombreprestador") or "Sin nombre").strip()
        filas.append({
            "cod_municipio": cod_municipio,
            "tipo": tipo_base,
            "nombre": nombre[:200],
            "anio_dato": anio_de_corte(r.get("fecha_corte_reps")),
            "id_externo": r.get("codigohabilitacionsede"),
        })

    print(f"Con cruce a municipio: {len(filas)} | Sin cruce: {sin_cruce}")
    if tipos_desconocidos:
        print(f"  ADVERTENCIA tipos no mapeados (cargados como 'Salud - Otro'): {tipos_desconocidos}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for r in filas:
            conn.execute(text("""
                INSERT INTO equipamiento_social (cod_municipio, tipo, nombre, anio_dato, id_fuente, id_externo)
                VALUES (:cod_municipio, :tipo, :nombre, :anio_dato, :id_fuente, :id_externo)
                ON CONFLICT (id_fuente, id_externo) DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            cargados += 1

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'equipamiento_social', :archivo, :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": ARCHIVO,
            "leidos": len(registros), "cargados": cargados, "errores": sin_cruce,
            "estado": "exitoso" if sin_cruce == 0 else "parcial",
            "obs": "Nivel municipio via cod_municipio (sql/26). Grano: sede habilitada REPS, sin duplicados verificados.",
        })
    print(f"Insertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

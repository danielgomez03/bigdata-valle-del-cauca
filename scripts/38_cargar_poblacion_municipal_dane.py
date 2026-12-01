"""
Fase de auditoria (demografia censal, a pedido del usuario) -- carga
poblacion_total a nivel MUNICIPIO para los 42 del Valle, cerrando el mismo
patron "Cali-only" que ya se corrigio en seguridad/movilidad/territorial.

Origen: DANE, CNPV 2018, archivo CNPV-2018-VIHOPE-v2.xls (hoja "Población
CNPV 2018"), misma carpeta oficial que ya se uso para NBI
(dane.gov.co/files/censo2018/informacion-tecnica/). VIHOPE = Viviendas,
Hogares y Personas.

Poblacion total = poblacion en hogares particulares + poblacion en LEA
(Lugares Especiales de Alojamiento, ej. carceles, cuarteles, internados) --
se guarda el total, no se desagrega LEA/hogares porque
demografia_socioeconomica.poblacion_total es una sola columna (no hay un
campo para ese detalle, y no amerita otra migracion para 1 variable).

No se cargo la poblacion ajustada por cobertura ni el % de omision censal
(el otro archivo descargado, CNPV-2018-Poblacion-Ajustada-por-Cobertura.xls)
-- son variables demograficas utiles pero secundarias frente al total, y
demografia_socioeconomica no tiene una dimension "zona" (total/cabecera/
resto) como si tiene indicador_socioeconomico -- agregarla habria sido otra
decision de diseno mas alla del quick win pedido. Documentado para retomar
si hace falta.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
from datetime import date

import pandas as pd
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/dane_censo_municipal/CNPV-2018-VIHOPE-v2.xls")
)
HOJA = "Población CNPV 2018"
COD_DEPARTAMENTO_VALLE = "76"
ANIO_DATO = 2018

FUENTE = {
    "entidad": "DANE (Departamento Administrativo Nacional de Estadística)",
    "nombre_dataset": "VIHOPE - Población Total Censada por Municipio (CNPV 2018)",
    "url": "https://www.dane.gov.co/files/censo2018/informacion-tecnica/CNPV-2018-VIHOPE-v2.xls",
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": date(2018, 1, 1),
    "frecuencia_actualizacion": "estatica",
}


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    df = pd.read_excel(ARCHIVO, sheet_name=HOJA, header=None)
    df["codigo_str"] = df[0].astype(str).str.strip()
    valle = df[df["codigo_str"].str.match(r"^76\d{3}$", na=False)].copy()
    print(f"Municipios del Valle en el archivo: {len(valle)}")

    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = :d"
        ), {"d": COD_DEPARTAMENTO_VALLE}).fetchall()}

    valle_match = valle[valle["codigo_str"].isin(municipios_bd)]
    sin_cruce = len(valle) - len(valle_match)
    print(f"Con cruce a municipio: {len(valle_match)} | Sin cruce: {sin_cruce}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for _, r in valle_match.iterrows():
            result = conn.execute(text("""
                INSERT INTO demografia_socioeconomica
                    (cod_municipio, poblacion_total, anio_dato, periodo, id_fuente)
                VALUES (:cod_municipio, :poblacion_total, :anio_dato, 'censo', :id_fuente)
                ON CONFLICT DO NOTHING
            """), {
                "cod_municipio": r["codigo_str"], "poblacion_total": int(r[5]),
                "anio_dato": ANIO_DATO, "id_fuente": id_fuente,
            })
            cargados += result.rowcount

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'demografia_socioeconomica', :archivo,
                 :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": ARCHIVO,
            "leidos": len(valle), "cargados": cargados, "errores": sin_cruce,
            "estado": "exitoso" if sin_cruce == 0 else "parcial",
            "obs": "Poblacion total (hogares particulares + LEA) a nivel municipio, primera carga fuera de Cali.",
        })

    print(f"\nInsertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

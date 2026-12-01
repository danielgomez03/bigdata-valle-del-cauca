"""
Fase B del plan (Memoria Maestra v16 S4) -- Primera carga de
indicador_socioeconomico: NBI (Necesidades Basicas Insatisfechas), DANE,
Censo Nacional de Poblacion y Vivienda 2018, a nivel municipio.

Origen: https://www.dane.gov.co/files/censo2018/informacion-tecnica/CNPV-2018-NBI.xlsx
(enlace publicado en la pagina oficial de NBI del DANE, verificado el
2026-07-15). Hoja "Municipios" -- 1.120 municipios de Colombia, de los cuales
42 son del Valle del Cauca (codigo departamento '76'), cruzando 100% contra
la tabla municipio (los 42 ya cargados desde el geoportal DANE, script 02).

Estructura de la hoja: 3 bloques de 7 columnas cada uno (Total / Cabeceras /
Centros Poblados y Rural Disperso), mismos 7 indicadores en cada bloque
(Prop de Personas en NBI, Prop de Personas en miseria, Componente vivienda,
Componente Servicios, Componente Hacinamiento, Componente Inasistencia,
Componente dependencia economica). Se despivotea a variable/valor con "zona"
(total/cabecera/resto) como dimension adicional -- mismo patron que
demografia_detalle (script 32) pero a nivel municipio.

Limitacion real del dato (no un hueco de esta carga): la pobreza MONETARIA
del DANE (via GEIH) solo se publica a nivel departamento/13 areas
metropolitanas, no por municipio pequeno -- por eso esta carga es solo NBI,
no pobreza monetaria. Documentado en Memoria Maestra v16 S1.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
from datetime import date

import pandas as pd
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/dane_nbi/CNPV-2018-NBI.xlsx")
)
HOJA = "Municipios"
COD_DEPARTAMENTO_VALLE = "76"
ANIO_DATO = 2018
CATEGORIA = "NBI"

FUENTE = {
    "entidad": "DANE (Departamento Administrativo Nacional de Estadística)",
    "nombre_dataset": "Necesidades Básicas Insatisfechas (NBI) - CNPV 2018",
    "url": "https://www.dane.gov.co/files/censo2018/informacion-tecnica/CNPV-2018-NBI.xlsx",
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": date(2018, 1, 1),
    "frecuencia_actualizacion": "estatica",
}

# (indice_columna_0based, zona, variable)
INDICADORES = ["Prop de Personas en NBI (%)", "Prop de Personas en miseria",
               "Componente vivienda", "Componente Servicios",
               "Componente Hacinamiento", "Componente Inasistencia",
               "Componente dependencia económica"]
BLOQUES = [(4, "total"), (11, "cabecera"), (18, "resto")]


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    df = pd.read_excel(ARCHIVO, sheet_name=HOJA, header=None)
    valle = df[df[0].astype(str).str.strip() == COD_DEPARTAMENTO_VALLE].copy()
    print(f"Municipios del Valle en el archivo: {len(valle)}")

    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = :d"
        ), {"d": COD_DEPARTAMENTO_VALLE}).fetchall()}

    filas = []
    for _, row in valle.iterrows():
        cod_municipio = COD_DEPARTAMENTO_VALLE + str(row[2]).strip().zfill(3)
        if cod_municipio not in municipios_bd:
            continue
        for col_inicio, zona in BLOQUES:
            for offset, variable in enumerate(INDICADORES):
                val = row[col_inicio + offset]
                if pd.isna(val):
                    continue
                filas.append({
                    "cod_municipio": cod_municipio, "categoria": CATEGORIA, "zona": zona,
                    "variable": variable, "valor": float(val),
                })

    sin_cruce = len(valle) - len({COD_DEPARTAMENTO_VALLE + str(r).strip().zfill(3) for r in valle[2]} & municipios_bd)
    print(f"Filas variable/valor generadas: {len(filas)} | Municipios sin cruce: {sin_cruce}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for r in filas:
            conn.execute(text("""
                INSERT INTO indicador_socioeconomico
                    (cod_municipio, categoria, zona, variable, valor, anio_dato, id_fuente)
                VALUES
                    (:cod_municipio, :categoria, :zona, :variable, :valor, :anio_dato, :id_fuente)
                ON CONFLICT (cod_municipio, categoria, zona, variable, anio_dato) DO NOTHING
            """), {**r, "anio_dato": ANIO_DATO, "id_fuente": id_fuente})
            cargados += 1

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'indicador_socioeconomico', :archivo,
                 :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": ARCHIVO,
            "leidos": len(valle), "cargados": cargados, "errores": sin_cruce,
            "estado": "exitoso" if sin_cruce == 0 else "parcial",
            "obs": "NBI a nivel municipio, 3 zonas (total/cabecera/resto) x 7 indicadores. "
                   "Primera carga de indicador_socioeconomico (base socioeconomica, antes vacia).",
        })

    print(f"\nInsertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

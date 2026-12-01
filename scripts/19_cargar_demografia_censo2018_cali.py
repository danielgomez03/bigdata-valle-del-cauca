"""
Fase 1 (Capas 3-4) -- Carga de demografia_socioeconomica para Cali, Censo DANE 2018.

Origen: hoja "Barrio Poblacion Censo 2018" del archivo "Informacion Censo 2018
Barrio-comuna.xls" publicado por el Departamento Administrativo de Planeacion
(DAP) de la Alcaldia de Santiago de Cali -- republicacion oficial de resultados
del Censo Nacional de Poblacion y Vivienda 2018 del DANE, desagregados por
"Codigo unico" de barrio (el mismo id_barrio usado en el WFS oficial de
barrios, mc_barrios, que ya se cargo en la tabla barrio via el script 10).

Solo se carga poblacion_total (con id_barrio como llave de cruce). El Censo
DANE 2018 NO capta estrato socioeconomico -- es una variable de facturacion de
servicios publicos definida por Planeacion Municipal/EMCALI, no una variable
censal -- por eso estrato_predominante queda NULL para todas las filas (ya
documentado como columna de diseno, ver sql/05_documentacion_nivel3_20260708.sql
para el caso analogo en otras tablas).

La hoja trae 361 filas de nivel barrio bajo encabezados de "Comuna N" (se
ignoran filas de encabezado TOTAL/Cabecera/Resto/seccion). De esas, 330 cruzan
por codigo contra los 339 barrios de Cali ya cargados (91%, tasa consistente
con el 92.6% de equivalencia_territorial manzana-barrio ya documentado en la
Memoria Maestra). Las 31 sin cruce son casi todas de Comuna 22 (sectores de
"predelimitacion de plan parcial" y zonas de reserva agricola sin poligono
formal de barrio todavia en el WFS oficial) -- no se inventa el cruce, mismo
criterio que las veredas/barrios excluidos en los scripts 17 y 18. Los 9
barrios de la BD sin dato censal son instalaciones no residenciales (Base
Aerea, Plaza de Toros, Ciudad Universitaria, Unidad Deportiva, Industria de
Licores) -- consistente con poblacion censada = 0 o no aplicable ahi.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import re
from datetime import date
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/alcaldia_cali_censo2018/Informacion_Censo_2018_Barrio-comuna.xls")
)
HOJA = "Barrio Poblacion Censo 2018"
COD_MUNICIPIO_CALI = "76001"
ANIO_DATO = 2018

FUENTE = {
    "entidad": "Alcaldía de Santiago de Cali (DAP)",
    "nombre_dataset": "Información Censo 2018 Barrio-comuna",
    "url": (
        "https://www.cali.gov.co/planeacion/publicaciones/144497/"
        "demografia-de-santiago-de-cali/ (archivo: Informacion Censo 2018 "
        "Barrio-comuna.xls, idFile=49670)"
    ),
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": date(2018, 1, 1),
    "frecuencia_actualizacion": "estatica",
}

ENCABEZADOS_IGNORAR = {"TOTAL", "Cabecera", "Resto", "Centro Poblado", "Rural Disperso"}


def leer_censo():
    df = pd.read_excel(ARCHIVO, sheet_name=HOJA, header=None)
    filas = []
    for _, row in df.iterrows():
        c0, c1, c2 = row[0], row[1], row[2]
        if isinstance(c0, str) and re.match(r"^(Comuna|Corregimiento)\s", c0.strip(), re.IGNORECASE):
            continue
        if isinstance(c0, str) and c0.strip() in ENCABEZADOS_IGNORAR:
            continue

        codigo = None
        if isinstance(c0, (int, float)) and not pd.isna(c0):
            codigo = str(int(c0)).zfill(4)
        elif isinstance(c0, str) and re.match(r"^\d+$", c0.strip()):
            codigo = c0.strip().zfill(4)

        if codigo is not None and isinstance(c1, str) and c1.strip() and pd.notna(c2):
            filas.append({
                "cod_barrio": COD_MUNICIPIO_CALI + codigo,
                "nombre": c1.strip(),
                "poblacion_total": int(c2),
            })
    return pd.DataFrame(filas)


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    censo = leer_censo()
    print(f"Filas de barrio parseadas del Excel: {len(censo)}")

    with engine.begin() as conn:
        barrios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_barrio FROM barrio WHERE cod_municipio = :m"
        ), {"m": COD_MUNICIPIO_CALI}).fetchall()}

    sin_match = censo[~censo["cod_barrio"].isin(barrios_bd)]
    censo_match = censo[censo["cod_barrio"].isin(barrios_bd)]
    print(f"Con cruce a barrio: {len(censo_match)} | Sin cruce (no cargados): {len(sin_match)}")

    cargados = 0
    errores = 0
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)

        for _, r in censo_match.iterrows():
            try:
                conn.execute(text("""
                    INSERT INTO demografia_socioeconomica
                        (cod_barrio, poblacion_total, anio_dato, periodo, id_fuente)
                    VALUES
                        (:cod_barrio, :poblacion_total, :anio_dato, 'censo', :id_fuente)
                    ON CONFLICT (cod_barrio, anio_dato) DO NOTHING
                """), {
                    "cod_barrio": r["cod_barrio"], "poblacion_total": r["poblacion_total"],
                    "anio_dato": ANIO_DATO, "id_fuente": id_fuente,
                })
                cargados += 1
            except Exception as e:
                errores += 1
                print(f"  error en {r['cod_barrio']} ({r['nombre']}): {e}")

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'demografia_socioeconomica', :archivo,
                 :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": ARCHIVO,
            "leidos": len(censo), "cargados": cargados, "errores": errores,
            "estado": "exitoso" if errores == 0 else "parcial",
            "obs": f"{len(sin_match)} filas sin cruce a barrio (fuera de la capa oficial de barrios), no cargadas.",
        })

    print(f"\nCargados: {cargados} | Errores: {errores}")
    print("\nSin cruce (primeras 10, para referencia):")
    print(sin_match[["cod_barrio", "nombre", "poblacion_total"]].head(10).to_string())


if __name__ == "__main__":
    main()

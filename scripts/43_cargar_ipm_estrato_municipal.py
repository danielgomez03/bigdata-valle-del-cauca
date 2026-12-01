"""
Base 3 (socioeconomica) del documento fundacional (Memoria Maestra v19) --
dos cargas a indicador_socioeconomico, ambas a nivel municipio para los 42
del Valle:

1. IPM (Indice de Pobreza Multidimensional de fuente censal, DANE CNPV 2018)
   -- el anexo oficial anexo-censal-pobreza-municipal-2018.xlsx:
   - Hoja '4_IPM Mpio dominios': incidencia IPM total / cabeceras / centros
     poblados-rural disperso -> zona 'total'/'cabecera'/'resto' (mismos
     valores de zona que ya usa el NBI en esta tabla).
   - Hoja '6_Privaciones IPM Dpt-Mpio': % de hogares con cada una de las 15
     privaciones (analfabetismo, bajo logro educativo, hacinamiento, etc.),
     zona 'total'. (La hoja 8 con privaciones x dominio queda sin cargar --
     misma info desagregada, se puede anadir despues si hace falta.)
   La hoja '2_IPM Mpio y Dpt' es un subconjunto de la 4 (solo el total), no
   se carga. Los ID ya son codigos DANE de 5 digitos.

2. Estratificacion de viviendas (% por estrato 0-6 + sin informacion),
   CNPV 2018 -- CSV estatico del visor del DANE
   (app/data/csv/cv/viviendas/estrato/estrato_1.csv, descubierto junto con
   los demas archivos del script 42). Es el %(de viviendas) que declara cada
   estrato en el censo, no la estratificacion oficial predio a predio de
   cada alcaldia -- se documenta en la variable. zona 'total'.
   OJO parseo: el CSV trae el departamento como ULTIMO campo con comas sin
   comillas -- parseo posicional desde la izquierda (leccion del script 42).

Idempotencia: indice unico uq_indsoc_municipio_cat_zona_var_anio
(cod_municipio, categoria, zona, variable, anio_dato) + ON CONFLICT DO
NOTHING (mismo mecanismo del NBI, script 33).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import csv
from datetime import date

import openpyxl
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

XLSX_IPM = str(ROOT / "datos_raw/dane_ipm/anexo-censal-pobreza-municipal-2018.xlsx")
CSV_ESTRATO = str(ROOT / "datos_raw/dane_cnpv_visor/csv/estrato_1.csv")
ANIO = 2018

FUENTE_IPM = {
    "entidad": "DANE - Censo Nacional de Población y Vivienda 2018",
    "nombre_dataset": "Medida de pobreza multidimensional (IPM) de fuente censal - anexo municipal",
    "url": "https://www.dane.gov.co/files/investigaciones/condiciones_vida/pobreza/2018/informacion-censal/anexo-censal-pobreza-municipal-2018.xlsx",
    "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
    "frecuencia_actualizacion": "sin_definir",
}
FUENTE_ESTRATO = {
    "entidad": "DANE - Censo Nacional de Población y Vivienda 2018",
    "nombre_dataset": "CNPV 2018 - Viviendas por estrato declarado (visor ¿Cuántos somos?)",
    "url": "https://sitios.dane.gov.co/cnpv/app/data/csv/cv/viviendas/estrato/estrato_1.csv",
    "confiabilidad": "alta", "fecha_descarga": date.today(), "fecha_dato": None,
    "frecuencia_actualizacion": "sin_definir",
}


def a_num(v):
    try:
        return float(str(v).strip().replace(",", ""))
    except (ValueError, TypeError):
        return None


def obtener_o_insertar_fuente(conn, fuente):
    return registrar_fuente(conn, fuente)


def cargar(filas, fuente, etiqueta, obs):
    print(f"\n--- {etiqueta}: {len(filas)} filas ---")
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn, fuente)
        cargados = 0
        for r in filas:
            conn.execute(text("""
                INSERT INTO indicador_socioeconomico
                    (cod_municipio, categoria, zona, variable, valor, anio_dato, id_fuente)
                VALUES
                    (:cod_municipio, :categoria, :zona, :variable, :valor, :anio_dato, :id_fuente)
                ON CONFLICT DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            cargados += 1
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'indicador_socioeconomico', :archivo, :leidos, :cargados, 0, 'exitoso', :obs)
        """), {"id_fuente": id_fuente, "archivo": etiqueta,
               "leidos": len(filas), "cargados": cargados, "obs": obs})
    print(f"  Insertados (protegidos por ON CONFLICT): {cargados}")


def filas_ipm(municipios_bd):
    wb = openpyxl.load_workbook(XLSX_IPM, read_only=True)
    out = []

    # Hoja 4: IPM por dominio (total / cabecera / resto)
    ws = wb["4_IPM Mpio dominios"]
    ZONAS = [("IPM", "total", 2), ("IPM", "cabecera", 3), ("IPM", "resto", 4)]
    for row in ws.iter_rows(min_row=2, values_only=True):
        cod = str(row[0] or "").strip()
        if cod not in municipios_bd:
            continue
        for categoria, zona, idx in ZONAS:
            v = a_num(row[idx])
            if v is None:
                continue
            out.append({"cod_municipio": cod, "categoria": categoria, "zona": zona,
                        "variable": "Incidencia IPM (% de hogares en pobreza multidimensional)",
                        "valor": v, "anio_dato": ANIO})

    # Hoja 6: 15 privaciones (encabezado real en fila 2, datos desde fila 3)
    ws = wb["6_Privaciones IPM Dpt-Mpio"]
    filas_iter = ws.iter_rows(min_row=2, values_only=True)
    encabezado = [str(v).strip() if v else "" for v in next(filas_iter)]
    privaciones = encabezado[2:]
    for row in filas_iter:
        cod = str(row[0] or "").strip()
        if cod not in municipios_bd:
            continue
        for i, priv in enumerate(privaciones):
            v = a_num(row[2 + i])
            if v is None or not priv:
                continue
            out.append({"cod_municipio": cod, "categoria": "IPM - Privaciones", "zona": "total",
                        "variable": f"{priv} (% de hogares con la privación)"[:150],
                        "valor": v, "anio_dato": ANIO})
    return out


def filas_estrato(municipios_bd):
    with open(CSV_ESTRATO, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.reader(f))
    encabezado = [h.strip() for h in filas[0]]
    variables = encabezado[1:9]  # Estrato 0..6 + No sabe - No Informa
    out = []
    for f_ in filas[1:]:
        if len(f_) < 10:
            continue
        div = f_[9].strip()
        if div not in municipios_bd:
            continue
        if f_[0].strip() != "Total":
            continue
        for i, var in enumerate(variables):
            v = a_num(f_[1 + i])
            if v is None:
                continue
            out.append({"cod_municipio": div,
                        "categoria": "Estratificación de viviendas (autodeclarada CNPV)",
                        "zona": "total", "variable": var, "valor": v, "anio_dato": ANIO})
    return out


def main():
    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = '76'"
        ))}

    ipm = filas_ipm(municipios_bd)
    munis_ipm = {r["cod_municipio"] for r in ipm}
    cargar(ipm, FUENTE_IPM, "anexo-censal-pobreza-municipal-2018.xlsx (hojas 4 y 6)",
           f"IPM incidencia por zona (total/cabecera/resto) + 15 privaciones. {len(munis_ipm)} municipios.")

    est = filas_estrato(municipios_bd)
    munis_est = {r["cod_municipio"] for r in est}
    cargar(est, FUENTE_ESTRATO, "estrato_1.csv (visor CNPV)",
           f"Porcentaje de viviendas por estrato declarado en el censo (no es la estratificación oficial predio a predio). {len(munis_est)} municipios.")


if __name__ == "__main__":
    main()

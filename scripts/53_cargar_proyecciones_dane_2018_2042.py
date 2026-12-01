# -*- coding: utf-8 -*-
"""
Proyecciones de poblacion DANE 2018-2042 (Memoria Maestra v19 -> continuidad,
2026-08-31) -- extiende la piramide poblacional de demografia_detalle mas
alla del censo 2018 (unico anio que habia hasta ahora para el "presente/
futuro"; los otros 3 censos historicos 1985/1993/2005 quedan igual).

Fuente: DANE, archivo nacional unico "Serie municipal de poblacion por area,
sexo y edad 2018-2042" (PPED-AreaSexoEdadMun-2018-2042_VP.xlsx, ~131 MB,
84.245 filas para TODO el pais). Hoja real: "PobMunicipalxAreaSexoEdad".

Estructura de columnas (mapeada manualmente antes de escribir este script,
NO esta documentada en una fila de encabezado simple -- son 2 filas de
encabezado fusionadas):
  col 0-5: DP, DPNOM, MPIO (codigo DANE municipio, 5 digitos -- pese al
    nombre de columna "DPMP", la columna 3 es en realidad el NOMBRE del
    municipio, no un codigo), ANO, AREA GEOGRAFICA.
  col 6-8: TOTAL / Hombres / Mujeres (poblacion total de esa fila).
  col 9-109: bloque HOMBRES, 101 columnas de edad simple (0 a 100+ anios).
  col 110-210: bloque MUJERES, mismo patron.
  col 211-311: bloque TOTAL (AMBOS SEXOS), mismo patron (no se usa aqui,
    se puede derivar sumando hombres+mujeres si hiciera falta).

AREA GEOGRAFICA trae 3 filas por municipio/anio (Cabecera Municipal, Centros
Poblados y Rural Disperso, Total) -- se carga SOLO "Total" para que la
serie sea comparable con la piramide censal existente (que no tiene split
rural/urbano). El split rural/urbano queda en el Excel crudo por si se
necesita despues.

Transformacion: se agregan las 101 edades simples a los mismos 21 grupos
quinquenales que ya usa demografia_detalle (0-4, 5-9, ..., 95-99, 100+),
para que ambas series (censo historico y proyeccion) sean directamente
comparables/graficables juntas.

Categoria nueva (deliberadamente distinta a la censal, que es EN
PORCENTAJE): "Grupo de edad quinquenal (proyección DANE, población)" --
aqui el valor es POBLACION ABSOLUTA, no porcentaje, para no mezclar
unidades bajo el mismo nombre de categoria.

HALLAZGO IMPORTANTE (verificado tras cargar, antes de dar el dato por
bueno): la poblacion 2018 de Cali segun esta serie es 2.227.649, MAYOR que
el censo bruto ya cargado en demografia_socioeconomica (1.822.869,
CNPV-2018-VIHOPE-v2.xls, script 38). No es un bug de esta carga -- el DANE
publica DOS poblaciones 2018 distintas: la CENSADA (conteo bruto, con
subregistro conocido) y la CONCILIADA/PROYECTADA (ajustada por omision
censal, la que usa el Estado para SGP y demas). Este archivo es
explicitamente la serie conciliada. NO sumar ni comparar directamente estas
dos fuentes de poblacion sin tener esto en cuenta -- estan documentadas bajo
categorias distintas a proposito para evitar la mezcla accidental.

Filtra DP='76' (Valle) desde el streaming del archivo -- nunca se carga a
memoria las filas de otros departamentos.
"""
from bigdata_common import ROOT  # noqa: E402
import openpyxl
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = str(ROOT / "datos_raw/dane_proyecciones/PPED-AreaSexoEdadMun-2018-2042_VP.xlsx")
HOJA = "PobMunicipalxÁreaSexoEdad"
CATEGORIA = "Grupo de edad quinquenal (proyección DANE, población)"

COL_DP, COL_MPIO, COL_ANIO, COL_AREA = 0, 2, 4, 5
INICIO_HOMBRES = 9
INICIO_MUJERES = 110

GRUPOS = [(f"{i}-{i+4}", i, i + 4) for i in range(0, 100, 5)]  # 0-4 ... 95-99
# el ultimo grupo (95-99) se recorta a 95-99 real (5 columnas); el 100+ es aparte
GRUPOS[-1] = ("95-99", 95, 99)


def grupos_de(base_col, fila):
    """Devuelve {grupo: suma} para un bloque de 101 columnas de edad simple
    empezando en base_col (edad 0) hasta base_col+100 (edad 100+)."""
    out = {}
    for nombre, ini, fin in GRUPOS:
        vals = fila[base_col + ini: base_col + fin + 1]
        out[nombre] = sum(v for v in vals if v is not None)
    out["100+"] = fila[base_col + 100] or 0
    return out


def obtener_o_insertar_fuente(conn):
    fuente = {
        "entidad": "DANE - Proyecciones y Retroproyecciones de Población",
        "nombre_dataset": "Serie municipal de población por área, sexo y edad 2018-2042",
        "url": "https://www.dane.gov.co/files/censo2018/proyecciones-de-poblacion/Municipal/PPED-AreaSexoEdadMun-2018-2042_VP.xlsx",
    }
    row = conn.execute(text("""
        SELECT id_fuente FROM fuente_dato WHERE entidad = :entidad AND nombre_dataset = :nombre_dataset
    """), fuente).fetchone()
    if row:
        print(f"  [fuente_dato] ya existe -> id_fuente={row[0]}")
        return row[0]
    from datetime import date
    id_f = conn.execute(text("""
        INSERT INTO fuente_dato
            (entidad, nombre_dataset, url, confiabilidad, fecha_descarga, fecha_dato, frecuencia_actualizacion)
        VALUES (:entidad, :nombre_dataset, :url, 'alta', :hoy, NULL, 'sin_definir')
        RETURNING id_fuente
    """), {**fuente, "hoy": date.today()}).fetchone()[0]
    print(f"  [fuente_dato] creada -> id_fuente={id_f}")
    return id_f


def main():
    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = '76'"
        ))}

    print("Abriendo Excel (131 MB, streaming)...")
    wb = openpyxl.load_workbook(ARCHIVO, read_only=True)
    ws = wb[HOJA]

    filas = []
    leidas_valle = 0
    for fila in ws.iter_rows(min_row=10, values_only=True):
        if fila[COL_DP] != "76":
            continue
        if fila[COL_AREA] != "Total":
            continue
        leidas_valle += 1
        cod_municipio = str(fila[COL_MPIO]).strip()
        if cod_municipio not in municipios_bd:
            continue
        anio = int(fila[COL_ANIO])
        hombres = grupos_de(INICIO_HOMBRES, fila)
        mujeres = grupos_de(INICIO_MUJERES, fila)
        for grupo, valor in hombres.items():
            filas.append({"cod_municipio": cod_municipio, "categoria": CATEGORIA,
                          "sexo": "hombres", "variable": grupo, "valor": valor, "anio_dato": anio})
        for grupo, valor in mujeres.items():
            filas.append({"cod_municipio": cod_municipio, "categoria": CATEGORIA,
                          "sexo": "mujeres", "variable": grupo, "valor": valor, "anio_dato": anio})
    wb.close()

    print(f"Filas Valle (municipio x año x área=Total) leídas: {leidas_valle}")
    print(f"Filas a insertar (hombres+mujeres x 21 grupos): {len(filas)}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for r in filas:
            conn.execute(text("""
                INSERT INTO demografia_detalle (cod_municipio, categoria, sexo, variable, valor, anio_dato, id_fuente)
                VALUES (:cod_municipio, :categoria, :sexo, :variable, :valor, :anio_dato, :id_fuente)
                ON CONFLICT DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            cargados += 1
        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original, registros_leidos, registros_cargados,
                 registros_error, estado, observaciones)
            VALUES (:id_fuente, 'demografia_detalle', :archivo, :leidos, :cargados, 0, 'exitoso', :obs)
        """), {"id_fuente": id_fuente, "archivo": ARCHIVO, "leidos": leidas_valle, "cargados": cargados,
               "obs": "Proyecciones 2018-2042, área=Total, agregado a grupos quinquenales, población absoluta (no %)."})
    print(f"Insertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

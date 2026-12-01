"""
Fase A del plan (Memoria Maestra v16 S4) -- Carga de demografia_detalle para
Cali con las 15 hojas del Excel censal 2018 que demografia_socioeconomica
(script 19) no cubre (esa solo cargo "Barrio Poblacion Censo 2018" ->
poblacion_total). Quedan sin cargar 2 hojas de poblacion agregada a nivel
ciudad completa (1985-2017, 2018-2035) -- no tienen desagregacion por barrio,
no aplican a este modelo (no se inventa un cod_barrio ficticio).

Mismo archivo que script 19: datos_raw/alcaldia_cali_censo2018/
Informacion_Censo_2018_Barrio-comuna.xls.

Deteccion de filas de barrio: identica a script 19 (columna 0 = codigo
numerico de barrio dentro de la comuna, columna 1 = nombre del barrio; se
saltan filas de encabezado "Comuna N"/"Corregimiento N" y TOTAL/Cabecera/
Resto/Centro Poblado/Rural Disperso). No se hardcodea una fila de inicio de
datos porque el numero de filas de encabezado varia por hoja (algunas traen
2 niveles de encabezado con subcategorias, otras solo 1) -- se escanea toda
la hoja y el mismo filtro descarta lo que no es una fila de barrio real.

Encabezados: cada hoja tiene una fila "ancla" (columna 1 contiene el texto
"Barrio" -- ej. "Barrio, Urbanizacion o Sector") que marca donde empiezan los
nombres de columna. La fila ancla trae las categorias de grupo (con celdas
combinadas -- se propagan hacia adelante con ffill), la fila siguiente trae
las subcategorias. variable = "<grupo> - <subcategoria>" cuando ambas existen
y difieren, o solo una de las dos cuando la otra esta vacia/es igual.

Encabezados con celdas verdaderamente vacias (columnas separadoras entre
grupos, sin subcategoria) generan una entrada en el diccionario de variables
pero nunca producen filas de datos porque su valor siempre es NaN en las
filas reales -- no requieren limpieza aparte.

sexo: 3 hojas (Quinquenales, Parentesco Jefe) vienen en variantes Total/H/M
como hojas separadas -- se mapean a la columna sexo en vez de meter "hombres"/
"mujeres" en el texto de variable, para que las consultas puedan filtrar por
sexo sin parsear texto.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import re
from datetime import date

import pandas as pd
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/alcaldia_cali_censo2018/Informacion_Censo_2018_Barrio-comuna.xls")
)
COD_MUNICIPIO_CALI = "76001"
ANIO_DATO = 2018
ENCABEZADOS_IGNORAR = {"TOTAL", "Cabecera", "Resto", "Centro Poblado", "Rural Disperso"}

FUENTE = {
    "entidad": "Alcaldía de Santiago de Cali (DAP)",
    "nombre_dataset": "Información Censo 2018 Barrio-comuna - Detalle (17 hojas)",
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

# hoja -> (categoria, sexo)
HOJAS = {
    "Barrio Quinquenales 2018":        ("Grupo de edad quinquenal", "total"),
    "Barrio Quinquenales 2018 H":      ("Grupo de edad quinquenal", "hombres"),
    "Barrio Quinquenales 2018 M":      ("Grupo de edad quinquenal", "mujeres"),
    "Barrio etnico 2018":              ("Autoreconocimiento étnico", "total"),
    "Barrio Limitaciones 2018":        ("Limitaciones / discapacidad", "total"),
    "Barrio Sabe leer 2018":           ("Alfabetismo", "total"),
    "Barrio Asiste educacion 2018":    ("Asistencia escolar", "total"),
    "Barrio Nivel y años aprob 2018":  ("Nivel educativo alcanzado", "total"),
    "Barrio Tipo estudios curso 2018": ("Tipo de estudios en curso", "total"),
    "Barrio Vivienda 2018":            ("Vivienda", "total"),
    "Barrio Clase trabajo 2018":       ("Clase de trabajo", "total"),
    "Barrio Estado conyugal 2018":     ("Estado conyugal", "total"),
    "Barrio Parentesco Jefe 2018":     ("Parentesco con jefe de hogar", "total"),
    "Barrio Parentesco Jefe 2018H":    ("Parentesco con jefe de hogar", "hombres"),
    "Barrio Parentesco Jefe 2018M":    ("Parentesco con jefe de hogar", "mujeres"),
}


def encontrar_ancla(raw):
    for i in range(min(15, len(raw))):
        c1 = raw.iloc[i, 1]
        if isinstance(c1, str) and "barrio" in c1.lower():
            return i
    raise ValueError("no se encontro fila ancla de encabezado")


def construir_variables(raw, ancla, col_inicio=2):
    fila_grupo = raw.iloc[ancla].ffill()
    fila_sub = raw.iloc[ancla + 1]
    variables = {}
    for col in range(col_inicio, raw.shape[1]):
        grupo_s = str(fila_grupo[col]).strip() if pd.notna(fila_grupo[col]) else ""
        sub_s = str(fila_sub[col]).strip() if pd.notna(fila_sub[col]) else ""
        if not sub_s and not grupo_s:
            continue
        if not sub_s:
            label = grupo_s
        elif not grupo_s or grupo_s == sub_s:
            label = sub_s
        else:
            label = f"{grupo_s} - {sub_s}"
        variables[col] = label[:250]
    return variables


def leer_hoja(hoja):
    raw = pd.read_excel(ARCHIVO, sheet_name=hoja, header=None)
    ancla = encontrar_ancla(raw)
    variables = construir_variables(raw, ancla)

    filas = []
    for idx in range(ancla, len(raw)):
        row = raw.iloc[idx]
        c0, c1 = row[0], row[1]
        if isinstance(c0, str) and re.match(r"^(Comuna|Corregimiento)\s", c0.strip(), re.IGNORECASE):
            continue
        if isinstance(c0, str) and c0.strip() in ENCABEZADOS_IGNORAR:
            continue

        codigo = None
        if isinstance(c0, (int, float)) and not pd.isna(c0):
            codigo = str(int(c0)).zfill(4)
        elif isinstance(c0, str) and re.match(r"^\d+$", c0.strip()):
            codigo = c0.strip().zfill(4)

        if codigo is None or not isinstance(c1, str) or not c1.strip():
            continue

        cod_barrio = COD_MUNICIPIO_CALI + codigo
        for col, label in variables.items():
            val = row[col]
            if pd.isna(val):
                continue
            filas.append({"cod_barrio": cod_barrio, "variable": label, "valor": float(val)})

    return pd.DataFrame(filas)


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    with engine.begin() as conn:
        barrios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_barrio FROM barrio WHERE cod_municipio = :m"
        ), {"m": COD_MUNICIPIO_CALI}).fetchall()}
        id_fuente = obtener_o_insertar_fuente(conn)

    total_leidas = 0
    total_cargadas = 0
    total_sin_cruce = 0

    for hoja, (categoria, sexo) in HOJAS.items():
        print(f"\n--- {hoja} (categoria={categoria!r}, sexo={sexo}) ---")
        df = leer_hoja(hoja)
        df_match = df[df["cod_barrio"].isin(barrios_bd)]
        sin_cruce = len(df) - len(df_match)
        print(f"  Filas leidas: {len(df)} | Con cruce a barrio: {len(df_match)} | Sin cruce: {sin_cruce}")

        cargados = 0
        with engine.begin() as conn:
            for _, r in df_match.iterrows():
                conn.execute(text("""
                    INSERT INTO demografia_detalle
                        (cod_barrio, categoria, sexo, variable, valor, anio_dato, id_fuente)
                    VALUES
                        (:cod_barrio, :categoria, :sexo, :variable, :valor, :anio_dato, :id_fuente)
                    ON CONFLICT (cod_barrio, categoria, sexo, variable, anio_dato) DO NOTHING
                """), {
                    "cod_barrio": r["cod_barrio"], "categoria": categoria, "sexo": sexo,
                    "variable": r["variable"], "valor": r["valor"],
                    "anio_dato": ANIO_DATO, "id_fuente": id_fuente,
                })
                cargados += 1

            conn.execute(text("""
                INSERT INTO log_carga
                    (id_fuente, tabla_destino, archivo_original,
                     registros_leidos, registros_cargados, registros_error, estado, observaciones)
                VALUES
                    (:id_fuente, 'demografia_detalle', :archivo,
                     :leidos, :cargados, :errores, :estado, :obs)
            """), {
                "id_fuente": id_fuente, "archivo": f"{ARCHIVO} [{hoja}]",
                "leidos": len(df), "cargados": cargados, "errores": sin_cruce,
                "estado": "exitoso" if sin_cruce == 0 else "parcial",
                "obs": f"Hoja '{hoja}' -> categoria={categoria}, sexo={sexo}. {sin_cruce} filas sin cruce a barrio.",
            })

        total_leidas += len(df)
        total_cargadas += cargados
        total_sin_cruce += sin_cruce
        print(f"  Insertados (protegidos por ON CONFLICT): {cargados}")

    print(f"\n=== TOTAL: leidas {total_leidas} | insertadas (intentadas) {total_cargadas} | sin cruce {total_sin_cruce} ===")


if __name__ == "__main__":
    main()

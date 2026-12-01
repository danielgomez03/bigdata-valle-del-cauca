"""
Cierre de la base 2 (demografica) a nivel municipio (Memoria Maestra v19) --
El visor CNPV del DANE (sitios.dane.gov.co/cnpv), ademas de la piramide
poblacional ya cargada (script 39), sirve por debajo JSONs y CSVs estaticos
con MUCHAS mas tematicas por divipola, descubiertos en esta sesion leyendo
el bundle JS de la SPA (app/min/visorCE.min.js) en vez de navegar la UI:
vivienda, hogares, migracion, alfabetismo, estado civil, jefatura de hogar,
fuente de agua, servicio sanitario y mortalidad -- todas con los 42
municipios del Valle (verificado antes de cargar).

Con esto, las variables de la base demografica del documento fundacional
(hogares, vivienda, servicios publicos, educacion/alfabetismo, migracion)
dejan de ser Cali-only. El detalle fino por BARRIO sigue siendo solo de Cali
(Excel de la Alcaldia, sin equivalente municipal).

Todo va a demografia_detalle con cod_municipio (cod_barrio NULL), patron
categoria/sexo/variable/valor. Los valores son PORCENTAJES del total
censado en cada municipio (asi los publica el visor), salvo la categoria
"Hogares y viviendas (conteo)" que son conteos absolutos.

Detalles de parseo aprendidos de las muestras:
  - CSVs del visor: la mayoria utf-8-sig, pero alf_sex.csv es latin-1.
    El ultimo campo (departamento) puede traer comas SIN comillas
    (p.ej. "Archipielago de San Andres, Providencia...") -- se parsea
    posicionalmente desde la izquierda, nunca con DictReader a ciegas.
  - vihopeclase.json: las llaves traen NBSP (\\xa0) en vez de espacios.
  - hogares_x_vivienda.csv trae 2005 Y 2018 (dos anio_dato por variable) y
    valores con espacios (' 98.2 ').
  - Los archivos *_mun de migracion usan divi_mun (5 digitos); los JSON de
    vivienda usan divipola entera (int, 5 digitos para municipio).

Idempotencia: indice unico parcial uq_demodet_municipio_cat_sexo_var_anio
(cod_municipio, categoria, sexo, variable, anio_dato) WHERE cod_barrio IS
NULL + ON CONFLICT DO NOTHING (mismo mecanismo del script 39).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import csv
import json
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

BASE_JSON = str(ROOT / "datos_raw/dane_cnpv_visor")
BASE_CSV = rf"{BASE_JSON}\csv"
ANIO_CENSO = 2018
URL_VISOR = "https://sitios.dane.gov.co/cnpv/ (archivos estáticos app/data/, ver docstring)"

FUENTE = {
    "entidad": "DANE - Censo Nacional de Población y Vivienda 2018",
    "nombre_dataset": "CNPV 2018 - Temáticas municipales del visor ¿Cuántos somos? (vivienda, hogares, migración, alfabetismo, estado civil, agua, sanitario, mortalidad)",
    "url": URL_VISOR,
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": None,  # la columna es date; el 2018 censal queda en anio_dato de cada fila
    "frecuencia_actualizacion": "sin_definir",
}


def limpiar(s):
    """Normaliza NBSP y espacios."""
    return str(s).replace("\xa0", " ").strip()


def a_num(v):
    try:
        return float(limpiar(v).replace(",", ""))
    except (ValueError, TypeError):
        return None


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def leer_json(nombre):
    with open(f"{BASE_JSON}\\{nombre}", encoding="utf-8") as f:
        return json.load(f)


def leer_csv_posicional(nombre, encoding="utf-8-sig"):
    """Devuelve (encabezados, filas) parseando posicionalmente (el ultimo
    campo puede traer comas sin comillas -- solo es seguro indexar desde la
    izquierda)."""
    with open(f"{BASE_CSV}\\{nombre}", encoding=encoding, newline="") as f:
        filas = list(csv.reader(f))
    return [limpiar(h) for h in filas[0]], filas[1:]


def filas_valle_json(data, campo_divipola="divipola"):
    for r in data:
        div = str(r.get(campo_divipola, "")).strip()
        if len(div) == 5 and div.startswith("76"):
            yield div, r


def generar_filas(municipios_bd):
    """Genera dicts para demografia_detalle. sexo in (total|hombres|mujeres)."""
    out = []

    def add(cod_mun, categoria, sexo, variable, valor, anio=ANIO_CENSO):
        if valor is None or cod_mun not in municipios_bd:
            return
        out.append({
            "cod_municipio": cod_mun, "categoria": categoria[:100], "sexo": sexo,
            "variable": limpiar(variable)[:150], "valor": valor, "anio_dato": anio,
        })

    # ---------- JSONs ----------
    # 1. Tipo de vivienda (%)
    for div, r in filas_valle_json(leer_json("cv_viviendas_tipo_vivienda.json")):
        for k, v in r.items():
            if k == "divipola":
                continue
            add(div, "Vivienda (% por tipo)", "total", k, a_num(v))

    # 2-3. Totales (conteos)
    for archivo, variable in [
        ("cv_viviendas_total_hogares.json", "Total hogares"),
        ("cv_viviendas_total_viviendas_ocup.json", "Total viviendas ocupadas"),
    ]:
        for div, r in filas_valle_json(leer_json(archivo)):
            add(div, "Hogares y viviendas (conteo)", "total", variable, a_num(r.get("valor")))

    # 4. VIHOPE por clase (conteos; llaves con NBSP)
    for div, r in filas_valle_json(leer_json("de_viviendas_vihopeclase.json")):
        for k, v in r.items():
            if k == "divipola":
                continue
            add(div, "Hogares y viviendas (conteo)", "total", limpiar(k), a_num(v))

    # 5. Migracion (3 ventanas, % ; archivos *_mun con divi_mun)
    VENTANAS = [
        ("de_migracion_lugar_nac2018_mun.json", "Migración - Lugar de nacimiento (%)"),
        ("de_migracion_lugar_nac12meses_mun.json", "Migración - Residencia hace 12 meses (%)"),
        ("de_migracion_lugar_nac5meses_mun.json", "Migración - Residencia hace 5 años (%)"),
    ]
    ETIQUETAS_MIG = {
        "En_este_municipio": "En este municipio",
        "otro_municipio": "Otro municipio colombiano",
        "otro_pais": "Otro país",
        "No_informa": "No informa",
        "% No habia nacido": "No había nacido",
    }
    for archivo, categoria in VENTANAS:
        for r in leer_json(archivo):
            div = str(r.get("divi_mun", "")).strip()
            if not (len(div) == 5 and div.startswith("76")):
                continue
            for k, etiqueta in ETIQUETAS_MIG.items():
                if k in r:
                    add(div, categoria, "total", etiqueta, a_num(r[k]))

    # ---------- CSVs ----------
    # 6. Alfabetismo por sexo (latin-1; categoria=Hombre/Mujer/Total)
    hdr, filas = leer_csv_posicional("alf_sex.csv", encoding="latin-1")
    SEXOS = {"Hombre": "hombres", "Mujer": "mujeres", "Total": "total"}
    for f in filas:
        if len(f) < 5:
            continue
        div = f[4].strip()
        if not (len(div) == 5 and div.startswith("76")):
            continue
        sexo = SEXOS.get(limpiar(f[0]))
        if not sexo:
            continue
        add(div, "Alfabetismo (%)", sexo, "Saben leer y escribir", a_num(f[1]))
        add(div, "Alfabetismo (%)", sexo, "No saben leer ni escribir", a_num(f[2]))

    # 7. Estado civil (% por grupo de edad; divipola,departamento,categoria,3 grupos)
    hdr, filas = leer_csv_posicional("est_civ_total_60_max.csv")
    grupos = hdr[3:6]  # '10-14 años', '15-59 Años', '60 y más años'
    for f in filas:
        if len(f) < 6:
            continue
        div = f[0].strip()
        if not (len(div) == 5 and div.startswith("76")):
            continue
        estado = limpiar(f[2])
        for i, grupo in enumerate(grupos):
            add(div, "Estado civil (% por grupo de edad)", "total",
                f"{estado} - {grupo}", a_num(f[3 + i]))

    # 8. Hogares por vivienda (%, 2005 y 2018)
    hdr, filas = leer_csv_posicional("hogares_x_vivienda.csv")
    for f in filas:
        if len(f) < 4:
            continue
        div = f[3].strip()
        if not (len(div) == 5 and div.startswith("76")):
            continue
        variable = limpiar(f[0])
        add(div, "Hogares por vivienda (%)", "total", variable, a_num(f[1]), anio=2005)
        add(div, "Hogares por vivienda (%)", "total", variable, a_num(f[2]), anio=2018)

    # 9. Jefatura de hogar por sexo (%)
    hdr, filas = leer_csv_posicional("jefatura_hogar_x_sexo.csv")
    for f in filas:
        if len(f) < 4:
            continue
        div = f[3].strip()
        if not (len(div) == 5 and div.startswith("76")):
            continue
        if limpiar(f[0]) != "Total":
            continue
        add(div, "Jefatura de hogar (%)", "total", "Jefe hombre", a_num(f[1]))
        add(div, "Jefatura de hogar (%)", "total", "Jefe mujer", a_num(f[2]))

    # 10. Fuente de agua para consumo (%): Categoría + 12 fuentes + divipola + dpto
    hdr, filas = leer_csv_posicional("obtencion_agua_1.csv")
    fuentes_agua = hdr[1:13]
    for f in filas:
        if len(f) < 14:
            continue
        div = f[13].strip()
        if not (len(div) == 5 and div.startswith("76")):
            continue
        if limpiar(f[0]) != "Total":
            continue
        for i, var in enumerate(fuentes_agua):
            add(div, "Fuente de agua para consumo (%)", "total", var, a_num(f[1 + i]))

    # 11. Servicio sanitario (%): Categoría + 7 tipos + divipola + dpto
    hdr, filas = leer_csv_posicional("servicio_sanitario.csv")
    tipos_san = hdr[1:8]
    for f in filas:
        if len(f) < 9:
            continue
        div = f[8].strip()
        if not (len(div) == 5 and div.startswith("76")):
            continue
        if limpiar(f[0]) != "Total":
            continue
        for i, var in enumerate(tipos_san):
            add(div, "Servicio sanitario de la vivienda (%)", "total", var, a_num(f[1 + i]))

    # 12. Personas fallecidas en el ultimo año (% por sexo dentro del grupo de edad)
    hdr, filas = leer_csv_posicional("per_fal.csv")
    for f in filas:
        if len(f) < 5:
            continue
        div = f[4].strip()
        if not (len(div) == 5 and div.startswith("76")):
            continue
        grupo = limpiar(f[0])
        add(div, "Fallecidos último año (% por sexo en grupo de edad)", "hombres", grupo, a_num(f[1]))
        add(div, "Fallecidos último año (% por sexo en grupo de edad)", "mujeres", grupo, a_num(f[2]))

    return out


def main():
    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = '76'"
        ))}

    filas = generar_filas(municipios_bd)
    munis = {f["cod_municipio"] for f in filas}
    cats = {f["categoria"] for f in filas}
    print(f"Filas generadas: {len(filas)} | municipios: {len(munis)} | categorías: {len(cats)}")
    for c in sorted(cats):
        print("  -", c)

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for r in filas:
            conn.execute(text("""
                INSERT INTO demografia_detalle
                    (cod_municipio, categoria, sexo, variable, valor, anio_dato, id_fuente)
                VALUES
                    (:cod_municipio, :categoria, :sexo, :variable, :valor, :anio_dato, :id_fuente)
                ON CONFLICT DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            cargados += 1

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'demografia_detalle', :archivo, :leidos, :cargados, 0, 'exitoso',
                 'Temáticas municipales del visor CNPV (JSON+CSV estáticos de la SPA). Porcentajes salvo categoría de conteos.')
        """), {"id_fuente": id_fuente, "archivo": f"{BASE_JSON} (10 archivos)",
               "leidos": len(filas), "cargados": cargados})

    print(f"Insertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

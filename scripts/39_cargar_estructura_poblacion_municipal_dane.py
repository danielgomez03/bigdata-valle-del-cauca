"""
Fase de auditoria (demografia censal, a pedido del usuario) -- carga la
piramide poblacional (% de poblacion por grupo quinquenal de edad x sexo)
a nivel MUNICIPIO para los 42 del Valle, con serie historica de los 4 censos
(1985, 1993, 2005, 2018) -- no solo 2018.

Origen: visor interactivo del DANE (https://sitios.dane.gov.co/cnpv/#!/est_pob)
-- la app es un SPA que carga sus graficos desde archivos JSON estaticos, no
una API dinamica. Se identifico el archivo real inspeccionando las
peticiones de red del navegador:
app/data/json/cs/poblacion/est_pob.json (7,6 MB, 24.117 filas, todas las
divipolas del pais x 21 grupos de edad). Guardado en
datos_raw/dane_cnpv_visor/est_pob.json.

Formato de origen: 1 fila por (divipola, grupo de edad), con 8 columnas de
porcentaje (HOMBRES_1985, MUJERES_1985, ..., HOMBRES_2018, MUJERES_2018).
Se despivotea a formato largo (variable/valor) -- 2 filas por columna de
year x sexo, siguiendo el mismo patron ya usado en demografia_detalle para
Cali (categoria="Grupo de edad quinquenal", sexo=hombres/mujeres/total,
variable=grupo de edad, valor=porcentaje).

Los valores son PORCENTAJES de la poblacion total del municipio en ese
grupo/sexo/anio, no conteos absolutos -- igual que como el CNPV los publica
originalmente en el visor (no se convierte a conteos porque exigiria
multiplicar por la poblacion total de cada censo historico, que no se tiene
cargada para 1985/1993/2005, solo 2018 via script 38).
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import json
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/dane_cnpv_visor/est_pob.json")
)
COD_DEPARTAMENTO_VALLE = "76"
CATEGORIA = "Grupo de edad quinquenal (% del total censado)"
ANIOS = [1985, 1993, 2005, 2018]

FUENTE = {
    "entidad": "DANE (Departamento Administrativo Nacional de Estadística)",
    "nombre_dataset": "CNPV 2018 - Estructura de la población por edad y sexo (visor ¿Cuántos somos?)",
    "url": "https://sitios.dane.gov.co/cnpv/#!/est_pob (archivo interno app/data/json/cs/poblacion/est_pob.json)",
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": date(2018, 1, 1),
    "frecuencia_actualizacion": "estatica",
}


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    with open(ARCHIVO, encoding="utf-8") as f:
        data = json.load(f)

    valle = [r for r in data if str(r["divipola"]).zfill(5).startswith(COD_DEPARTAMENTO_VALLE)
             and len(str(r["divipola"])) == 5]
    print(f"Filas leídas (divipola municipio del Valle): {len(valle)}")

    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento = :d"
        ), {"d": COD_DEPARTAMENTO_VALLE}).fetchall()}

    filas = []
    sin_cruce = 0
    for r in valle:
        cod_municipio = str(r["divipola"]).zfill(5)
        if cod_municipio not in municipios_bd:
            sin_cruce += 1
            continue
        variable = r["EDAD"]
        for anio in ANIOS:
            for sexo, col in [("hombres", f"HOMBRES_{anio}"), ("mujeres", f"MUJERES_{anio}")]:
                val = r.get(col)
                if val is None:
                    continue
                filas.append({
                    "cod_municipio": cod_municipio, "categoria": CATEGORIA, "sexo": sexo,
                    "variable": variable, "valor": float(val), "anio_dato": anio,
                })

    print(f"Filas variable/valor generadas: {len(filas)} | Sin cruce a municipio: {sin_cruce}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for r in filas:
            result = conn.execute(text("""
                INSERT INTO demografia_detalle
                    (cod_municipio, categoria, sexo, variable, valor, anio_dato, id_fuente)
                VALUES
                    (:cod_municipio, :categoria, :sexo, :variable, :valor, :anio_dato, :id_fuente)
                ON CONFLICT DO NOTHING
            """), {**r, "id_fuente": id_fuente})
            cargados += result.rowcount

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'demografia_detalle', :archivo,
                 :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": ARCHIVO,
            "leidos": len(valle), "cargados": cargados, "errores": sin_cruce,
            "estado": "exitoso" if sin_cruce == 0 else "parcial",
            "obs": "Piramide poblacional (edad x sexo, % del total) a nivel municipio, serie 1985-2018 (4 censos).",
        })

    print(f"\nInsertados (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

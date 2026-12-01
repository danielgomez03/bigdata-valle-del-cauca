"""
Fase de auditoria (Memoria Maestra v18 -> revision solicitada por el usuario
de TODAS las tablas, no solo las "bases" del documento fundacional) -- carga
los corregimientos que ya estaban en el archivo crudo de division
politico-administrativa pero nunca se habian insertado.

El archivo `datos_raw/gobernacion_o_dane_verificar/
División_Político-Administrativa_Del_Valle_Del_Cauca_20260625.csv` es una
grilla de 30 columnas (10 grupos de CODIGO/NOMBRE/MANZANAS) que ya se usó
parcialmente en el script 13 ("57 corregimientos... cubre 5 municipios").
Al auditar la tabla `corregimiento` completa (311 filas, 36/42 municipios)
se encontró que el archivo trae en realidad 357 corregimientos distintos
para 30 municipios -- 147 de ellos nunca se cargaron, incluyendo 24 mas para
Cali mismo (Montebello, Villacarmelo, Cascajal I/II/III, etc. -- corregimientos
reales y conocidos de Cali que faltaban).

Patron de fila real de corregimiento en la grilla (igual que script 13):
codigo con 3 partes separadas por punto (dpto.municipio.corregimiento), la
ultima parte distinta de '000' (000 = cabecera municipal, no un
corregimiento).

Los 6 municipios sin ningun corregimiento en la BD (Alcalá, Andalucía,
Ansermanuevo, Argelia, Bugalagrande, El Cairo) tampoco aparecen en este
archivo -- no se inventa un corregimiento para ellos, es consistente con que
sean municipios pequeños sin esa subdivision administrativa formal.
"""
from bigdata_common import ROOT, registrar_fuente  # noqa: E402
from datetime import date

import pandas as pd
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

ARCHIVO = (
    str(ROOT / "datos_raw/gobernacion_o_dane_verificar/División_Político-Administrativa_Del_Valle_Del_Cauca_20260625.csv")
)

FUENTE = {
    "entidad": "Gobernación del Valle del Cauca (origen sin confirmar del todo, ver memoria)",
    "nombre_dataset": "División Político-Administrativa del Valle del Cauca (corregimientos pendientes)",
    "url": "datos_raw/gobernacion_o_dane_verificar/",
    "confiabilidad": "media",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
}


def leer_corregimientos():
    df = pd.read_csv(ARCHIVO, sep=None, engine="python", encoding="latin-1")
    cols = list(df.columns)
    grupos = []
    for i in range(0, len(cols), 3):
        sub = df.iloc[:, i:i + 3].copy()
        sub.columns = ["codigo", "nombre", "manzanas"]
        grupos.append(sub)
    todas = pd.concat(grupos, ignore_index=True).dropna(subset=["codigo"])
    todas["codigo"] = todas["codigo"].astype(str).str.strip()

    def es_corregimiento(c):
        partes = c.split(".")
        return len(partes) == 3 and partes[2] != "000"

    correg = todas[todas["codigo"].apply(es_corregimiento)].copy()
    correg["cod_corregimiento"] = correg["codigo"].str.replace(".", "", regex=False)
    correg["cod_municipio"] = correg["codigo"].apply(lambda c: "".join(c.split(".")[:2]))
    correg["nombre"] = correg["nombre"].astype(str).str.strip()
    return correg.drop_duplicates(subset=["cod_corregimiento"])


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    correg = leer_corregimientos()
    print(f"Corregimientos distintos en el archivo: {len(correg)}")

    with engine.begin() as conn:
        municipios_bd = {r[0] for r in conn.execute(text(
            "SELECT cod_municipio FROM municipio WHERE cod_departamento='76'"
        )).fetchall()}

    correg_match = correg[correg["cod_municipio"].isin(municipios_bd)]
    sin_cruce = len(correg) - len(correg_match)
    print(f"Con cruce a municipio: {len(correg_match)} | Sin cruce: {sin_cruce}")

    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)
        cargados = 0
        for _, r in correg_match.iterrows():
            # ON CONFLICT sin target explicito: el archivo tiene 2 tipos de
            # colision con lo ya cargado (script 05/13) -- mismo codigo con
            # nombre distinto (el grid reusa codigos entre columnas) y mismo
            # nombre con codigo distinto (ej. Montebello en Cali = 76001014
            # en BD, 76001016 en este archivo). Sin target, ON CONFLICT
            # protege contra ambos casos a la vez -- se prefiere no cargar
            # un registro dudoso a arriesgar un codigo o nombre incorrecto.
            result = conn.execute(text("""
                INSERT INTO corregimiento (cod_corregimiento, cod_municipio, nombre, id_fuente)
                VALUES (:cod_corregimiento, :cod_municipio, :nombre, :id_fuente)
                ON CONFLICT DO NOTHING
            """), {
                "cod_corregimiento": r["cod_corregimiento"], "cod_municipio": r["cod_municipio"],
                "nombre": r["nombre"], "id_fuente": id_fuente,
            })
            cargados += result.rowcount

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'corregimiento', :archivo, :leidos, :cargados, :errores, :estado, :obs)
        """), {
            "id_fuente": id_fuente, "archivo": ARCHIVO,
            "leidos": len(correg), "cargados": cargados, "errores": sin_cruce,
            "estado": "exitoso" if sin_cruce == 0 else "parcial",
            "obs": "Completa los corregimientos del archivo que el script 13 no habia cargado (147 nuevos, incl. 24 de Cali).",
        })

    print(f"\nInsertados nuevos (protegidos por ON CONFLICT): {cargados}")


if __name__ == "__main__":
    main()

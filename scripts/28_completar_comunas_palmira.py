"""
Fase 1 -- Completar comuna 8 a 16 de Palmira, que faltaban en la tabla
comuna (solo estaban cargadas 1-7 desde una sesion anterior). Se agregan
SOLO el nombre (sin poligono, no hay fuente geografica de Palmira todavia
-- ver Memoria v7 S1.3), usando como fuente el propio archivo de
Registraduria (combined_dots_v4_VALLE.csv, 2023), que confirma la
existencia oficial de las 16 comunas de Palmira aunque no traiga limites.

cod_comuna sigue el mismo esquema ya usado para las comunas 1-7 de Palmira:
cod_municipio(76520) + numero.zfill(2).
"""
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()
COD_MUNICIPIO_PALMIRA = "76520"
COMUNAS_FALTANTES = range(8, 17)  # 8 a 16


def main():
    with engine.begin() as conn:
        id_fuente = conn.execute(text("""
            SELECT id_fuente FROM fuente_dato
            WHERE nombre_dataset = 'Resultados electorales consolidados Valle del Cauca 2018-2023 (DIVIPOLE)'
        """)).scalar()
    print(f"id_fuente (Registraduría) = {id_fuente}")

    cargadas = 0
    with engine.begin() as conn:
        for n in COMUNAS_FALTANTES:
            cod_comuna = COD_MUNICIPIO_PALMIRA + str(n).zfill(2)
            r = conn.execute(text("""
                INSERT INTO comuna (cod_comuna, cod_municipio, nombre_o_numero, tipo, id_fuente)
                VALUES (:cod_comuna, :cod_municipio, :nombre, 'comuna', :id_fuente)
                ON CONFLICT (cod_comuna) DO NOTHING
            """), {"cod_comuna": cod_comuna, "cod_municipio": COD_MUNICIPIO_PALMIRA,
                    "nombre": f"COMUNA {n}", "id_fuente": id_fuente})
            if r.rowcount:
                cargadas += 1
    print(f"Comunas nuevas insertadas: {cargadas}")

    with engine.connect() as conn:
        total = conn.execute(text(
            "SELECT count(*) FROM comuna WHERE cod_municipio = :m"
        ), {"m": COD_MUNICIPIO_PALMIRA}).scalar()
        print(f"Total comunas de Palmira ahora: {total}")


if __name__ == "__main__":
    main()

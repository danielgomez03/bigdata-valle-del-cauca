"""
Fase de auditoria (continuacion) -- carga comuna y barrio para Tulua (76834),
la 3ra ciudad mas poblada del Valle, que hasta ahora tenia 0 filas en ambas
tablas pese a tener 129 barrios reales agrupados en comunas.

Fuente: Wikipedia, "Anexo:Division administrativa de Tulua"
(https://es.wikipedia.org/wiki/Anexo:Divisi%C3%B3n_administrativa_de_Tulu%C3%A1),
que a su vez cita a la Alcaldia de Tulua (tulua-valle.gov.co) como fuente
primaria de los datos, aunque el sitio de la alcaldia ya no esta disponible
para verificar directamente -- por eso confiabilidad='media', no 'alta'.

Se extrajo el wikitexto crudo (accion=raw de la API de Wikipedia, no el HTML
renderizado ni un resumen) para evitar truncamientos. Los 10 bloques de
"Comuna N" (la intro del articulo dice "9 comunas" pero hay una seccion
"Comuna 10" con 3 barrios -- inconsistencia del propio articulo, se incluye
igual porque esta explicitamente listada con nombres) se transcribieron a
mano a las listas de abajo, no por un parser automatico de wikitexto (mas
confiable para un texto semi-estructurado y con errores tipograficos como
este).

NO se cargan veredas: el articulo solo lista "las veredas mas importantes"
(5 de las 36 reales) sin indicar a que corregimiento pertenece cada una, y
vereda.cod_corregimiento es NOT NULL en el esquema -- no se inventa esa
asignacion.

Corregimientos: Tulua ya tenia 11 cargados (7 del script 05 original + 2 de
la reclasificacion Buenaventura-adjacentes + 2 del script 35 de esta sesion).
El articulo lista 24 nombres; se agregan los que no colisionan por nombre
(mismo patron defensivo que script 35 -- ON CONFLICT sin target, para no
arriesgar un codigo o nombre dudoso).
"""
from bigdata_common import registrar_fuente  # noqa: E402
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()
COD_MUNICIPIO = "76834"

FUENTE = {
    "entidad": "Wikipedia (es.wikipedia.org), citando a Alcaldía de Tuluá",
    "nombre_dataset": "Anexo: División administrativa de Tuluá",
    "url": "https://es.wikipedia.org/wiki/Anexo:Divisi%C3%B3n_administrativa_de_Tulu%C3%A1",
    "confiabilidad": "media",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
}

COMUNAS = {
    1: ["Ciudad Campestre", "El Retiro", "Fátima", "Urbanización Lomitas", "El Jazmín", "Miraflores",
        "Panamericano", "La Rivera", "San Benito", "Victoria", "Villa Campestre", "Villa del Río"],
    2: ["Alvernia", "Céspedes", "Entre Ríos", "Franciscanos", "Nuevo Alvernia", "San Vicente de Paúl",
        "Urbanización Santa Lucía"],
    3: ["Asoagrin", "La Santa Cruz", "Casa Huertas", "El Bosque", "El Cóndor I", "El Cóndor II", "El Dorado",
        "Estambul", "La Inmaculada", "La Villa", "Las Brisas", "Morales", "Nuevo Morales", "Moralito", "Popular",
        "San Antonio", "Santa Rita del Río", "Urbanización Peñaranda", "Villanueva",
        "Asociación de Vivienda Los Pinos"],
    4: ["El Centro", "Escobar", "Las Olas", "Palobonito", "Tomás Uribe Uribe"],
    5: ["Avenida Cali", "Conjunto Residencial Lusitania", "Doce de Octubre", "El Lago", "El Laguito",
        "El Príncipe", "Nuevo Príncipe", "Principito", "La Bastilla", "La Merced", "Las Acacias", "Lusitania",
        "Sajonia", "Salesiano", "San Carlos", "Quintas de San Felipe"],
    6: ["Bolívar", "Playas", "Marandúa", "Pueblo Nuevo", "Asoagrin - Farfán", "La Ceiba", "La Esperanza",
        "Comuneros", "Corazón del Valle", "Buenos Aires", "Primero de Mayo", "Las Delicias", "350 Años",
        "El Pinar", "Progresar", "San Pedro Claver", "La Herradura", "Ciudad Las Palmas"],
    7: ["Departamental", "El Porvenir", "Farfán", "La Quinta", "Las Américas", "Los Tolúes", "Rojas",
        "Diablos Rojos", "El Descanso", "El Limonar", "Guayacanes", "José Antonio Galán",
        "Juan de Lemus y Aguirre", "La Campiña", "Las Nieves", "Las Veraneras", "San Marino", "Laureles I",
        "Laureles II", "Nuevo Farfán", "Los Olmos", "Prados del Norte", "Rubén Cruz Vélez", "Villa del Lago",
        "Villa Liliana", "Villa del Sur"],
    8: ["Chiminangos", "Municipal", "Bello Horizonte", "Bosques de Maracaibo", "Comfamiliar",
        "Americana de Vivienda (Diablos Rojos II)", "El Refugio", "Flor de la Campana", "Horizonte",
        "Santa Isabel", "Jorge Eliecer Gaitán", "La Independencia", "El Limonar", "Río Paila", "San Luis",
        "Santa Inés de Comfamiliar", "Sintra SanCarlos", "Tercer Milenio"],
    9: ["Alameda I", "Alameda II", "El Jardín", "El Palmar", "La Graciela", "La Trinidad", "Siete de Agosto",
        "Villa Colombia", "Internacional", "Juan XXIII", "El Bosquecito", "Maracaibo", "Río Paila",
        "Portales del Río", "Samán del Norte"],
    10: ["Aguaclara", "La Paz", "El Paraíso"],
}

CORREGIMIENTOS_WIKIPEDIA = [
    "Aguaclara", "Altaflor", "Barragán", "Bocas de Tuluá", "Campoalegre", "El Picacho", "El Retiro",
    "La Diadema", "La Iberia", "La Marina", "La Moralia", "La Palmera", "Los Caimos", "Monteloro", "Nariño",
    "Piedritas", "Puerto Frazadas", "Quebradagrande", "San Lorenzo", "San Rafael", "Santa Lucía", "Tochecito",
    "Tres Esquinas", "Venus",
]


def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def main():
    with engine.begin() as conn:
        id_fuente = obtener_o_insertar_fuente(conn)

        print("\n[1/3] Comunas...")
        comunas_cargadas = 0
        for num in COMUNAS:
            cod_comuna = COD_MUNICIPIO + str(num).zfill(2)
            result = conn.execute(text("""
                INSERT INTO comuna (cod_comuna, cod_municipio, nombre_o_numero, id_fuente, tipo)
                VALUES (:cod_comuna, :cod_municipio, :nombre, :id_fuente, 'comuna')
                ON CONFLICT DO NOTHING
            """), {
                "cod_comuna": cod_comuna, "cod_municipio": COD_MUNICIPIO,
                "nombre": f"COMUNA {num}", "id_fuente": id_fuente,
            })
            comunas_cargadas += result.rowcount
        print(f"  Comunas insertadas: {comunas_cargadas}")

        print("\n[2/3] Barrios...")
        barrios_cargados = 0
        for num, barrios in COMUNAS.items():
            cod_comuna = COD_MUNICIPIO + str(num).zfill(2)
            for i, nombre in enumerate(barrios, start=1):
                cod_barrio = cod_comuna + str(i).zfill(2)
                result = conn.execute(text("""
                    INSERT INTO barrio (cod_barrio, cod_comuna, cod_municipio, nombre, id_fuente)
                    VALUES (:cod_barrio, :cod_comuna, :cod_municipio, :nombre, :id_fuente)
                    ON CONFLICT DO NOTHING
                """), {
                    "cod_barrio": cod_barrio, "cod_comuna": cod_comuna, "cod_municipio": COD_MUNICIPIO,
                    "nombre": nombre, "id_fuente": id_fuente,
                })
                barrios_cargados += result.rowcount
        print(f"  Barrios insertados: {barrios_cargados}")

        print("\n[3/3] Corregimientos adicionales (por nombre, evitando duplicados)...")
        existentes = {r[0] for r in conn.execute(text(
            "SELECT nombre FROM corregimiento WHERE cod_municipio = :m"
        ), {"m": COD_MUNICIPIO}).fetchall()}
        siguiente_num = (conn.execute(text(
            "SELECT COALESCE(MAX(CAST(RIGHT(cod_corregimiento,3) AS INTEGER)),0) FROM corregimiento WHERE cod_municipio = :m"
        ), {"m": COD_MUNICIPIO}).scalar() or 0) + 1

        correg_cargados = 0
        for nombre in CORREGIMIENTOS_WIKIPEDIA:
            if nombre in existentes:
                continue
            cod_corregimiento = COD_MUNICIPIO + str(siguiente_num).zfill(3)
            result = conn.execute(text("""
                INSERT INTO corregimiento (cod_corregimiento, cod_municipio, nombre, id_fuente)
                VALUES (:cod_corregimiento, :cod_municipio, :nombre, :id_fuente)
                ON CONFLICT DO NOTHING
            """), {
                "cod_corregimiento": cod_corregimiento, "cod_municipio": COD_MUNICIPIO,
                "nombre": nombre, "id_fuente": id_fuente,
            })
            correg_cargados += result.rowcount
            siguiente_num += 1
        print(f"  Corregimientos insertados: {correg_cargados}")

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado, observaciones)
            VALUES
                (:id_fuente, 'comuna,barrio,corregimiento', :archivo, :leidos, :cargados, 0, 'exitoso', :obs)
        """), {
            "id_fuente": id_fuente, "archivo": FUENTE["url"],
            "leidos": sum(len(v) for v in COMUNAS.values()) + len(COMUNAS) + len(CORREGIMIENTOS_WIKIPEDIA),
            "cargados": comunas_cargadas + barrios_cargados + correg_cargados,
            "obs": "Primera carga de comuna/barrio para Tuluá (0 filas antes). No se cargaron veredas: "
                   "la fuente solo lista 5 de 36 sin indicar corregimiento padre (NOT NULL en el esquema).",
        })

    print(f"\n=== Total: {comunas_cargadas} comunas, {barrios_cargados} barrios, {correg_cargados} corregimientos nuevos ===")


if __name__ == "__main__":
    main()

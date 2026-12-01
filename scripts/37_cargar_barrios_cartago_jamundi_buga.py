"""
Fase de auditoria (continuacion) -- carga barrio para Cartago, Jamundi y
Guadalajara de Buga, siguiendo el mismo patron que Tulua (script 36):
wikitexto crudo de Wikipedia (accion=raw via API, no HTML renderizado ni
resumen), transcrito a mano a listas Python porque son textos semi-
estructurados con errores tipograficos.

Confiabilidad 'media' en los 3 casos -- son articulos de Wikipedia, no
fuente oficial verificable directamente (varios citan paginas de alcaldia
que ya no existen, ej. oldpage.palmira.gov.co).

Cartago (76147): ya tenia 7 comunas cargadas sin barrios. El articulo de
Wikipedia solo lista barrios para las comunas 1-5 -- las comunas 6 y 7
quedan sin barrios en esta carga porque el propio articulo no los trae (no
se inventa).

Jamundi (76364): NO tiene comunas (ni en el articulo de Wikipedia ni antes
en la BD) -- los 36 barrios se cargan con cod_municipio directo, sin
cod_comuna (el CHECK barrio_tiene_referencia lo permite).

Guadalajara de Buga (76111): ya tenia 6 comunas cargadas sin barrios. El
articulo de Wikipedia trae una lista mas corta por comuna que Cartago (3-6
barrios c/u, ~22 en total) -- probablemente no es exhaustiva, pero es
mejor que 0 y no se encontro una lista mas completa en esta sesion.

Yumbo (76892) NO se carga en este script: su articulo de Wikipedia solo dice
"4 comunas... 23 barrios" sin nombrarlos -- no hay nada que transcribir sin
inventar. Palmira (76520) tampoco: el articulo trae el detalle rural
(corregimientos 8-16 con centros poblados/veredas) pero no encontro un
listado de barrios urbanos (comunas 1-7) en el texto disponible.
"""
from datetime import date

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

FUENTE = {
    "entidad": "Wikipedia (es.wikipedia.org)",
    "confiabilidad": "media",
    "fecha_descarga": date.today(),
    "fecha_dato": None,
}

CARTAGO = {
    "cod_municipio": "76147",
    "url": "https://es.wikipedia.org/wiki/Cartago_(Valle_del_Cauca)",
    "comunas": {
        1: ["Ortez", "Brisas del Río", "La Playa", "La Platanera", "El Paraíso", "Los Alpes", "Horizonte",
            "La Milagrosa", "San Francisco", "La Arenera", "San Vicente", "Collarejo", "Bolívar", "San Fernando",
            "La Esperanza", "El Libertador", "Chavarriaga Wilkin", "Camellón del Quindío", "Bellavista",
            "Veracruz", "El Polo", "Fabio Salazar", "San José", "Los Conquistadores", "Villa Hermosa",
            "Alameda", "Villa Esperanza"],
        2: ["Suizo", "Las Colinas", "El Guadual", "Melquisedec Quintero", "La Floresta", "Obrero",
            "Departamental", "Berlín", "La Cristina", "Divino Niño", "Los Sauces", "Los Pinos", "La Viña",
            "Pampa Linda", "Los Naranjos", "Carlos Holmes Trujillo", "Santa Bárbara", "San Jerónimo",
            "La Plazuela", "Ipanema", "Villa Martha", "Los Cristales", "El Retiro", "San Juan de la Cruz",
            "El Rosario", "La Pradera", "San Marcos", "Los Caminos", "Camilo Torres", "Las Veraneras",
            "Pueblito Paisa", "Balcones de las Colinas", "La Guaca", "Villa Luciana",
            "Campestre Los Potrillos", "Ciudad Jardín"],
        3: ["El Jardín", "Los Chorros", "La Fresneda I Etapa", "Villa Del Sol", "Santa Rosa De Lima",
            "El Ciprés", "San Agustín", "Santa Elena", "El Roble", "Robertulio Lora", "Caracolí",
            "La Inmaculada", "El Poblado", "Bosque Los Lagos", "Los Lagos", "Los Laguitos", "Torrelavega",
            "Nuestra Señora De La Pobreza", "Rincón de La Loma", "Verona", "Ciudadela Comfandi",
            "Bulevar De Las Palmas", "Koralyn", "Portal De Torre La Vega"],
        4: ["Villas Del Samán", "Villa Marcela", "Los Samanes", "El Samán", "Juan XXIII", "Ciudad Jardín",
            "Botero Obirne", "República De Francia", "Flor De Damas", "La Trinidad", "Empresas Municipales",
            "Villa Del Mar", "Antonio Nariño", "Buenos Aires", "La Libertad", "La Cascada", "La Castellana",
            "Villa Mónica", "El Palatino", "El Porvenir", "San Nicolás", "Jorge Eliécer Gaitán",
            "Quintas De Navarra", "Cooperativo", "Ciudadela Paz", "Los Corales", "Reservas Del Samán",
            "Los Rosales", "Terrazas De La Catorce", "Altos De La 16", "Cantabria", "Torre Octava", "Emaús",
            "El Diamante"],
        5: ["Guadalupe", "La Isleta", "El Centro", "El Carmen", "El Prado", "Altos del Río",
            "Senderos del Prado", "Torres de San Francisco", "Paso Real", "San Carlos", "La Calleja",
            "Torres del Prado", "Banco de Occidente", "Banco del Comercio", "Carolina", "Vernel", "Olimpo",
            "Pórtico"],
    },
}

JAMUNDI = {
    "cod_municipio": "76364",
    "url": "https://es.wikipedia.org/wiki/Jamund%C3%AD",
    "barrios": [
        "Alfaguara", "Belalcázar", "Belalcázar II", "Bosquelago", "Jalisco", "El Piloto", "La Pradera",
        "Primero de Mayo", "El Rosario", "Libertadores", "Ciudad de Dios", "Ciudadela del Viento",
        "El Rodeo", "Océano Verde", "Parque Natura", "Los Naranjos", "Ciudad Country", "Verde Alfaguara",
        "Oporto", "Los Cinco Soles", "Pangola", "Sachamate", "Los Guaduales", "Marbella",
        "Portal de Jamundí", "Torres de Jamundí", "Ciro Velazco", "Bonanza", "Las Flores", "Terranova",
        "Verdi", "Parques de Castilla", "Villa Tatiana", "El Jordán", "Villa Paulina", "Rincón de Zaragoza",
        "Hojarasca", "Urbanización Las Margaritas",
    ],
}

BUGA = {
    "cod_municipio": "76111",
    "url": "https://es.wikipedia.org/wiki/Buga",
    "comunas": {
        1: ["Santiago Vergara", "Crespo", "El Molino", "Alto Bonito", "La Revolución", "La Esperanza"],
        2: ["San Antonio", "Santa Bárbara"],
        3: ["Concordia", "Paloblanco", "San Juanito"],
        4: ["Los Ángeles", "Aures", "Ricaurte", "La Merced", "José María Cabal"],
        5: ["El Jardín", "María Luisa de la Espada", "La Ventura", "Urb. Balboa", "Jorge E. Gaitán",
            "Popular"],
        6: ["Albergue", "Carmelo", "Estambul"],
    },
}


def obtener_o_insertar_fuente(conn, nombre_dataset, url):
    fuente = {**FUENTE, "nombre_dataset": nombre_dataset, "url": url}
    row = conn.execute(text("""
        SELECT id_fuente FROM fuente_dato
        WHERE entidad = :entidad AND nombre_dataset = :nombre_dataset
    """), {"entidad": fuente["entidad"], "nombre_dataset": fuente["nombre_dataset"]}).fetchone()
    if row:
        print(f"  [fuente_dato] ya existe -> id_fuente={row[0]}")
        return row[0]
    id_f = conn.execute(text("""
        INSERT INTO fuente_dato (entidad, nombre_dataset, url, confiabilidad, fecha_descarga, fecha_dato)
        VALUES (:entidad, :nombre_dataset, :url, :confiabilidad, :fecha_descarga, :fecha_dato)
        RETURNING id_fuente
    """), fuente).fetchone()[0]
    print(f"  [fuente_dato] creada -> id_fuente={id_f}")
    return id_f


def cargar_barrios_por_comuna(conn, ciudad, id_fuente):
    total = 0
    for num, barrios in ciudad["comunas"].items():
        cod_comuna = ciudad["cod_municipio"] + str(num).zfill(2)
        siguiente = (conn.execute(text(
            "SELECT COALESCE(MAX(CAST(RIGHT(cod_barrio,2) AS INTEGER)),0) FROM barrio WHERE cod_comuna = :c"
        ), {"c": cod_comuna}).scalar() or 0) + 1
        for nombre in barrios:
            cod_barrio = cod_comuna + str(siguiente).zfill(2)
            result = conn.execute(text("""
                INSERT INTO barrio (cod_barrio, cod_comuna, cod_municipio, nombre, id_fuente)
                VALUES (:cod_barrio, :cod_comuna, :cod_municipio, :nombre, :id_fuente)
                ON CONFLICT DO NOTHING
            """), {
                "cod_barrio": cod_barrio, "cod_comuna": cod_comuna,
                "cod_municipio": ciudad["cod_municipio"], "nombre": nombre, "id_fuente": id_fuente,
            })
            total += result.rowcount
            siguiente += 1
    return total


def cargar_barrios_sin_comuna(conn, ciudad, id_fuente):
    total = 0
    siguiente = (conn.execute(text(
        "SELECT COALESCE(MAX(CAST(RIGHT(cod_barrio,3) AS INTEGER)),0) FROM barrio WHERE cod_municipio = :m AND cod_comuna IS NULL"
    ), {"m": ciudad["cod_municipio"]}).scalar() or 0) + 1
    for nombre in ciudad["barrios"]:
        cod_barrio = ciudad["cod_municipio"] + "0" + str(siguiente).zfill(3)
        result = conn.execute(text("""
            INSERT INTO barrio (cod_barrio, cod_comuna, cod_municipio, nombre, id_fuente)
            VALUES (:cod_barrio, NULL, :cod_municipio, :nombre, :id_fuente)
            ON CONFLICT DO NOTHING
        """), {
            "cod_barrio": cod_barrio, "cod_municipio": ciudad["cod_municipio"],
            "nombre": nombre, "id_fuente": id_fuente,
        })
        total += result.rowcount
        siguiente += 1
    return total


def main():
    with engine.begin() as conn:
        print("--- Cartago ---")
        id_f = obtener_o_insertar_fuente(conn, "Wikipedia: Cartago (Valle del Cauca) - barrios por comuna", CARTAGO["url"])
        n = cargar_barrios_por_comuna(conn, CARTAGO, id_f)
        print(f"  Barrios insertados: {n}")

        print("\n--- Jamundí ---")
        id_f = obtener_o_insertar_fuente(conn, "Wikipedia: Jamundí - barrios", JAMUNDI["url"])
        n = cargar_barrios_sin_comuna(conn, JAMUNDI, id_f)
        print(f"  Barrios insertados: {n}")

        print("\n--- Guadalajara de Buga ---")
        id_f = obtener_o_insertar_fuente(conn, "Wikipedia: Buga - barrios por comuna", BUGA["url"])
        n = cargar_barrios_por_comuna(conn, BUGA, id_f)
        print(f"  Barrios insertados: {n}")


if __name__ == "__main__":
    main()

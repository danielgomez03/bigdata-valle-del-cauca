"""
Fase 1 (parcial) -- Carga de barrios de Buenaventura como PUNTO aproximado, sin poligono.

Origen: mapa oficial del POT 2020 de la Alcaldia Distrital de Buenaventura
("DIV POLITICA ADM BARRIOS Y COMUNAS", actualizado 2020-08-25), descargado como
PDF vectorial con capas CAD nombradas (BARRIOS, Comunas, PERIMETRO URBANO, etc).

El PDF no trae coordenadas geograficas. Se georreferencio por ajuste afin
(centroide + PCA + refinamiento ICP) contra el poligono real ya cargado en
capa_geografica (tipo='zona_urbana', codigo='76109000'), logrando error medio
~185 m e IoU=0.70 contra ese poligono de referencia. Verificado ademas contra
un hecho conocido: las comunas 1-5 caen del lado de la isla (Cascajal) y 6-12
del lado continental (Pailon), tal como describe el Acuerdo 07/2014.

Los POLIGONOS de barrio y comuna NO se pudieron reconstruir de forma
automatica: las lineas del CAD no cierran limpiamente (huecos/overshoots
tipicos de un plano hecho para imprimir, no para topologia GIS). Solo se
pudo cerrar automaticamente una fraccion pequena de los ~150 barrios. Cargar
el poligono real requiere digitalizacion manual en QGIS usando este mismo
PDF ya georreferenciado como fondo -- trabajo pendiente, no incluido aqui.

Por eso esta carga es SOLO nombre + punto aproximado (centroide de la
etiqueta de texto en el mapa), calidad_dato='media'. cod_comuna queda NULL
para las 151 filas -- no hay poligono de comuna todavia para asignarlo por
contencion espacial; se conecta por cod_municipio en su lugar (el mismo
patron que ya usan los barrios de municipios sin comuna formal).

15 etiquetas del PDF quedaron fuera por ser fragmentos ambiguos de un nombre
partido en dos lineas sin poder reconstruirlo con confianza (ver
BARRIOS_EXCLUIDOS abajo) -- no se inventa el cruce, mismo criterio que se
uso para las 14 veredas descartadas en el script 17.
"""
import json
from datetime import date
from pathlib import Path

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

SCRATCH = Path(__file__).resolve().parent.parent / "datos_procesados" / "buenaventura_georef"
COD_MUNICIPIO = "76109"

FUENTE = {
    "entidad": "Alcaldia Distrital de Buenaventura",
    "nombre_dataset": "DIV POLITICA ADM BARRIOS Y COMUNAS (POT 2020)",
    "url": "https://www.buenaventura.gov.co/images/multimedia/20200825_div_politica_adm_barrios_y_comunas.pdf",
    "confiabilidad": "alta",
    "fecha_descarga": date.today(),
    "fecha_dato": date(2020, 8, 25),
    "frecuencia_actualizacion": "estatica",
}

# Fragmentos que NO se cargan: nombre partido en 2+ lineas por el renderizador
# del PDF que no se pudo reconstruir con confianza razonable (no hay una
# segunda palabra lo bastante cerca como para completar el nombre real).
BARRIOS_EXCLUIDOS = [
    "DE JUNIO", "HORIZONTE", "DEL PACIFICO", "COLINAS", "URBANIZACION",
]
# Coordenadas exactas de las instancias ambiguas de "DE", "NUEVA", "NUEVO",
# "ALFONSO" que se excluyen (estos textos SI tienen instancias validas en
# otros nombres compuestos, por eso se filtra por posicion, no por texto).
COORDS_EXCLUIDAS = {
    ("DE", round(-76.98857, 4), round(3.88026, 4)),
    ("NUEVA", round(-76.97091, 4), round(3.87327, 4)),
    ("NUEVO", round(-76.98220, 4), round(3.86846, 4)),
    ("ALFONSO", round(-76.98598, 4), round(3.87059, 4)),
}

# Fusiones manuales: nombre partido en 2-3 lineas que SI se pudo reconstruir
# con confianza porque las palabras caen a <50m entre si (ver analisis en la
# sesion: "Jorge Eliecer Gaitan" es un nombre de barrio comun en Colombia).
FUSIONES = [
    (["JORGE", "ELIECER", "GAITAN"], "JORGE ELIECER GAITAN",
     (-76.98909, 3.87274), (-76.98889, 3.87242), (-76.98895, 3.87211)),
    (["PUERTA", "DEL MAR"], "PUERTA DEL MAR",
     (-76.99206, 3.87135), (-76.99209, 3.87096)),
]


def cargar_labels():
    with open(SCRATCH / "labels_transformed.json", encoding="utf-8") as f:
        return json.load(f)


def construir_barrios():
    labels = cargar_labels()
    usados = [False] * len(labels)
    resultado = []

    # 1. aplicar fusiones manuales primero (por proximidad de coordenadas)
    for textos, nombre_final, *puntos_esperados in FUSIONES:
        indices = []
        for i, l in enumerate(labels):
            if usados[i]:
                continue
            if l["text"] in textos:
                for px, py in puntos_esperados:
                    if abs(l["lon"] - px) < 0.0001 and abs(l["lat"] - py) < 0.0001:
                        indices.append(i)
                        break
        if len(indices) == len(textos):
            lons = [labels[i]["lon"] for i in indices]
            lats = [labels[i]["lat"] for i in indices]
            resultado.append({"nombre": nombre_final,
                               "lon": sum(lons) / len(lons),
                               "lat": sum(lats) / len(lats)})
            for i in indices:
                usados[i] = True

    # 2. resto de labels, excluyendo comuna/localidad/fragmentos ambiguos
    for i, l in enumerate(labels):
        if usados[i]:
            continue
        text_up = l["text"].upper()
        if text_up.startswith("COMUNA") or "LOCALIDAD" in text_up:
            continue
        if l["text"] in BARRIOS_EXCLUIDOS:
            continue
        key = (l["text"], round(l["lon"], 4), round(l["lat"], 4))
        if key in COORDS_EXCLUIDAS:
            continue
        resultado.append({"nombre": l["text"], "lon": l["lon"], "lat": l["lat"]})

    return resultado


def main():
    barrios = construir_barrios()
    print(f"Barrios a cargar: {len(barrios)}")

    with engine.begin() as conn:
        row = conn.execute(text("""
            SELECT id_fuente FROM fuente_dato
            WHERE entidad = :entidad AND nombre_dataset = :nombre_dataset
        """), {"entidad": FUENTE["entidad"], "nombre_dataset": FUENTE["nombre_dataset"]}).fetchone()
        if row:
            id_fuente = row[0]
            print(f"  [fuente_dato] ya existe -> id_fuente={id_fuente}")
        else:
            id_fuente = conn.execute(text("""
                INSERT INTO fuente_dato
                    (entidad, nombre_dataset, url, confiabilidad, fecha_descarga, fecha_dato, frecuencia_actualizacion)
                VALUES
                    (:entidad, :nombre_dataset, :url, :confiabilidad, :fecha_descarga, :fecha_dato, :frecuencia_actualizacion)
                RETURNING id_fuente
            """), FUENTE).fetchone()[0]
            print(f"  [fuente_dato] creada -> id_fuente={id_fuente}")

    cargados = 0
    errores = 0
    with engine.begin() as conn:
        for n, b in enumerate(barrios, start=1):
            cod_barrio = f"{COD_MUNICIPIO}-B{n:03d}"
            try:
                conn.execute(text("""
                    INSERT INTO barrio (cod_barrio, cod_comuna, cod_municipio, nombre, id_fuente)
                    VALUES (:cod_barrio, NULL, :cod_municipio, :nombre, :id_fuente)
                    ON CONFLICT (cod_barrio) DO NOTHING
                """), {"cod_barrio": cod_barrio, "cod_municipio": COD_MUNICIPIO,
                       "nombre": b["nombre"], "id_fuente": id_fuente})

                conn.execute(text("""
                    INSERT INTO capa_geografica
                        (tipo, nivel, codigo, nombre, vigente, calidad_dato, id_fuente, geom)
                    VALUES
                        ('barrio', 4, :codigo, :nombre, true, 'media', :id_fuente,
                         ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))
                    ON CONFLICT DO NOTHING
                """), {"codigo": cod_barrio, "nombre": b["nombre"], "id_fuente": id_fuente,
                       "lon": b["lon"], "lat": b["lat"]})
                cargados += 1
            except Exception as e:
                errores += 1
                print(f"  error en {cod_barrio} ({b['nombre']}): {e}")

        conn.execute(text("""
            INSERT INTO log_carga
                (id_fuente, tabla_destino, archivo_original,
                 registros_leidos, registros_cargados, registros_error, estado)
            VALUES
                (:id_fuente, 'barrio', :archivo,
                 :leidos, :cargados, :errores, :estado)
        """), {
            "id_fuente": id_fuente, "archivo": str(SCRATCH / "labels_transformed.json"),
            "leidos": len(barrios), "cargados": cargados, "errores": errores,
            "estado": "exitoso" if errores == 0 else "parcial",
        })

    print(f"Cargados: {cargados} | Errores: {errores}")


if __name__ == "__main__":
    main()

-- Memoria Maestra v21 -> v22, Tarea 4 (ambiental). Verificado en vivo si
-- IDEAM cubre el Valle del Cauca como alternativa a CVC (portal propio
-- geocvc.co/geo.cvc.gov.co sigue caido, peticion 1 sin radicar todavia):
-- SI -- dataset Socrata g4t8-zkc3 "Calidad del Aire en Colombia" (IDEAM,
-- CC BY-SA 4.0), serie horaria nacional 2020-2024, 32.788.084 filas.
--
-- Subconjunto Valle del Cauca verificado: 23 estaciones, 3.829.785
-- mediciones horarias (2020-01-01 a 2024-12-31). HALLAZGO RELEVANTE: 16 de
-- las 23 estaciones son operadas por la propia CVC (nombre_fgda='CVC') --
-- es decir, los datos de calidad de aire de la CVC SI llegan al portal
-- nacional de IDEAM aunque el portal propio de la CVC siga caido. Las
-- otras 7 son de DAGMA (autoridad ambiental de Cali).
--
-- DECISION DE ALCANCE (documentada, no es un hallazgo de que la fuente no
-- aplique): 3.83 millones de filas horarias es un volumen que excede lo
-- "barato y acotado" de esta sesion -- cargar la serie completa exige
-- decisiones de alcance (que estaciones, que contaminantes, agregacion
-- horaria vs diaria) que son de investigacion, no de limpieza rapida. Se
-- carga aqui SOLO el inventario de las 23 estaciones (metadata: nombre,
-- municipio, coordenadas, entidad operadora) como cimiento util y de bajo
-- costo; la serie de mediciones queda pendiente para sesion de
-- investigacion aparte (mismo tratamiento que catastro de 17 municipios y
-- educacion, explicitamente diferidos en esta sesion).
CREATE TABLE estacion_calidad_aire (
    id_estacion       SERIAL PRIMARY KEY,
    cod_municipio      VARCHAR(5) NOT NULL REFERENCES municipio(cod_municipio),
    codigo_estacion_ideam  VARCHAR(10) NOT NULL,
    nombre_estacion    VARCHAR(100) NOT NULL,
    entidad_operadora  VARCHAR(20),
    latitud             NUMERIC(10, 6),
    longitud            NUMERIC(10, 6),
    altitud_msnm        NUMERIC,
    id_fuente          INTEGER REFERENCES fuente_dato(id_fuente),
    id_externo         VARCHAR(20) NOT NULL,
    UNIQUE (id_fuente, id_externo)
);

CREATE INDEX idx_estacionaire_municipio ON estacion_calidad_aire(cod_municipio);

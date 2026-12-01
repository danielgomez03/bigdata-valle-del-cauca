-- ==============================================================================
-- Tabla demografia_detalle -- 2026-07-15
-- Contexto: demografia_socioeconomica (script 19) solo cargo poblacion_total
-- de 1 de las 18 hojas del Excel censal (Informacion_Censo_2018_Barrio-comuna.xls).
-- Las otras 17 hojas (edad quinquenal, etnia, limitaciones, alfabetismo,
-- asistencia escolar, nivel educativo, tipo de estudio, vivienda, clase de
-- trabajo, estado conyugal, parentesco con el jefe) traen decenas de
-- variables por barrio que no caben como columnas fijas sin alterar el
-- esquema cada vez -- decision de diseno ya anotada como pendiente en
-- Memoria Maestra v15 S3 ("normalizar a un modelo variable/valor, patron ya
-- usado en registro_ambiental"). Se implementa esa recomendacion aqui.
-- 2 hojas de poblacion agregada a nivel ciudad (1985-2017, 2018-2035, sin
-- desagregacion por barrio) no aplican a este modelo -- quedan sin cargar,
-- no se inventa un cod_barrio ficticio para datos que son de ciudad completa.
-- ==============================================================================

CREATE TABLE demografia_detalle (
    id_detalle SERIAL PRIMARY KEY,
    cod_barrio VARCHAR(30) NOT NULL REFERENCES barrio(cod_barrio),
    categoria     VARCHAR(100) NOT NULL,
    sexo          VARCHAR(10) DEFAULT 'total'
                      CHECK (sexo IN ('total', 'hombres', 'mujeres')),
    variable      VARCHAR(250) NOT NULL,
    valor         NUMERIC,
    anio_dato     INTEGER,
    id_fuente     INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE demografia_detalle IS
    'Detalle censal por barrio en formato variable/valor (categoria+sexo+variable), '
    'complementa a demografia_socioeconomica (que solo tiene poblacion_total). '
    'Permite agregar hojas censales nuevas sin alterar el esquema. '
    'Fuente: DANE Censo 2018, republicado por Alcaldia de Cali (DAP).';
CREATE INDEX idx_demodet_barrio ON demografia_detalle(cod_barrio);
CREATE INDEX idx_demodet_categoria ON demografia_detalle(categoria);
CREATE UNIQUE INDEX uq_demodet_barrio_cat_sexo_var_anio
    ON demografia_detalle(cod_barrio, categoria, sexo, variable, anio_dato);

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'demografia_detalle',
    'Tabla nueva, patron variable/valor (categoria/sexo/variable/valor), para cargar las 17 hojas del Excel censal 2018 que demografia_socioeconomica no cubre. UNIQUE(cod_barrio,categoria,sexo,variable,anio_dato) agregado antes de la primera carga.',
    'tabla_no_existia',
    'demografia_detalle creada',
    'Daniel'
);

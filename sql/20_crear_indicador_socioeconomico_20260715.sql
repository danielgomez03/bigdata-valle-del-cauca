-- ==============================================================================
-- Tabla indicador_socioeconomico -- 2026-07-15
-- Contexto: prioridad 3 del documento fundacional ("Base socioeconomica"),
-- completamente vacia hasta esta sesion -- no existia ni siquiera una tabla
-- para esto (ver Memoria Maestra v15 S3, decision de diseno pendiente).
-- Primera fuente: NBI (Necesidades Basicas Insatisfechas) de DANE, Censo
-- 2018, a nivel municipio -- unico indicador de pobreza que SI llega a ese
-- nivel de desagregacion (la pobreza monetaria del DANE, via GEIH, solo
-- reporta a nivel departamento/13 areas metropolitanas -- limitacion real
-- del dato, no se inventa un valor municipal que la fuente no publica).
-- Patron variable/valor igual que demografia_detalle (sql/19_...), pero a
-- nivel municipio en vez de barrio, con "zona" (total/cabecera/resto) en vez
-- de "sexo" como dimension adicional -- el NBI del DANE desagrega asi.
-- ==============================================================================

CREATE TABLE indicador_socioeconomico (
    id_indicador  SERIAL PRIMARY KEY,
    cod_municipio VARCHAR(10) NOT NULL REFERENCES municipio(cod_municipio),
    categoria     VARCHAR(100) NOT NULL,
    zona          VARCHAR(30) DEFAULT 'total'
                      CHECK (zona IN ('total', 'cabecera', 'resto')),
    variable      VARCHAR(200) NOT NULL,
    valor         NUMERIC,
    anio_dato     INTEGER,
    id_fuente     INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE indicador_socioeconomico IS
    'Indicadores socioeconomicos a nivel municipio en formato variable/valor '
    '(categoria+zona+variable), igual patron que demografia_detalle. '
    'Primera carga: NBI (Necesidades Basicas Insatisfechas), DANE Censo 2018. '
    'zona: total, cabecera (urbano) o resto (centros poblados + rural disperso).';
CREATE INDEX idx_indsoc_municipio ON indicador_socioeconomico(cod_municipio);
CREATE INDEX idx_indsoc_categoria ON indicador_socioeconomico(categoria);
CREATE UNIQUE INDEX uq_indsoc_municipio_cat_zona_var_anio
    ON indicador_socioeconomico(cod_municipio, categoria, zona, variable, anio_dato);

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'indicador_socioeconomico',
    'Tabla nueva -- primera base socioeconomica del proyecto (prioridad 3 del documento fundacional, vacia hasta ahora). Patron variable/valor (categoria/zona/variable/valor) a nivel municipio. UNIQUE(cod_municipio,categoria,zona,variable,anio_dato) agregado antes de la primera carga (NBI DANE Censo 2018).',
    'tabla_no_existia',
    'indicador_socioeconomico creada',
    'Daniel'
);

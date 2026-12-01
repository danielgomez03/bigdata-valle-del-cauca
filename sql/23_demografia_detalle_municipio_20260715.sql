-- ==============================================================================
-- demografia_detalle: soporte para nivel MUNICIPIO -- 2026-07-15
-- Contexto: mismo patron aplicado 3 veces ya en esta sesion (incidente_seguridad,
-- movilidad_via, demografia_socioeconomica). Se encontro que el visor
-- interactivo del DANE (sitios.dane.gov.co/cnpv) carga sus graficos desde
-- archivos JSON estaticos (no API dinamica) -- entre ellos
-- app/data/json/cs/poblacion/est_pob.json, que trae la piramide poblacional
-- (% de poblacion por grupo quinquenal de edad x sexo) para los 4 censos
-- (1985, 1993, 2005, 2018) y las 42 divipolas del Valle del Cauca -- el
-- mismo nivel de detalle que ya se tenia solo para Cali (categoria "Grupo de
-- edad quinquenal" en demografia_detalle), ahora disponible para todo el
-- Valle, y con serie historica de 4 censos en vez de solo 2018.
-- ==============================================================================

ALTER TABLE demografia_detalle
    ADD COLUMN cod_municipio VARCHAR(10) REFERENCES municipio(cod_municipio);

ALTER TABLE demografia_detalle
    ALTER COLUMN cod_barrio DROP NOT NULL;

ALTER TABLE demografia_detalle
    ADD CONSTRAINT demodet_tiene_referencia CHECK (
        cod_barrio IS NOT NULL OR cod_municipio IS NOT NULL
    );

CREATE INDEX idx_demodet_municipio ON demografia_detalle(cod_municipio);

-- La UNIQUE original (cod_barrio, categoria, sexo, variable, anio_dato) no
-- protege las filas nuevas (cod_barrio sera NULL) -- se agrega el
-- equivalente para municipio, mismo criterio que ya se aplico con
-- demografia_socioeconomica.
CREATE UNIQUE INDEX uq_demodet_municipio_cat_sexo_var_anio
    ON demografia_detalle(cod_municipio, categoria, sexo, variable, anio_dato) WHERE cod_barrio IS NULL;

COMMENT ON COLUMN demografia_detalle.cod_municipio IS
    'Usado cuando la fuente solo resuelve a nivel municipio (DANE CNPV 2018, visor sitios.dane.gov.co/cnpv). NULL para filas con barrio conocido (Censo 2018 Cali, Alcaldia DAP).';

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'demografia_detalle',
    'Se agrega cod_municipio (nullable) + CHECK + UNIQUE parcial, para poder cargar la piramide poblacional (edad x sexo, 4 censos 1985-2018) del visor DANE CNPV a nivel municipio, no solo Cali.',
    'solo_cod_barrio_not_null',
    'cod_municipio agregado',
    'Daniel'
);

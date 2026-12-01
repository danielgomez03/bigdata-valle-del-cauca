-- ==============================================================================
-- demografia_socioeconomica: soporte para nivel MUNICIPIO -- 2026-07-15
-- Contexto: al revisar la base demografica completa (a pedido del usuario) se
-- encontro el mismo problema que ya se corrigio en seguridad y movilidad:
-- demografia_socioeconomica exigia cod_barrio NOT NULL, disenada solo para el
-- Excel censal de Cali (Alcaldia). El DANE si publica poblacion total CENSADA
-- por municipio para todo el pais (archivo CNPV-2018-VIHOPE-v2.xls, hoja
-- "Poblacion CNPV 2018", misma carpeta oficial que ya se uso para el NBI).
-- Mismo patron ya aplicado 2 veces esta sesion: cod_municipio nullable +
-- cod_barrio nullable + CHECK que exige al menos uno de los dos.
-- ==============================================================================

ALTER TABLE demografia_socioeconomica
    ADD COLUMN cod_municipio VARCHAR(10) REFERENCES municipio(cod_municipio);

ALTER TABLE demografia_socioeconomica
    ALTER COLUMN cod_barrio DROP NOT NULL;

ALTER TABLE demografia_socioeconomica
    ADD CONSTRAINT demografia_tiene_referencia CHECK (
        cod_barrio IS NOT NULL OR cod_municipio IS NOT NULL
    );

CREATE INDEX idx_demografia_municipio ON demografia_socioeconomica(cod_municipio);

-- Proteccion de duplicados para las filas nuevas a nivel municipio -- la
-- UNIQUE(cod_barrio, anio_dato) original (script 06) no protege aqui porque
-- cod_barrio sera NULL en todas estas filas (Postgres no compara NULLs
-- entre si). Mismo bug que ya se encontro y corrigio con contratista/SECOP
-- en esta sesion -- se agrega la proteccion ANTES de cargar, no despues.
CREATE UNIQUE INDEX uq_demografia_municipio_anio
    ON demografia_socioeconomica(cod_municipio, anio_dato) WHERE cod_barrio IS NULL;

COMMENT ON COLUMN demografia_socioeconomica.cod_municipio IS
    'Usado cuando la fuente solo resuelve a nivel municipio (DANE CNPV 2018 nacional). NULL para filas con barrio conocido (Censo 2018 Cali, Alcaldia DAP).';

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'demografia_socioeconomica',
    'Se agrega cod_municipio (nullable) + CHECK(cod_barrio o cod_municipio), para poder cargar poblacion total DANE a nivel municipio (los 42 del Valle), no solo barrio (antes solo Cali).',
    'solo_cod_barrio_not_null',
    'cod_municipio agregado',
    'Daniel'
);

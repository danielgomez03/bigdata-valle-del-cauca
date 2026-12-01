-- ==============================================================================
-- id_externo en movilidad_via y registro_ambiental -- 2026-07-10
-- Mismo patron ya usado en incidente_seguridad/equipamiento_social: ambas
-- tablas pueden tener varias filas legitimas con el mismo cod_municipio (o
-- cod_municipio+anio_dato), asi que se protege por id_externo (identificador
-- de la fuente) + UNIQUE(id_fuente, id_externo), agregado antes de la
-- primera carga.
-- ==============================================================================

ALTER TABLE movilidad_via
    ADD COLUMN id_externo VARCHAR(50);
ALTER TABLE movilidad_via
    ADD CONSTRAINT uq_movilidad_fuente_externo UNIQUE (id_fuente, id_externo);

ALTER TABLE registro_ambiental
    ADD COLUMN id_externo VARCHAR(50);
ALTER TABLE registro_ambiental
    ADD CONSTRAINT uq_ambiental_fuente_externo UNIQUE (id_fuente, id_externo);

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'movilidad_via, registro_ambiental',
    'Columna id_externo + UNIQUE(id_fuente,id_externo) agregada antes de la primera carga de ambas tablas (secciones viales IDESC y calidad de aire DAGMA), mismo patron que incidente_seguridad/equipamiento_social.',
    'sin_id_externo',
    'uq_agregado',
    'Daniel'
);

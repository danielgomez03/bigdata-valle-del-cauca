-- ==============================================================================
-- id_externo en equipamiento_social -- 2026-07-08
-- Mismo razonamiento que sql/07_id_externo_incidente_seguridad_20260708.sql:
-- puede haber varios equipamientos legitimos en el mismo barrio (varios
-- colegios, varias bibliotecas), asi que UNIQUE(cod_barrio, anio_dato) no
-- aplica. Se protege por id_externo (gid de la capa WFS de origen) +
-- id_fuente, unico por fuente porque cada capa (educacion, bibliotecas,
-- infraestructura cultural, etc.) numera su propio gid desde 1.
-- ==============================================================================

ALTER TABLE equipamiento_social
    ADD COLUMN id_externo VARCHAR(50);

ALTER TABLE equipamiento_social
    ADD CONSTRAINT uq_equipamiento_fuente_externo UNIQUE (id_fuente, id_externo);

COMMENT ON COLUMN equipamiento_social.id_externo IS
    'Identificador estable del registro en la fuente original (gid del WFS IDESC u equivalente). Protege contra duplicados al reejecutar la carga -- varios equipamientos pueden compartir cod_barrio legitimamente.';

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'equipamiento_social',
    'Columna id_externo (VARCHAR) + UNIQUE(id_fuente, id_externo) agregada antes de la primera carga de esta tabla (educacion, bibliotecas, infraestructura cultural via WFS IDESC), mismo patron que incidente_seguridad.',
    'sin_id_externo',
    'uq_equipamiento_fuente_externo',
    'Daniel'
);

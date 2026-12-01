-- ==============================================================================
-- id_externo en incidente_seguridad -- 2026-07-08
-- Contexto: incidente_seguridad es una tabla de eventos (un homicidio, un hurto),
-- no de agregados por barrio/anio como demografia_socioeconomica -- por diseño
-- puede (y debe) tener varias filas con el mismo cod_barrio+fecha_ocurrencia
-- (dos homicidios el mismo dia en el mismo barrio son datos validos, no un
-- duplicado). Por eso el patron UNIQUE(cod_barrio, anio_dato) que se uso para
-- demografia no aplica aqui.
-- La fuente (WFS IDESC, capa seguridad_justicia:ps_os_homicidios) trae su
-- propio identificador estable por registro (gid). Se guarda como id_externo
-- y se protege con UNIQUE(id_fuente, id_externo) para que reejecutar el
-- script de carga no duplique eventos -- mismo objetivo que el Patron A del
-- plan de mejoras (Memoria Maestra v6 S2), aplicado a esta tabla antes de
-- cargarla por primera vez.
-- ==============================================================================

ALTER TABLE incidente_seguridad
    ADD COLUMN id_externo VARCHAR(50);

ALTER TABLE incidente_seguridad
    ADD CONSTRAINT uq_incidente_fuente_externo UNIQUE (id_fuente, id_externo);

COMMENT ON COLUMN incidente_seguridad.id_externo IS
    'Identificador estable del registro en la fuente original (ej. gid del WFS IDESC). Permite proteger contra duplicados al reejecutar la carga sin asumir que cod_barrio+fecha_ocurrencia es unico (no lo es: pueden ocurrir varios incidentes el mismo dia en el mismo barrio).';

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'incidente_seguridad',
    'Columna id_externo (VARCHAR) + UNIQUE(id_fuente, id_externo) agregada antes de la primera carga de esta tabla (homicidios via WFS IDESC seguridad_justicia:ps_os_homicidios), para proteger contra duplicados al reejecutar sin asumir cod_barrio+fecha_ocurrencia como llave natural.',
    'sin_id_externo',
    'uq_incidente_fuente_externo',
    'Daniel'
);

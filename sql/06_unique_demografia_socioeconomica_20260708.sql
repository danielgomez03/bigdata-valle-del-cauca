-- ==============================================================================
-- UNIQUE en demografia_socioeconomica -- 2026-07-08
-- Contexto: primera tabla de Capas 3-4 que se carga (ver Memoria Maestra v7 S4).
-- Aplicando la leccion del Patron A (Memoria v6 S2) antes de cargar, no despues:
-- sin esta proteccion, reejecutar el script de carga duplicaria filas por barrio
-- (mismo bug que ya paso con capa_geografica el 2026-07-01 y que motivo el
-- Nivel 2 del plan de mejoras, ver sql/04_mejoras_nivel2_20260708.sql).
-- Se permite mas de una fila por barrio en anios distintos (columna anio_dato
-- ya existe para eso, ver comentario original de la tabla).
-- ==============================================================================

ALTER TABLE demografia_socioeconomica
    ADD CONSTRAINT uq_demografia_barrio_anio UNIQUE (cod_barrio, anio_dato);

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'demografia_socioeconomica',
    'UNIQUE(cod_barrio, anio_dato) agregado antes de la primera carga de esta tabla (Censo DANE 2018 via Alcaldia de Cali), aplicando el Patron A del plan de mejoras para que ON CONFLICT proteja contra duplicados al reejecutar el script de carga.',
    'sin_constraint',
    'uq_demografia_barrio_anio',
    'Daniel'
);

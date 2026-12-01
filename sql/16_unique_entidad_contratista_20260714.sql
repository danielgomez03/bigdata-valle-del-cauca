-- ==============================================================================
-- UNIQUE en entidad_publica.nit y contratista.nit -- 2026-07-14
-- Contexto: primera carga de contrato_publico/entidad_publica/contratista
-- (SECOP II, Valle del Cauca, ~562K contratos). Aplicando el Patron A del plan
-- de mejoras (Memoria v6 S2) antes de cargar, no despues: sin esta proteccion,
-- reejecutar el script de carga duplicaria la entidad o el contratista cada
-- vez que su nit reaparece en un contrato distinto.
-- NIT vacio/no definido queda NULL y no participa en la unicidad (UNIQUE en
-- Postgres no compara NULLs entre si), asi que las entidades o contratistas
-- sin NIT identificable pueden repetirse -- no se inventa un identificador.
-- ==============================================================================

ALTER TABLE entidad_publica
    ADD CONSTRAINT uq_entidad_publica_nit UNIQUE (nit);

ALTER TABLE contratista
    ADD CONSTRAINT uq_contratista_nit UNIQUE (nit);

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'entidad_publica, contratista',
    'UNIQUE(nit) agregado en ambas tablas antes de la primera carga (SECOP II, Valle del Cauca), aplicando el Patron A del plan de mejoras para que ON CONFLICT proteja contra duplicados al reejecutar el script de carga.',
    'sin_constraint',
    'uq_entidad_publica_nit / uq_contratista_nit',
    'Daniel'
);

-- ==============================================================================
-- UNIQUE en candidato y eleccion -- 2026-07-09
-- Detectado al escribir scripts/23_cargar_dimensiones_electorales.py: ninguna
-- de las dos tenia proteccion contra duplicados (Patron A del plan de
-- mejoras), y ambas se cargan con un script que puede reejecutarse. Se
-- agrega ANTES de la primera carga (tablas vacias todavia), mismo criterio
-- aplicado a incidente_seguridad/equipamiento_social/demografia_socioeconomica.
--
-- candidato: se protege por nombre_candidato. Dos personas reales distintas
-- con el mismo nombre exacto colisionarian en una sola fila -- se acepta
-- esa limitacion (el archivo fuente no da una identidad estable de
-- candidato entre elecciones de todas formas, candidate_code se reutiliza
-- por eleccion/mesa, no es una llave global).
--
-- eleccion: se protege por (anio, tipo_eleccion) -- no puede haber dos
-- elecciones del mismo tipo en el mismo anio en este dataset.
-- ==============================================================================

ALTER TABLE candidato
    ADD CONSTRAINT uq_candidato_nombre UNIQUE (nombre_candidato);

ALTER TABLE eleccion
    ADD CONSTRAINT uq_eleccion_anio_tipo UNIQUE (anio, tipo_eleccion);

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'candidato, eleccion',
    'UNIQUE(nombre_candidato) en candidato y UNIQUE(anio,tipo_eleccion) en eleccion, agregados antes de la primera carga del modulo electoral (scripts/23_cargar_dimensiones_electorales.py) -- Patron A del plan de mejoras, faltaba cerrarlo en estas dos tablas.',
    'sin_constraint',
    'uq_candidato_nombre + uq_eleccion_anio_tipo',
    'Daniel'
);

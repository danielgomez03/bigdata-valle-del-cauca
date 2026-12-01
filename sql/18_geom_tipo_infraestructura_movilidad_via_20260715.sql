-- ==============================================================================
-- geom + tipo_infraestructura + nombre + id_externo en movilidad_via -- 2026-07-15
-- Contexto: movilidad_via se cargo (script 27) sin geometria -- "no se carga
-- la geometria porque movilidad_via no tiene columna geom en el esquema"
-- (docstring original). Documentado como pendiente en Memoria Maestra v15 S3:
-- "movilidad_via no tiene campo para distinguir tipo de infraestructura".
-- Ahora se van a cargar rutas MIO (troncal/pretroncal/expresa/alimentadora,
-- MultiLineString) y ciclorutas (MultiLineString) -- datos genuinamente
-- espaciales que sin geom perderian todo su valor de mapa. Se agrega:
--   - geom (MultiLineString, 4326): NULL para los 6.619 tramos ya cargados
--     (script 27, sin coordenadas capturadas en su momento -- no se inventa
--     retroactivamente); poblada desde el primer registro para vias nuevas.
--   - tipo_infraestructura: distingue via/ciclo_ruta/transporte_masivo.
--     Los 6.619 registros existentes se backfillean a 'via' (es lo que son).
--   - nombre: las rutas MIO y ciclorutas traen nombre/codigo propio
--     (ej. "A01A", "CL 70") que tipo_via/estado no capturan.
--   - id_externo + UNIQUE(id_fuente, id_externo): mismo patron de proteccion
--     de duplicados que incidente_seguridad (sql/07_...), necesario porque
--     esta carga nueva reusa la tabla existente.
-- CORRECCION EN SITIO (2026-07-15): al aplicar esta migracion se encontro que
-- id_externo y UNIQUE(id_fuente, id_externo) ya existian en movilidad_via
-- (sql/15_id_externo_movilidad_ambiental_20260710.sql, que cubre tanto
-- movilidad_via como registro_ambiental -- no estaba reflejado en el DDL
-- consolidado que se leyo antes de escribir esta migracion). Se quitaron esas
-- 2 sentencias de aqui abajo para no fallar con "ya existe la columna".
-- ==============================================================================

ALTER TABLE movilidad_via
    ADD COLUMN geom geometry(MultiLineString, 4326);

CREATE INDEX idx_via_geom ON movilidad_via USING GIST(geom);

ALTER TABLE movilidad_via
    ADD COLUMN tipo_infraestructura VARCHAR(30)
        CHECK (tipo_infraestructura IN ('via', 'ciclo_ruta', 'transporte_masivo'));

UPDATE movilidad_via SET tipo_infraestructura = 'via' WHERE tipo_infraestructura IS NULL;

ALTER TABLE movilidad_via
    ADD COLUMN nombre VARCHAR(200);

COMMENT ON COLUMN movilidad_via.tipo_infraestructura IS
    'via (tramo de calle, sin geom -- carga original script 27), ciclo_ruta o transporte_masivo (rutas MIO/ciclorutas, con geom desde su carga).';
COMMENT ON COLUMN movilidad_via.geom IS
    'MultiLineString del tramo. NULL para las vias principales cargadas originalmente (script 27, sin coordenadas capturadas). Poblada para ciclorutas y rutas MIO desde su carga inicial.';

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'movilidad_via',
    'Se agregan geom (MultiLineString,4326), tipo_infraestructura, nombre e id_externo para poder cargar rutas MIO y ciclorutas como datos espaciales reales (antes la tabla solo tenia conteos por tipo_via/estado, sin geometria). Los 6.619 registros existentes se backfillean a tipo_infraestructura=via con geom NULL.',
    'sin_geom_sin_tipo',
    'geom + tipo_infraestructura + nombre',
    'Daniel'
);

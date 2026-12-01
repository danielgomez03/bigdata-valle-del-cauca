-- ==============================================================================
-- Columna geom en incidente_seguridad -- 2026-07-10
-- Contexto: la carga original (script 20) solo guardo cod_barrio, no la
-- coordenada exacta de cada homicidio -- los mapas de puntos hechos en esta
-- sesion (mapa_puntos_homicidios_cali_2021_v2.png) tuvieron que leer el
-- archivo crudo datos_raw/alcaldia_cali_seguridad/ps_os_homicidios.json
-- cada vez. Se agrega geom para no depender del archivo crudo en el futuro.
-- No aplica indice unico ni cambia la protección de duplicados existente
-- (UNIQUE(id_fuente,id_externo) ya cubre eso).
-- ==============================================================================

ALTER TABLE incidente_seguridad
    ADD COLUMN geom geometry(Point, 4326);

CREATE INDEX idx_incidente_geom ON incidente_seguridad USING GIST(geom);

COMMENT ON COLUMN incidente_seguridad.geom IS
    'Coordenada exacta del incidente (solo poblada para homicidios cargados via script 20/25 con fuente WFS ps_os_homicidios, que trae punto exacto). Poblada retroactivamente en script 25 desde el archivo crudo original, cruzando por id_externo (gid de la fuente).';

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'incidente_seguridad',
    'Columna geom (Point,4326) + indice GIST agregada para guardar la coordenada exacta de cada incidente, evitando depender del archivo crudo para mapas de puntos futuros. Poblada retroactivamente para los 17.536 homicidios ya cargados.',
    'sin_geom',
    'geom_agregada',
    'Daniel'
);

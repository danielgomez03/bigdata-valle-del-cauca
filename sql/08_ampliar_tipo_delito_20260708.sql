-- ==============================================================================
-- Ampliar incidente_seguridad.tipo_delito -- 2026-07-08
-- Patron F del plan de mejoras (Memoria v6 S2, "longitudes de columna
-- adivinadas, ya reventaron dos veces") -- esta es la tercera vez: la
-- categoria mas larga de homicidio del WFS IDESC ("Homicidios de terceros
-- ajenos a los hechos por disparos asociados a autores definidos en contexto
-- delincuenciales", con el prefijo "Homicidio - ") mide 125 caracteres contra
-- el VARCHAR(100) original, y abortaba toda la transaccion de carga.
-- ==============================================================================

ALTER TABLE incidente_seguridad
    ALTER COLUMN tipo_delito TYPE VARCHAR(200);

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'incidente_seguridad',
    'tipo_delito ampliado de VARCHAR(100) a VARCHAR(200) -- la categoria de homicidio mas larga del WFS IDESC (con prefijo "Homicidio - ") mide 125 caracteres y abortaba la carga. Patron F del plan de mejoras, tercera ocurrencia (ver capa_geografica.codigo 2026-07-01 y version_dato.version_anterior/nueva 2026-07-02).',
    'varchar_100',
    'varchar_200',
    'Daniel'
);

-- ==============================================================================
-- Mejoras de esquema — 2026-07-01
-- Contexto completo en documentacion/Archivos md/MEMORIA_MAESTRA_BigData_Valle_v4.md
-- ==============================================================================

-- 1) Tabla de referencia: combinaciones (tipo, nivel) validas para capa_geografica.
--    Antes no existia validacion alguna; se podia insertar tipo='manzana' nivel=99
--    por error de tipeo y nadie se enteraba. Los 8 pares vienen documentados desde
--    la Memoria Maestra v2 (seccion "Niveles definidos") pero nunca se habian
--    aplicado como constraint real en la BD.
CREATE TABLE IF NOT EXISTS nivel_geografico_valido (
    tipo                VARCHAR(50) NOT NULL,
    nivel               INTEGER     NOT NULL,
    geometria_esperada  VARCHAR(30) NOT NULL,
    PRIMARY KEY (tipo, nivel)
);

INSERT INTO nivel_geografico_valido (tipo, nivel, geometria_esperada) VALUES
    ('municipio',      2, 'MultiPolygon'),
    ('comuna',         3, 'MultiPolygon'),
    ('corregimiento',  3, 'MultiPolygon'),
    ('barrio',         4, 'MultiPolygon'),
    ('vereda',         4, 'MultiPolygon'),
    ('centro_poblado', 4, 'Point'),
    ('zona_urbana',    4, 'Polygon'),
    ('manzana',        5, 'MultiPolygon')
ON CONFLICT (tipo, nivel) DO NOTHING;

-- 2) FK compuesta desde capa_geografica hacia la tabla de referencia. A partir de
--    ahora Postgres rechaza cualquier combinacion tipo/nivel que no este en la
--    lista de arriba. Si en el futuro se agrega un nivel nuevo (por ejemplo
--    'sector_censal'), hay que darlo de alta aqui primero.
ALTER TABLE capa_geografica
    ADD CONSTRAINT fk_capa_geografica_nivel_valido
    FOREIGN KEY (tipo, nivel) REFERENCES nivel_geografico_valido (tipo, nivel);

-- 3) Registro de la migracion en version_dato para trazabilidad
INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'capa_geografica',
    'Se crea tabla nivel_geografico_valido (8 pares tipo/nivel documentados en la Memoria v2) y se agrega FK compuesta capa_geografica(tipo,nivel) -> nivel_geografico_valido(tipo,nivel). Antes no habia ninguna validacion de esta combinacion.',
    'sin_constraint',
    'fk_capa_geografica_nivel_valido',
    'Daniel'
);

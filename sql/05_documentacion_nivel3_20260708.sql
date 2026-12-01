-- ==============================================================================
-- Documentacion Nivel 3 del plan de mejoras (Memoria Maestra v6 S3) — 2026-07-08
-- Nivel 3 es solo documentar, no tocar el esquema. Se deja como COMMENT en la
-- propia BD (metadata real, visible con \d+ en psql o en cualquier cliente SQL)
-- en vez de solo en un documento externo que se puede desactualizar.
-- ==============================================================================

-- 14) Columnas diseñadas en el modelo original pero que hoy no se llenan (0%
--     poblado, confirmado con consulta). No son errores, pero generan
--     expectativas falsas si no se advierte.
COMMENT ON COLUMN fuente_dato.licencia IS
    'Diseñada pero sin uso: 0% poblado al 2026-07-08. No asumir que esta vacia por error de carga.';

COMMENT ON COLUMN barrio.estrato_predominante IS
    'Diseñada pero sin uso: 0% poblado al 2026-07-08. No asumir que esta vacia por error de carga.';

COMMENT ON COLUMN capa_geografica.padre_id IS
    'Diseñada pero sin uso: 0% poblado al 2026-07-08. La jerarquia real hoy se resuelve por codigo/tipo, no por esta FK autorreferencial.';

COMMENT ON COLUMN equivalencia_territorial.porcentaje_area IS
    'Diseñada pero sin uso: 0% poblado al 2026-07-08.';

COMMENT ON COLUMN equivalencia_territorial.observacion IS
    'Diseñada pero sin uso: 0% poblado al 2026-07-08.';

-- 15) divipole_municipio: PK simple (cod_divipole_mun), no compuesta con
--     cod_divipole_dep. Funciona porque el proyecto es solo Valle del Cauca hoy;
--     colisionaria si se agrega otro departamento. No se cambia sin necesidad
--     real de multi-departamento.
COMMENT ON TABLE divipole_municipio IS
    'PK no es compuesta con cod_divipole_dep -- valido solo mientras el proyecto cubra unicamente Valle del Cauca. Si se agrega otro departamento, revisar antes de cargar (riesgo de colision de codigo).';

-- 16) Inconsistencia de tipo de geometria real en capa_geografica: comuna y
--     corregimiento estan guardados 100% como Polygon simple; municipio y
--     zona_urbana estan mezclados (mitad Polygon, mitad MultiPolygon); mientras
--     nivel_geografico_valido declara MultiPolygon como tipo esperado para
--     todos. La tabla de validacion es documental, Postgres no fuerza el
--     subtipo de geometria (geometry(Geometry,4326) acepta cualquiera).
COMMENT ON TABLE nivel_geografico_valido IS
    'Documenta la combinacion (tipo,nivel) valida para capa_geografica via FK compuesta, pero geometria_esperada es solo referencial -- Postgres no la fuerza. Inconsistencia real conocida al 2026-07-08: comuna y corregimiento son 100% Polygon simple (no MultiPolygon como dice esta tabla); municipio y zona_urbana estan mezclados (Polygon y MultiPolygon en la misma tabla).';

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'varias (Nivel 3, ver descripcion)',
    'Nivel 3 del plan de mejoras (Memoria Maestra v6 S3): documentacion via COMMENT ON COLUMN/TABLE en fuente_dato.licencia, barrio.estrato_predominante, capa_geografica.padre_id, equivalencia_territorial.porcentaje_area/observacion (columnas diseñadas pero sin uso), divipole_municipio (limitacion de escala, PK no compuesta), y nivel_geografico_valido (inconsistencia real de tipo de geometria: Polygon vs MultiPolygon entre comuna/corregimiento/municipio/zona_urbana). Sin cambios de esquema, solo metadata.',
    'sin_documentar',
    'documentado_nivel3',
    'Daniel'
);

-- ==============================================================================
-- Correcciones encontradas al probar la carga de SECOP II -- 2026-07-14
-- ==============================================================================
-- 1) contrato_publico.id_contratista no tenia indice. Cada DELETE/UPDATE sobre
--    contratista obliga a Postgres a verificar la FK escaneando las 562K filas
--    de contrato_publico completas -- una prueba de idempotencia (correr el
--    script de carga 2 veces) genero 1283 contratistas duplicados (nit NULL,
--    ver punto 2) y borrarlos tardo minutos por esta falta de indice. Mismo
--    patron que ya tiene id_entidad (ver sql/01_modelo_definitivo_v2.sql).
--
-- 2) entidad_publica y contratista solo tenian UNIQUE(nit) (sql/16_...), que
--    en Postgres no protege filas con nit NULL entre si (NULL <> NULL). Para
--    contratistas sin NIT identificable (consorcios/uniones temporales donde
--    documento_proveedor trae texto en vez de numero, ~2.500 de 103.682) esto
--    significa que reejecutar el script de carga los duplica -- confirmado
--    empiricamente: la prueba de idempotencia de esta sesion genero
--    exactamente 1283 duplicados, todos con nit NULL, uno por cada nombre
--    repetido. Se agrega UNIQUE parcial por nombre solo para las filas sin
--    nit, y el script de carga pasa a usar ON CONFLICT DO NOTHING sin target
--    explicito (cubre ambos indices UNIQUE a la vez).
-- ==============================================================================

CREATE INDEX idx_contrato_contratista ON contrato_publico(id_contratista);

CREATE UNIQUE INDEX uq_contratista_nombre_sin_nit
    ON contratista(nombre) WHERE nit IS NULL;

CREATE UNIQUE INDEX uq_entidad_publica_nombre_sin_nit
    ON entidad_publica(nombre) WHERE nit IS NULL;

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'contrato_publico, contratista, entidad_publica',
    'Indice en contrato_publico.id_contratista (FK sin indice hacia verificaciones de constraint lentas) + UNIQUE parcial por nombre en contratista/entidad_publica para filas sin NIT identificable -- corrige duplicados reales encontrados en la prueba de idempotencia de la carga SECOP II (1283 contratistas duplicados, todos nit NULL).',
    'sin_indice_contratista',
    'idx_contrato_contratista + 2 uniques parciales',
    'Daniel'
);

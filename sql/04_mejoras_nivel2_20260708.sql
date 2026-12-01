-- ==============================================================================
-- Mejoras de esquema — Nivel 2 del plan de la Memoria Maestra v6 §3 — 2026-07-08
-- Contexto completo en documentacion/Archivos md/MEMORIA_MAESTRA_BigData_Valle_v6.md
-- (Patron A: duplicados sin proteccion en BD, solo en Python; Patron C: columnas
-- tipo sin CHECK; Patron G: columna obligatoria por diseno pero NULLABLE).
-- Verificado contra datos reales antes de aplicar: sin duplicados en fuente_dato
-- ni corregimiento, partido vacia (0 filas), comuna.tipo solo tiene
-- ('comuna','localidad'), centro_poblado.tipo solo tiene ('CP','CM'),
-- manzana.cod_seccion 100% poblado, capa_geografica.codigo IS NULL solo en las
-- 42 filas historicas con vigente=false.
-- ==============================================================================

-- 8) fuente_dato: evita registrar la misma fuente dos veces (bug que ya causo
--    duplicacion de capa_geografica el 2026-07-01 por falta de proteccion real).
ALTER TABLE fuente_dato
    ADD CONSTRAINT uq_fuente_dato_entidad_dataset UNIQUE (entidad, nombre_dataset);

-- 9) partido: nombre_partido unico. Tabla vacia hoy (modulo electoral sin cargar),
--    por eso no hace falta normalizar texto todavia -- la normalizacion de
--    codificacion (ej. "PACTO HISTORICO" con caracteres corruptos en la fuente)
--    se debe aplicar en el ETL de carga electoral (Nivel 1, pendiente), antes de
--    insertar, para que este UNIQUE no rechace variantes del mismo partido.
ALTER TABLE partido
    ADD CONSTRAINT uq_partido_nombre UNIQUE (nombre_partido);

-- 10) corregimiento: mismo patron A, nivel municipio+nombre.
ALTER TABLE corregimiento
    ADD CONSTRAINT uq_corregimiento_municipio_nombre UNIQUE (cod_municipio, nombre);

-- 11) CHECK en columnas tipo que hoy no tienen proteccion (Patron C).
ALTER TABLE comuna
    ADD CONSTRAINT chk_comuna_tipo CHECK (tipo IN ('comuna', 'localidad'));

ALTER TABLE centro_poblado
    ADD CONSTRAINT chk_centro_poblado_tipo CHECK (tipo IN ('CP', 'CM'));

-- 12) manzana.cod_seccion es obligatoria por diseno pero quedo NULLABLE
--     (Patron G). Hoy 100% poblado, no rompe nada.
ALTER TABLE manzana
    ALTER COLUMN cod_seccion SET NOT NULL;

-- 13) capa_geografica.codigo: no puede ser NOT NULL puro porque rompe las 42
--     filas historicas de GADM (vigente=false). CHECK equivalente que si permite
--     detectar el error real: codigo NULL en una fila vigente.
ALTER TABLE capa_geografica
    ADD CONSTRAINT chk_capa_geografica_codigo CHECK (codigo IS NOT NULL OR vigente = false);

-- Registro de la migracion en version_dato para trazabilidad
INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'fuente_dato, partido, corregimiento, comuna, centro_poblado, manzana, capa_geografica',
    'Nivel 2 del plan de mejoras (Memoria Maestra v6 S3): UNIQUE(entidad,nombre_dataset) en fuente_dato, UNIQUE(nombre_partido) en partido, UNIQUE(cod_municipio,nombre) en corregimiento, CHECK en comuna.tipo y centro_poblado.tipo, manzana.cod_seccion NOT NULL, CHECK(codigo IS NOT NULL OR vigente=false) en capa_geografica. Cierra el Patron A (duplicados sin proteccion real en BD) para el resto de tablas afectadas y el Patron C/G de columnas sin restriccion.',
    'sin_constraints_nivel2',
    'nivel2_aplicado',
    'Daniel'
);

-- ==============================================================================
-- Columna ronda en eleccion -- 2026-07-09
-- Bug encontrado al cargar resultado_electoral (script 24): la Presidencial
-- de Colombia tiene 2 vueltas cuando ningun candidato supera el 50% en la
-- primera (paso en 2018 y en 2022, confirmado en el archivo fuente: columna
-- "round" con valores 1/2 solo para PRESIDENTE, vacia para el resto de
-- corporaciones que no tienen segunda vuelta). El esquema original de
-- eleccion no contemplaba esto -- se cargaron erroneamente ambas vueltas
-- bajo el mismo id_eleccion, y el UNIQUE de resultado_electoral fusiono
-- ambas vueltas en una sola fila por mesa/candidato, perdiendo datos reales
-- (verificado: 22.834 de 26.463 grupos "duplicados" tenian votos DISTINTOS
-- entre si -- no eran duplicados inofensivos, eran resultados de rondas
-- distintas). resultado_electoral se trunca aparte antes de recargar
-- (ver mensaje de la sesion), esta migracion solo corrige el esquema.
-- ==============================================================================

ALTER TABLE eleccion
    ADD COLUMN ronda INTEGER;
COMMENT ON COLUMN eleccion.ronda IS
    'Vuelta electoral: 1 o 2 solo para presidente (cuando hay segunda vuelta). NULL para el resto de corporaciones (gobernador, asamblea, alcalde, concejo, jal), que en Colombia no tienen segunda vuelta.';

ALTER TABLE eleccion
    DROP CONSTRAINT uq_eleccion_anio_tipo;

ALTER TABLE eleccion
    ADD CONSTRAINT uq_eleccion_anio_tipo_ronda UNIQUE NULLS NOT DISTINCT (anio, tipo_eleccion, ronda);

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'eleccion',
    'Columna ronda agregada (1/2 solo para presidente, NULL para el resto) tras descubrir que la Presidencial 2018 y 2022 tienen 2 vueltas y el esquema original las fusionaba bajo el mismo id_eleccion, causando perdida de datos en resultado_electoral (22.834 grupos con votos distintos fusionados incorrectamente). UNIQUE(anio,tipo_eleccion) reemplazado por UNIQUE NULLS NOT DISTINCT (anio,tipo_eleccion,ronda).',
    'uq_eleccion_anio_tipo',
    'uq_eleccion_anio_tipo_ronda',
    'Daniel'
);

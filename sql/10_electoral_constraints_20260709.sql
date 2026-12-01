-- ==============================================================================
-- Constraints del modulo electoral (Nivel 1 del plan de mejoras, Memoria v6 S3
-- puntos 4 y 5) -- 2026-07-09
-- Contexto completo en documentacion/Archivos md/MEMORIA_MAESTRA_BigData_Valle_v6.md
-- y v11 (sesion que ejecuta esto).
--
-- Desviacion del plan original: v6 proponia un centinela id_mesa=-1 para
-- evitar que NULL rompiera el UNIQUE de resultado_electoral. Al inspeccionar
-- el archivo fuente (combined_dots_v4_VALLE.csv, 3.411.402 filas) se
-- confirmo que voting_table_number NUNCA viene vacio -- id_mesa siempre sera
-- un valor real, el centinela no aplica ahi. El problema real de NULL esta
-- en id_candidato/id_partido: 288.735 filas son votos especiales (blanco,
-- nulo, no marcada) con candidate_code en {00996,00997,00998}, que por
-- diseno del esquema van con id_candidato/id_partido NULL (ver comentario
-- de la tabla). Con un UNIQUE normal, Postgres trata cada NULL como
-- distinto -- dos filas de "votos en blanco" para la misma mesa no
-- colisionarian, permitiendo duplicados silenciosos al reejecutar la carga.
-- Postgres 17 (version de esta instancia) soporta UNIQUE NULLS NOT
-- DISTINCT (desde PG15): logra el mismo objetivo que el centinela --un
-- UNIQUE normal, sin indices parciales-- sin necesidad de inventar una fila
-- ficticia en candidato/partido ni un valor -1. Es la opcion mas simple de
-- mantener, que era el criterio original para preferir el centinela.
-- ==============================================================================

-- 5) UNIQUE(id_puesto, numero_mesa) en mesa_votacion.
ALTER TABLE mesa_votacion
    ADD CONSTRAINT uq_mesa_puesto_numero UNIQUE (id_puesto, numero_mesa);

-- 4) Proteccion de duplicados en resultado_electoral.
ALTER TABLE resultado_electoral
    ADD CONSTRAINT uq_resultado_electoral
    UNIQUE NULLS NOT DISTINCT (id_eleccion, id_puesto, id_mesa, id_candidato, id_partido, tipo_voto);

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'mesa_votacion, resultado_electoral',
    'Nivel 1 puntos 4 y 5 del plan de mejoras: UNIQUE(id_puesto,numero_mesa) en mesa_votacion; UNIQUE NULLS NOT DISTINCT (id_eleccion,id_puesto,id_mesa,id_candidato,id_partido,tipo_voto) en resultado_electoral. Se reemplazo el centinela id_mesa=-1 propuesto originalmente por NULLS NOT DISTINCT (PG17) tras confirmar que id_mesa nunca es NULL en la fuente real y que el problema de NULL esta en id_candidato/id_partido (votos especiales), no en id_mesa.',
    'sin_constraint',
    'uq_resultado_electoral_nulls_not_distinct',
    'Daniel'
);

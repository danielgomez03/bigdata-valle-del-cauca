-- ==============================================================================
-- Idempotencia de capa_geografica -- 2026-07-02
-- Contexto: al reorganizar carpetas se detecto que 03_cargar_centro_poblado.py,
-- 09_cargar_manzana.py y 10_cargar_barrios.py insertan en capa_geografica SIN
-- ninguna proteccion contra reinsercion -- correr el script dos veces duplica
-- filas (se confirmo en vivo: barrio paso de 339 a 678 al reejecutar 10).
--
-- El diseño original YA preveia versionado: "vigente=false en la vieja, insertar
-- la nueva, nunca borrar" (decision de diseño #10 de la memoria). Por eso NO se
-- puede poner un UNIQUE(tipo,codigo) a secas -- eso rompería el versionado
-- intencional. La solucion correcta es un indice unico PARCIAL: solo exige
-- unicidad entre las filas vigentes.
-- ==============================================================================

CREATE UNIQUE INDEX IF NOT EXISTS uq_capa_geografica_tipo_codigo_vigente
    ON capa_geografica (tipo, codigo)
    WHERE vigente = true;

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'capa_geografica',
    'Indice unico parcial (tipo,codigo) WHERE vigente=true para permitir ON CONFLICT en los scripts de carga y evitar duplicados al reejecutar. No aplica UNIQUE estricto para no romper el versionado historico (vigente=false en reemplazos).',
    'sin_indice_unico',
    'con_indice_parcial',
    'Daniel'
);

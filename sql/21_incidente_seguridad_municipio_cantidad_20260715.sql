-- ==============================================================================
-- incidente_seguridad: soporte para nivel MUNICIPIO + cantidad agregada -- 2026-07-15
-- Contexto: incidente_seguridad solo admitia cod_barrio NOT NULL (disenada
-- para homicidios/comparendos de la Alcaldia de Cali, que si traen barrio
-- exacto). Las fuentes nacionales de la Policia Nacional (SIEDCO) para
-- hurtos, violencia intrafamiliar, lesiones personales, extorsion y
-- homicidios en accidente de transito -- exactamente lo que pedia el
-- documento fundacional y quedaba pendiente en Memoria Maestra v17 S5 --
-- solo reportan a nivel de MUNICIPIO, nunca de barrio (por diseno del
-- sistema policial, no un hueco de esta carga). Sin este cambio de esquema
-- esos 5 datasets no se podrian cargar en absoluto.
--
-- Se agrega:
--   - cod_municipio (nullable, FK a municipio): para incidentes que solo
--     tienen resolucion municipal.
--   - cod_barrio se vuelve NULLABLE (antes NOT NULL), con un CHECK que exige
--     al menos uno de los dos -- mismo patron ya usado en la tabla barrio
--     (CONSTRAINT barrio_tiene_referencia).
--   - cantidad (INTEGER, default 1): las fuentes de Policia Nacional vienen
--     PRE-AGREGADAS (una fila = "N victimas de tal delito en tal municipio,
--     tal fecha, tal genero/grupo etario"), no una fila por victima. En vez
--     de inflar la tabla explotando cada fila en N filas identicas (lo que
--     ademas rompe la idea de id_externo unico por fila de la fuente), se
--     guarda la fila tal cual con su cantidad. Los eventos ya cargados
--     (homicidios, comparendos -- 1 fila = 1 caso real) quedan en cantidad=1,
--     consistente con su granularidad real.
-- ==============================================================================

ALTER TABLE incidente_seguridad
    ADD COLUMN cod_municipio VARCHAR(10) REFERENCES municipio(cod_municipio);

ALTER TABLE incidente_seguridad
    ALTER COLUMN cod_barrio DROP NOT NULL;

ALTER TABLE incidente_seguridad
    ADD CONSTRAINT incidente_tiene_referencia CHECK (
        cod_barrio IS NOT NULL OR cod_municipio IS NOT NULL
    );

ALTER TABLE incidente_seguridad
    ADD COLUMN cantidad INTEGER NOT NULL DEFAULT 1;

CREATE INDEX idx_incidente_municipio ON incidente_seguridad(cod_municipio);

COMMENT ON COLUMN incidente_seguridad.cod_municipio IS
    'Usado cuando la fuente solo resuelve a nivel municipio (Policia Nacional / SIEDCO: hurtos, VIF, lesiones, extorsion, homicidios en transito). NULL para incidentes con barrio conocido (homicidios/comparendos IDESC Cali).';
COMMENT ON COLUMN incidente_seguridad.cantidad IS
    'Numero de victimas/casos que representa la fila. 1 para eventos individuales (homicidios, comparendos). >1 para filas pre-agregadas de fuentes nacionales (Policia Nacional).';

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'incidente_seguridad',
    'Se agrega cod_municipio (nullable) + CHECK(cod_barrio o cod_municipio) + cantidad (default 1), para poder cargar hurtos/VIF/lesiones/extorsion/homicidios-transito de Policia Nacional, que solo resuelven a nivel municipio y vienen pre-agregados (no 1 fila = 1 caso).',
    'solo_cod_barrio_not_null',
    'cod_municipio + cantidad agregados',
    'Daniel'
);

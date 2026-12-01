-- Cierre de "salud" del documento fundacional (Memoria Maestra v19 -> continuidad):
-- equipamiento_social solo admitia cod_barrio NOT NULL, por lo que estaba
-- limitada a Cali (unico municipio con barrios cargados). El REPS del
-- Ministerio de Salud resuelve a nivel de SEDE con municipio (DANE 5
-- digitos), no barrio -- mismo patron ya aplicado a incidente_seguridad
-- (sql/21), demografia_detalle/demografia_socioeconomica (sql/22-23) e
-- indicador_socioeconomico: agregar cod_municipio nullable, volver
-- cod_barrio nullable, CHECK de al menos uno de los dos.
ALTER TABLE equipamiento_social ADD COLUMN cod_municipio VARCHAR(5) REFERENCES municipio(cod_municipio);
ALTER TABLE equipamiento_social ALTER COLUMN cod_barrio DROP NOT NULL;
ALTER TABLE equipamiento_social ADD CONSTRAINT chk_equipsocial_barrio_o_municipio
    CHECK (cod_barrio IS NOT NULL OR cod_municipio IS NOT NULL);
CREATE INDEX idx_equipsocial_municipio ON equipamiento_social(cod_municipio);

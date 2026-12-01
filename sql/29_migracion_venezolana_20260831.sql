-- Primera fuente de migracion internacional del proyecto (Memoria Maestra
-- v19 -> continuidad, 2026-08-31). Fuente: Unidad Administrativa Especial
-- Migracion Colombia, "Pre registros Estatuto Temporal de Proteccion para
-- Migrantes Venezolanos - ETPV" (Socrata 6eyy-q57b).
--
-- LIMITACION DE GRANULARIDAD (documentada aqui a proposito): esta fuente
-- SOLO resuelve a nivel DEPARTAMENTO, igual que la GEIH -- no existe
-- desagregacion municipal en ningun dataset abierto de Migracion Colombia
-- encontrado hasta ahora. Por eso NO tiene cod_municipio, tiene
-- cod_departamento (siempre '76' para este proyecto, pero se deja el campo
-- por si se amplia a otros departamentos despues).
CREATE TABLE migracion_venezolana (
    id_registro    SERIAL PRIMARY KEY,
    cod_departamento VARCHAR(2) NOT NULL REFERENCES departamento(cod_departamento),
    sexo           VARCHAR(20),
    rango_edad     VARCHAR(30),
    anio_dato      INTEGER NOT NULL,
    mes            VARCHAR(15),
    cantidad       INTEGER NOT NULL,
    id_fuente      INTEGER REFERENCES fuente_dato(id_fuente),
    id_externo     VARCHAR(64) NOT NULL,
    UNIQUE (id_fuente, id_externo)
);

CREATE INDEX idx_migravzla_depto ON migracion_venezolana(cod_departamento);
CREATE INDEX idx_migravzla_anio ON migracion_venezolana(anio_dato);

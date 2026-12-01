-- Primera fuente de causas de muerte del proyecto (Memoria Maestra v19 ->
-- continuidad, 2026-08-31). Fuente: Gobernacion del Valle del Cauca,
-- "Caracteristicas demograficas de las defunciones en el Valle del Cauca"
-- (Socrata 89ga-8srr). Tabla general por causa (no solo mortalidad
-- materna) para poder reutilizarla en sesiones futuras con otros grupos
-- diagnosticos de la misma fuente (hoy solo se carga "EMBARAZO PARTO Y
-- PUERPERIO", equivalente al capitulo O00-O99 de la CIE-10 = mortalidad
-- materna).
CREATE TABLE defuncion_causa (
    id_registro           SERIAL PRIMARY KEY,
    cod_municipio          VARCHAR(5) NOT NULL REFERENCES municipio(cod_municipio),
    anio_dato              INTEGER NOT NULL,
    tipo                   VARCHAR(20),          -- FETAL / NO FETAL
    grupo_diagnostico       VARCHAR(100) NOT NULL, -- capitulo CIE-10 en texto (ej. EMBARAZO PARTO Y PUERPERIO)
    subgrupo_diagnostico     VARCHAR(150),
    codigo_cie10            VARCHAR(10),
    sexo                   VARCHAR(20),
    curso_de_vida            VARCHAR(40),
    cantidad               INTEGER NOT NULL DEFAULT 1,  -- eventos agregados (fuente evento-por-evento)
    id_fuente              INTEGER REFERENCES fuente_dato(id_fuente),
    id_externo              VARCHAR(64) NOT NULL,
    UNIQUE (id_fuente, id_externo)
);

CREATE INDEX idx_defuncion_municipio ON defuncion_causa(cod_municipio);
CREATE INDEX idx_defuncion_grupo ON defuncion_causa(grupo_diagnostico);
CREATE INDEX idx_defuncion_anio ON defuncion_causa(anio_dato);

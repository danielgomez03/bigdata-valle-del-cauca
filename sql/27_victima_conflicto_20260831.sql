-- Primera fuente de victimas del conflicto armado del proyecto (Memoria
-- Maestra v19 -> continuidad, 2026-08-31). Fuente: Unidad para las Victimas,
-- "Cifras de Victimas Municipal" (Socrata ykxr-xynr). NO distingue hecho
-- victimizante (desplazamiento, homicidio, desaparicion, etc. van todos
-- juntos en "eventos") -- es un acumulado historico de TODAS las victimas
-- registradas en el RUV, no solo desplazamiento forzado. Documentado como
-- limitacion en el script de carga.
--
-- Tabla dedicada (no encaja en indicador_socioeconomico: esa tabla tiene
-- una sola dimension "zona", esta fuente cruza 4 dimensiones a la vez --
-- sexo, etnia, discapacidad, ciclo_vital -- colapsarla habria perdido
-- informacion real).
CREATE TABLE victima_conflicto (
    id_registro         SERIAL PRIMARY KEY,
    cod_municipio        VARCHAR(5) NOT NULL REFERENCES municipio(cod_municipio),
    sexo                 VARCHAR(20),
    etnia                VARCHAR(60),
    discapacidad         VARCHAR(30),
    ciclo_vital          VARCHAR(30),
    personas_ocurrencia   INTEGER,   -- victimizadas EN este municipio
    personas_declaracion  INTEGER,   -- que declararon el hecho aqui
    personas_ubicacion    INTEGER,   -- que residen aqui actualmente (receptor)
    sujetos_atencion      INTEGER,   -- con atencion activa
    eventos               INTEGER,   -- hechos victimizantes (una persona puede tener varios)
    fecha_corte           DATE NOT NULL,
    id_fuente            INTEGER REFERENCES fuente_dato(id_fuente),
    id_externo            VARCHAR(64) NOT NULL,
    UNIQUE (id_fuente, id_externo)
);

CREATE INDEX idx_victima_municipio ON victima_conflicto(cod_municipio);
CREATE INDEX idx_victima_corte ON victima_conflicto(fecha_corte);

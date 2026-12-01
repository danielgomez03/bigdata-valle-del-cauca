-- Primera tabla de la base inmobiliaria/catastral (Memoria Maestra v20 -> v21).
-- Fuente: UAEC del Valle del Cauca (Gobernacion), gestor catastral habilitado
-- desde nov-2020 para 24 de los 42 municipios del Valle (IGAC no tiene
-- intervencion catastral aqui desde esa fecha -- investigado y confirmado en
-- v20, NO es el IGAC nacional). Dataset alfanumerico Socrata jwc8-hfx2,
-- licencia CC BY-SA 4.0 (exige atribucion, registrada en fuente_dato).
--
-- LIMITACIONES DE LA FUENTE (documentadas aqui para que nadie asuma mas de lo
-- que hay al consultar la tabla):
--   - SIN GEOMETRIA: es un registro alfanumerico (like R1), no trae poligono
--     de predio. No cruza con capa_geografica ni tiene columna geom.
--   - SIN AVALUO CATASTRAL: no trae valor/avaluo del predio -- sigue siendo
--     el hueco real de la base inmobiliaria, esta tabla NO lo resuelve.
--   - SOLO 24/42 municipios (los del gestor UAEC) -- Cali y otros 17
--     municipios con gestor catastral propio no estan aqui.
--   - anio_dato viene fijo en 2024 para el 100% de las filas verificado antes
--     de cargar -- es un snapshot, no una serie temporal.
--
-- cod_municipio: el dato fuente NO trae el codigo DANE de 5 digitos directo
-- -- codigo_dpto_mpio viene SIN el prefijo de departamento y sin ceros a la
-- izquierda (ej. Yumbo="892", Alcala="20"). Se reconstruye en el script de
-- carga como codigo_departamento.zfill(2) + codigo_dpto_mpio.zfill(3).
-- Verificado contra el NPN de la propia fuente (que SI trae el codigo DANE
-- completo en sus primeros 5 digitos): coincide exactamente.
CREATE TABLE predio_catastral (
    id_predio               SERIAL PRIMARY KEY,
    cod_municipio           VARCHAR(5) NOT NULL REFERENCES municipio(cod_municipio),
    npn                     VARCHAR(30) NOT NULL,   -- numero predial nacional, 30 digitos
    destinacion_economica   VARCHAR(60),
    area_terreno_m2         NUMERIC,
    area_construida_m2      NUMERIC,
    anio_dato               INTEGER,
    id_fuente               INTEGER REFERENCES fuente_dato(id_fuente),
    id_externo              VARCHAR(30) NOT NULL,   -- = npn (garantizado unico por la fuente)
    UNIQUE (id_fuente, id_externo)
);

CREATE INDEX idx_predio_municipio ON predio_catastral(cod_municipio);
CREATE INDEX idx_predio_destinacion ON predio_catastral(destinacion_economica);

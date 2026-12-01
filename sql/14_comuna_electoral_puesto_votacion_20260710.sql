-- ==============================================================================
-- cod_comuna_electoral / cod_corregimiento_electoral en puesto_votacion
-- 2026-07-10
-- Cruce del comuna_code de Registraduria (Nivel 1 punto 6 del plan de
-- mejoras, Memoria v6 S3) contra nuestras propias tablas comuna/corregimiento.
--
-- Hallazgo importante: el comuna_code/comuna_name del archivo NO es estable
-- entre anios para el mismo puesto de votacion (91% de los puestos con
-- comuna/localidad cambian de comuna_name entre 2019 y 2023 -- ej. un
-- puesto en Buga es comuna 2 en 2019 y comuna 1 en 2023). Esto es
-- redistritacion real entre elecciones, no un error de formato -- dentro de
-- un mismo anio (2023 verificado) es 100% estable. Por eso este cruce usa
-- SOLO el anio mas reciente (2023, ultima eleccion regional) como la
-- comuna "vigente" -- igual criterio de aproximacion que ya se uso para
-- cod_barrio_aproximado (no autoritativo, puede no coincidir con anios
-- anteriores).
-- ==============================================================================

ALTER TABLE puesto_votacion
    ADD COLUMN cod_comuna_electoral VARCHAR(20) REFERENCES comuna(cod_comuna),
    ADD COLUMN cod_corregimiento_electoral VARCHAR(20) REFERENCES corregimiento(cod_corregimiento);

COMMENT ON COLUMN puesto_votacion.cod_comuna_electoral IS
    'Comuna/localidad del puesto segun el comuna_code de Registraduria, resuelto SOLO con datos de 2023 (ultima eleccion regional) -- puede no coincidir con la comuna reportada en 2019 por redistritacion real entre elecciones. NULL si el municipio no tiene comunas formales o si nuestra tabla comuna no tiene esa comuna especifica cargada (ej. Palmira solo tiene comunas 1-7 cargadas, la fuente electoral muestra hasta la 16).';

COMMENT ON COLUMN puesto_votacion.cod_corregimiento_electoral IS
    'Igual que cod_comuna_electoral pero para corregimientos rurales, resuelto solo con datos de 2023.';

INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable)
VALUES (
    'puesto_votacion',
    'Columnas cod_comuna_electoral y cod_corregimiento_electoral agregadas (Nivel 1 punto 6 del plan de mejoras) para cruzar el comuna_code de Registraduria contra comuna/corregimiento propios. Se descubrio que el comuna_code no es estable entre elecciones (redistritacion real) -- el cruce usa solo 2023 como referencia vigente, documentado como aproximado igual que cod_barrio_aproximado.',
    'sin_cruce_comuna_electoral',
    'cruce_2023_agregado',
    'Daniel'
);

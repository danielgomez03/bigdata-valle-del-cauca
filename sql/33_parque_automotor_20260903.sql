-- Memoria Maestra v21 -> v22, Tarea 1. Fuente ya identificada en sesiones
-- anteriores como lista pero nunca cargada: RUNT 2.0 (Ministerio de
-- Transporte), dataset Socrata u3vn-bdcy "CRECIMIENTO DEL PARQUE AUTOMOTOR
-- RUNT2.0", datos.gov.co. Verificado en vivo antes de cargar (2026-09-03):
-- sigue publicado, snapshot unico julio-2026 (191.293 filas nacional, un
-- solo mes/anio de publicacion -- no es serie historica pese al nombre
-- "crecimiento").
--
-- Es un cubo PRE-AGREGADO, no un registro por vehiculo: cada fila es
-- (departamento, municipio, tipo_servicio, clase_vehiculo, estado_vehiculo,
-- anio_de_registro) -> cantidad de vehiculos. Grano verificado unico antes
-- de cargar (HAVING count(*) > 1 sobre esa combinacion = vacio en el
-- subconjunto Valle del Cauca).
--
-- COBERTURA REAL: 28/42 municipios del Valle tienen filas en esta fuente
-- (verificado, no es limitacion de la consulta -- los otros 14 -- Argelia,
-- Calima, El Aguila, El Cairo, El Dovio, La Victoria, Obando, Restrepo,
-- Riofrio, San Pedro, Toro, Trujillo, Ulloa, Versalles -- simplemente no
-- tienen registros en el dataset fuente). Cali aparece como "CALI" en la
-- fuente, se mapea a cod_municipio 76001 (Santiago de Cali en nuestra BD).
--
-- anio_registro: el dato fuente trae anos de registro/modelo desde 1900
-- (probable valor "sin dato"/placeholder, no se elimina ni se reinterpreta
-- -- se carga tal cual) hasta el presente.
CREATE TABLE parque_automotor (
    id_parque           SERIAL PRIMARY KEY,
    cod_municipio        VARCHAR(5) NOT NULL REFERENCES municipio(cod_municipio),
    tipo_servicio         VARCHAR(30),
    clase_vehiculo        VARCHAR(40),
    estado_vehiculo       VARCHAR(20),
    anio_registro         INTEGER,
    cantidad              INTEGER NOT NULL,
    anio_dato             INTEGER,
    id_fuente             INTEGER REFERENCES fuente_dato(id_fuente),
    id_externo            VARCHAR(64) NOT NULL,   -- hash del grano (municipio+servicio+clase+estado+anio_registro)
    UNIQUE (id_fuente, id_externo)
);

CREATE INDEX idx_parque_municipio ON parque_automotor(cod_municipio);
CREATE INDEX idx_parque_clase ON parque_automotor(clase_vehiculo);
CREATE INDEX idx_parque_estado ON parque_automotor(estado_vehiculo);

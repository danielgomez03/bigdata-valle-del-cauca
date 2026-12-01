-- Memoria Maestra v19 -> continuidad: tabla nueva para accidentalidad vial de
-- Cali con DIRECCION (algo que ninguna fuente cargada hasta ahora traia --
-- homicidios en accidente de transito de la Policia solo resuelve a nivel
-- municipio). Fuente: datos.cali.gov.co, Secretaria de Movilidad
-- ("Siniestralidad en Santiago de Cali" y "Lesionados en accidentes de
-- transito"). La direccion viene en texto libre ("Carrera 56 Con Calle 1 A"),
-- no hay coordenadas ni codigo de via oficial -- se normalizan hasta 2 vias
-- por accidente (via_1/via_2) con una expresion regular en el script de
-- carga (49_cargar_accidentalidad_cali.py), sin geometria.
CREATE TABLE accidente_transito (
    id_accidente        SERIAL PRIMARY KEY,
    cod_municipio       VARCHAR(5) NOT NULL REFERENCES municipio(cod_municipio),
    fecha_ocurrencia    DATE,
    anio_dato           INTEGER,
    tipo_accidente      VARCHAR(20) NOT NULL
                         CHECK (tipo_accidente IN ('con_fallecido','con_lesionado','solo_danos')),
    clase_accidente     VARCHAR(60),      -- atropello / volcamiento / choque / caida de ocupante...
    direccion_reporte   TEXT,             -- texto crudo de la fuente (algunas filas traen notas largas del agente, no solo la dirección)
    via_1               VARCHAR(30),      -- normalizada: "CARRERA 56"
    via_2               VARCHAR(30),
    actor_automovil     BOOLEAN,
    actor_moto          BOOLEAN,
    actor_ciclista      BOOLEAN,
    actor_peaton        BOOLEAN,
    id_fuente           INTEGER REFERENCES fuente_dato(id_fuente),
    id_externo          VARCHAR(40) NOT NULL,
    UNIQUE (id_fuente, id_externo)
);

CREATE INDEX idx_accidente_municipio ON accidente_transito(cod_municipio);
CREATE INDEX idx_accidente_via1 ON accidente_transito(via_1);
CREATE INDEX idx_accidente_via2 ON accidente_transito(via_2);
CREATE INDEX idx_accidente_anio ON accidente_transito(anio_dato);

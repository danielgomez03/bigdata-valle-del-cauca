-- Memoria Maestra v22 -> v23. El usuario pidio completar la base electoral
-- desde 2014 en adelante. 2014 (Presidente+Congreso) y 2015 (Territoriales)
-- NO estan disponibles como archivos MMV mesa a mesa en el observatorio de
-- la Registraduria -- solo se distribuyen como instaladores .exe de una
-- aplicacion de escritorio del 2014/2015 (verificado en vivo, se descargaron
-- y se confirmo que son ejecutables de Windows + runtime de Java, no datos;
-- no se instalaron ni ejecutaron). Fuente alternativa real encontrada:
-- CEDAE (Datasketch, cedae.dskt.ch) republica resultados oficiales de la
-- Registraduria desde 1958, en CSV, PERO a nivel de MUNICIPIO -- no trae
-- puesto ni mesa. Es una granularidad real y genuinamente distinta a la de
-- `resultado_electoral` (que es mesa a mesa para 2018 en adelante) -- se usa
-- una tabla nueva en vez de forzar una mesa/puesto inventados.
--
-- Cubre: presidencial 2014 (1a y 2a vuelta), senado 2014, camara 2014,
-- alcaldia 2015, gobernacion 2015, asamblea 2015, concejo 2015. (JAL 2015 no
-- esta publicado en esta fuente; se documenta como hueco, no se inventa.)
--
-- Votos especiales: mismos codigos 996/997/998 (blanco/nulo/no_marcada) que
-- el resto del proyecto -- verificado en la fuente antes de cargar.
CREATE TABLE resultado_electoral_municipio (
    id_resultado_mun    SERIAL PRIMARY KEY,
    id_eleccion          INTEGER NOT NULL REFERENCES eleccion(id_eleccion),
    cod_municipio         VARCHAR(5) NOT NULL REFERENCES municipio(cod_municipio),
    id_candidato          INTEGER REFERENCES candidato(id_candidato),
    id_partido            INTEGER REFERENCES partido(id_partido),
    tipo_voto             VARCHAR(20) NOT NULL
                          CHECK (tipo_voto IN ('candidato','blanco','nulo','no_marcada')),
    votos                 INTEGER NOT NULL CHECK (votos >= 0),
    curules               INTEGER,
    id_fuente             INTEGER REFERENCES fuente_dato(id_fuente),
    UNIQUE NULLS NOT DISTINCT (id_eleccion, cod_municipio, id_candidato, id_partido, tipo_voto)
);

CREATE INDEX idx_resmun_eleccion ON resultado_electoral_municipio(id_eleccion);
CREATE INDEX idx_resmun_municipio ON resultado_electoral_municipio(cod_municipio);

-- Complemento a la base inmobiliaria/catastral (Memoria Maestra v20 -> v21,
-- Tarea 2). Se evaluo el POT como fuente catastral -- se
-- investigo y se confirmo que NO trae avaluo ni geometria predio a predio
-- (eso sigue siendo el hueco real, ver predio_catastral/sql 30). Lo que SI
-- trae, y es valioso por su cuenta, es zonificacion de uso del suelo,
-- tratamientos urbanisticos, clasificacion de suelo y perimetro urbano --
-- de Cali unicamente (el geoservidor IDESC es especifico de la Alcaldia de
-- Cali; los otros 17 municipios fuera de la cobertura UAEC no se
-- investigaron esta sesion, ver docstring del script de carga).
--
-- Fuente vigente confirmada: el "POT 2014" (Acuerdo con vigencia extendida
-- 30 meses) SIGUE siendo el instrumento legal en Cali a la fecha de esta
-- carga (03-sep-2026) -- el nuevo POT esta en revision ciudadana ante el
-- Consejo Territorial de Planeacion, con adopcion esperada para
-- diciembre-2026, NO adoptado todavia. No es dato obsoleto.
--
-- Tabla GENERICA (mismo patron que capa_geografica/equipamiento_social del
-- proyecto) para poder cargar las 4 capas del POT con esquemas distintos
-- entre si sin crear una tabla por capa: tipo_capa discrimina cual es cual.
-- cod_comuna/cod_barrio son NULLABLE porque solo la capa de areas de
-- actividad los trae -- tratamientos/clasificacion/perimetro son a nivel
-- de todo el municipio, sin desagregar.
CREATE TABLE uso_suelo_pot (
    id_uso_suelo    SERIAL PRIMARY KEY,
    cod_municipio   VARCHAR(5) NOT NULL REFERENCES municipio(cod_municipio),
    cod_comuna      VARCHAR(7) REFERENCES comuna(cod_comuna),
    cod_barrio      VARCHAR(9) REFERENCES barrio(cod_barrio),
    tipo_capa       VARCHAR(30) NOT NULL
                    CHECK (tipo_capa IN ('area_actividad','tratamiento_urbanistico',
                                         'clasificacion_suelo','perimetro_urbano')),
    nombre          VARCHAR(200) NOT NULL,
    categoria       VARCHAR(200),   -- clasificacion secundaria (vocacion/tipo_activ, o el nombre del tratamiento)
    anio_dato       INTEGER,
    id_fuente       INTEGER REFERENCES fuente_dato(id_fuente),
    id_externo      VARCHAR(60) NOT NULL,   -- id de feature WFS, ej. "nur_areas_actividad.505295"
    geom            geometry(MultiPolygon, 4326),
    UNIQUE (id_fuente, id_externo)
);

CREATE INDEX idx_uso_suelo_tipo ON uso_suelo_pot(tipo_capa);
CREATE INDEX idx_uso_suelo_comuna ON uso_suelo_pot(cod_comuna);
CREATE INDEX idx_uso_suelo_barrio ON uso_suelo_pot(cod_barrio);
CREATE INDEX idx_uso_suelo_geom ON uso_suelo_pot USING GIST(geom);

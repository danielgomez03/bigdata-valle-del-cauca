-- ==============================================================================
-- BIG DATA VALLE DEL CAUCA
-- Script 01 — Modelo de datos definitivo v1.0 — 30 tablas
-- Ejecutar conectado a: localhost:5432/bigdata_valle
-- Todos los problemas identificados en el manual tecnico estan resueltos aqui.
-- Autor: Daniel Gómez Sermeño | Junio 2026
-- ==============================================================================


-- ==============================================================================
-- BLOQUE 0: TRAZABILIDAD
-- Estas tres tablas se crean primero. Todo lo demas las referencia.
-- ==============================================================================

CREATE TABLE fuente_dato (
    id_fuente                SERIAL PRIMARY KEY,
    entidad                  VARCHAR(100) NOT NULL,
    nombre_dataset           VARCHAR(200) NOT NULL,
    url                      TEXT,
    licencia                 VARCHAR(100),
    fecha_descarga           DATE,
    fecha_dato               DATE,
    frecuencia_actualizacion VARCHAR(50),
    confiabilidad            VARCHAR(20) DEFAULT 'alta'
                                 CHECK (confiabilidad IN ('alta', 'media', 'baja')),
    observaciones            TEXT,
    fecha_registro           TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
COMMENT ON TABLE fuente_dato IS
    'Catalogo central de fuentes. Todas las tablas tematicas referencian aqui su origen.';


CREATE TABLE log_carga (
    id_carga            SERIAL PRIMARY KEY,
    tabla_destino       VARCHAR(100) NOT NULL,
    id_fuente           INTEGER REFERENCES fuente_dato(id_fuente),
    archivo_original    VARCHAR(300),
    fecha_descarga      DATE,
    fecha_carga         TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    registros_leidos    INTEGER,
    registros_cargados  INTEGER,
    registros_error     INTEGER DEFAULT 0,
    modo_carga          VARCHAR(20) DEFAULT 'append'
                            CHECK (modo_carga IN ('append', 'replace', 'upsert')),
    responsable         VARCHAR(100) DEFAULT 'Daniel',
    estado              VARCHAR(20) DEFAULT 'exitoso'
                            CHECK (estado IN ('exitoso', 'parcial', 'fallido')),
    observaciones       TEXT
);
COMMENT ON TABLE log_carga IS
    'Registro operativo de cada ETL. Cada carga debe tener su fila aqui.';


CREATE TABLE version_dato (
    id_version       SERIAL PRIMARY KEY,
    tabla_afectada   VARCHAR(100) NOT NULL,
    descripcion      TEXT NOT NULL,
    version_anterior VARCHAR(20),
    version_nueva    VARCHAR(20),
    responsable      VARCHAR(100) DEFAULT 'Daniel',
    fecha            TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    id_fuente        INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE version_dato IS
    'Historial de cambios por tabla. Ej: reemplazo de geometrias GADM por IGAC.';


-- ==============================================================================
-- BLOQUE 1: TRONCO GEOGRAFICO URBANO
-- Jerarquia: departamento → municipio → comuna → barrio → manzana → predio
-- ==============================================================================

CREATE TABLE departamento (
    cod_departamento VARCHAR(10) PRIMARY KEY,
    nombre           VARCHAR(100) NOT NULL
);
COMMENT ON TABLE departamento IS
    '33 departamentos de Colombia. Fuente: DANE DIVIPOLA. '
    'VARCHAR para preservar el cero inicial (Valle del Cauca = 76).';


CREATE TABLE municipio (
    cod_municipio    VARCHAR(10) PRIMARY KEY,
    cod_departamento VARCHAR(10) NOT NULL REFERENCES departamento(cod_departamento),
    nombre           VARCHAR(100) NOT NULL
);
COMMENT ON TABLE municipio IS
    '42 municipios del Valle del Cauca. Codigo de 5 digitos DANE: DEP(2)+MUN(3). '
    'El ETL aplica zfill(5) obligatoriamente. Cali = 76001.';
CREATE INDEX idx_municipio_dep ON municipio(cod_departamento);


CREATE TABLE comuna (
    cod_comuna      VARCHAR(20) PRIMARY KEY,
    cod_municipio   VARCHAR(10) NOT NULL REFERENCES municipio(cod_municipio),
    nombre_o_numero VARCHAR(100) NOT NULL,
    id_fuente       INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_carga     DATE DEFAULT CURRENT_DATE
);
COMMENT ON TABLE comuna IS
    'Comunas urbanas. Cali tiene 22. Codigo construido internamente: 76001-C01. '
    'Solo municipios con comunas formales tienen registros aqui. '
    'Fuente: Datos Abiertos Cali (datosabiertos.cali.gov.co).';
CREATE INDEX idx_comuna_municipio ON comuna(cod_municipio);


CREATE TABLE barrio (
    cod_barrio            VARCHAR(30) PRIMARY KEY,
    cod_comuna            VARCHAR(20) REFERENCES comuna(cod_comuna),  -- NULLable: municipios sin comunas
    cod_municipio         VARCHAR(10) REFERENCES municipio(cod_municipio),
    nombre                VARCHAR(150) NOT NULL,
    estrato_predominante  INTEGER CHECK (estrato_predominante BETWEEN 1 AND 6),
    id_fuente             INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_carga           DATE DEFAULT CURRENT_DATE,
    -- Regla: cod_comuna o cod_municipio debe estar presente (se valida en ETL)
    CONSTRAINT barrio_tiene_referencia CHECK (
        cod_comuna IS NOT NULL OR cod_municipio IS NOT NULL
    )
);
COMMENT ON TABLE barrio IS
    'Nodo mas importante del modelo. Recibe datos de seguridad, demografia, equipamiento y electoral. '
    'cod_comuna es NULLable: municipios como Palmira o Buenaventura tienen barrios sin comunas formales. '
    'En esos casos cod_municipio actua como referencia directa. '
    'Fuente: Datos Abiertos Cali.';
CREATE INDEX idx_barrio_comuna    ON barrio(cod_comuna);
CREATE INDEX idx_barrio_municipio ON barrio(cod_municipio);


CREATE TABLE manzana (
    cod_manzana  VARCHAR(25) PRIMARY KEY,
    cod_barrio   VARCHAR(30) REFERENCES barrio(cod_barrio),  -- NULLable: DANE no conoce barrios
    cod_seccion  VARCHAR(25),  -- referencia a seccion_censal (FK se agrega al final)
    id_fuente    INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_carga  DATE DEFAULT CURRENT_DATE
);
COMMENT ON TABLE manzana IS
    'Unidad minima censal DANE. Codigo de hasta 17 digitos: DEP(2)+MUN(3)+SECTOR(4)+SECCION(2)+MANZANA(4)+LADO(2). '
    'cod_barrio es NULLable porque el DANE no conoce barrios de Alcaldia. '
    'La manzana entra con su codigo DANE puro. El barrio se asigna despues '
    'via equivalencia_territorial con geopandas.sjoin. '
    'Fuente: DANE Geoportal.';
CREATE INDEX idx_manzana_barrio  ON manzana(cod_barrio);
CREATE INDEX idx_manzana_seccion ON manzana(cod_seccion);


CREATE TABLE predio (
    id_predio               SERIAL PRIMARY KEY,
    cod_manzana             VARCHAR(25) REFERENCES manzana(cod_manzana),
    matricula_inmobiliaria  VARCHAR(30),
    uso_suelo               VARCHAR(50),
    id_fuente               INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_carga             DATE DEFAULT CURRENT_DATE
);
COMMENT ON TABLE predio IS
    'Unidad catastral IGAC. Requiere manzana completa antes de cargarse. Fase 5.';
CREATE INDEX idx_predio_manzana ON predio(cod_manzana);


-- ==============================================================================
-- BLOQUE 2: TRONCO GEOGRAFICO RURAL
-- Jerarquia: municipio → corregimiento → vereda
--            municipio → centro_poblado
--            municipio → sector_censal → seccion_censal → manzana
-- ==============================================================================

CREATE TABLE corregimiento (
    cod_corregimiento VARCHAR(20) PRIMARY KEY,
    cod_municipio     VARCHAR(10) NOT NULL REFERENCES municipio(cod_municipio),
    nombre            VARCHAR(150) NOT NULL,
    id_fuente         INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_carga       DATE DEFAULT CURRENT_DATE
);
COMMENT ON TABLE corregimiento IS
    'Division administrativa rural equivalente a la comuna en zona urbana. '
    'Prioritario: Buenaventura, Dagua, Palmira, Jamundi, Buga, Tulua, Sevilla. '
    'Fuente: DANE Geoportal / IGAC.';
CREATE INDEX idx_corregimiento_municipio ON corregimiento(cod_municipio);


CREATE TABLE vereda (
    cod_vereda        VARCHAR(25) PRIMARY KEY,
    cod_corregimiento VARCHAR(20) NOT NULL REFERENCES corregimiento(cod_corregimiento),
    nombre            VARCHAR(150) NOT NULL,
    id_fuente         INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_carga       DATE DEFAULT CURRENT_DATE
);
COMMENT ON TABLE vereda IS
    'Subdivision del corregimiento. Unidad rural fina. Fuente: DANE Geoportal / IGAC.';
CREATE INDEX idx_vereda_corregimiento ON vereda(cod_corregimiento);


CREATE TABLE centro_poblado (
    cod_cp        VARCHAR(25) PRIMARY KEY,
    cod_municipio VARCHAR(10) NOT NULL REFERENCES municipio(cod_municipio),
    nombre        VARCHAR(150) NOT NULL,
    tipo          VARCHAR(60),
    id_fuente     INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_carga   DATE DEFAULT CURRENT_DATE
);
COMMENT ON TABLE centro_poblado IS
    'Asentamientos rurales concentrados: inspecciones de policia, caserios, corregimientos departamentales. '
    'Puede cruzar varias veredas. Fuente: DANE CNPV 2018.';
CREATE INDEX idx_cp_municipio ON centro_poblado(cod_municipio);


CREATE TABLE sector_censal (
    cod_sector    VARCHAR(20) PRIMARY KEY,
    cod_municipio VARCHAR(10) NOT NULL REFERENCES municipio(cod_municipio),
    tipo_sector   VARCHAR(20)
        CHECK (tipo_sector IN ('urbano', 'rural', 'centros_poblados')),
    id_fuente     INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_carga   DATE DEFAULT CURRENT_DATE
);
COMMENT ON TABLE sector_censal IS
    'Unidad geoestadistica DANE. Codigo de 9 digitos: DEP(2)+MUN(3)+SECTOR(4). '
    'Intermediario entre municipio y manzana en la estructura censal oficial.';
CREATE INDEX idx_sector_municipio ON sector_censal(cod_municipio);


CREATE TABLE seccion_censal (
    cod_seccion VARCHAR(25) PRIMARY KEY,
    cod_sector  VARCHAR(20) NOT NULL REFERENCES sector_censal(cod_sector),
    id_fuente   INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_carga DATE DEFAULT CURRENT_DATE
);
COMMENT ON TABLE seccion_censal IS
    'Subdivision del sector censal. Codigo de 11 digitos DANE. '
    'Agrupa manzanas. Conecta cartografia censal con barrios via equivalencia_territorial.';
CREATE INDEX idx_seccion_sector ON seccion_censal(cod_sector);

-- FK de manzana hacia seccion_censal (se agrega ahora que la tabla existe)
ALTER TABLE manzana
    ADD CONSTRAINT fk_manzana_seccion
    FOREIGN KEY (cod_seccion) REFERENCES seccion_censal(cod_seccion);


-- ==============================================================================
-- BLOQUE 3: CAPA ESPACIAL POSTGIS
-- Repositorio central de geometrias para QGIS y consultas espaciales.
-- geometry(Geometry) acepta MultiPolygon, Point y LineString en la misma tabla.
-- ==============================================================================

CREATE TABLE capa_geografica (
    id            SERIAL PRIMARY KEY,
    tipo          VARCHAR(50)  NOT NULL,
    nivel         INTEGER      NOT NULL,
    codigo        VARCHAR(20),
    nombre        VARCHAR(200) NOT NULL,
    padre_id      INTEGER REFERENCES capa_geografica(id),
    id_fuente     INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_dato    DATE,
    fecha_carga   DATE DEFAULT CURRENT_DATE,
    vigente       BOOLEAN DEFAULT TRUE,
    calidad_dato  VARCHAR(20) DEFAULT 'media'
                      CHECK (calidad_dato IN ('alta', 'media', 'baja')),
    geom          geometry(Geometry, 4326)
);
COMMENT ON TABLE capa_geografica IS
    'Repositorio espacial unificado para QGIS. '
    'nivel: 1=depto, 2=municipio, 3=comuna/corregimiento/zona_electoral, '
    '4=barrio/vereda/puesto, 5=manzana. '
    'tipo: municipio, comuna, barrio, manzana, corregimiento, vereda, '
    'zona_electoral, puesto_votacion, equipamiento_social, via. '
    'geom(Geometry) acepta poligonos, puntos y lineas en la misma tabla. '
    'calidad_dato: media=GADM, alta=IGAC/DANE oficial. '
    'vigente=false en capas reemplazadas (se conservan para historial).';
CREATE INDEX idx_capa_geom  ON capa_geografica USING GIST(geom);
CREATE INDEX idx_capa_tipo  ON capa_geografica(tipo);
CREATE INDEX idx_capa_nivel ON capa_geografica(nivel);
CREATE INDEX idx_capa_vigente ON capa_geografica(vigente);


-- ==============================================================================
-- BLOQUE 4: EQUIVALENCIA TERRITORIAL
-- Tabla puente entre sistemas de codificacion distintos:
-- DANE (manzanas) <-> Alcaldia (barrios) <-> Registraduria (puestos) <-> IGAC (predios)
-- ==============================================================================

CREATE TABLE equivalencia_territorial (
    id_equivalencia   SERIAL PRIMARY KEY,
    tipo_origen       VARCHAR(50) NOT NULL,
    codigo_origen     VARCHAR(30) NOT NULL,
    tipo_destino      VARCHAR(50) NOT NULL,
    codigo_destino    VARCHAR(30) NOT NULL,
    metodo_asignacion VARCHAR(30) NOT NULL
        CHECK (metodo_asignacion IN (
            'interseccion_espacial', 'manual', 'fuente_oficial', 'centroide'
        )),
    porcentaje_area   NUMERIC(5,2) CHECK (porcentaje_area BETWEEN 0 AND 100),
    id_fuente         INTEGER REFERENCES fuente_dato(id_fuente),
    observacion       TEXT,
    fecha_calculo     DATE DEFAULT CURRENT_DATE,
    -- Problema 8 resuelto: UNIQUE evita duplicados silenciosos
    CONSTRAINT uq_equivalencia UNIQUE (tipo_origen, codigo_origen, tipo_destino, codigo_destino)
);
COMMENT ON TABLE equivalencia_territorial IS
    'Cruza sistemas de codificacion territorial incompatibles entre si. '
    'Ej: manzana DANE 76001010101001 → barrio 76001-B0023 (87% de area). '
    'Sin FKs directas por diseno: los codigos pueden referir a cualquier tabla. '
    'La integridad se garantiza en el ETL Python.';
CREATE INDEX idx_equiv_origen  ON equivalencia_territorial(tipo_origen, codigo_origen);
CREATE INDEX idx_equiv_destino ON equivalencia_territorial(tipo_destino, codigo_destino);


-- ==============================================================================
-- BLOQUE 5: MODULO ELECTORAL — SISTEMA DIVIPOLE (Registraduria)
-- Jerarquia propia de la Registraduria:
-- divipole_municipio → zona_electoral → puesto_votacion → mesa_votacion
-- Los codigos DIVIPOLE son distintos a DANE. El puente es divipole_municipio.
-- ==============================================================================

CREATE TABLE divipole_municipio (
    cod_divipole_mun    VARCHAR(10) PRIMARY KEY,
    cod_divipole_dep    VARCHAR(5)  NOT NULL,
    cod_dane_municipio  VARCHAR(10) REFERENCES municipio(cod_municipio),
    nombre_municipio    VARCHAR(100) NOT NULL
);
COMMENT ON TABLE divipole_municipio IS
    'Tabla puente entre DIVIPOLE (Registraduria) y DIVIPOLA (DANE). '
    'cod_divipole_mun: codigo propio de la Registraduria. Ej: 19001 para Cali. '
    'cod_divipole_dep: prefijo departamental DIVIPOLE. Ej: 19 para Valle del Cauca. '
    'No existe como tabla separada porque en DIVIPOLE el departamento es solo '
    'un prefijo del codigo municipal, no una entidad con atributos propios. '
    'cod_dane_municipio: FK hacia municipio para conectar con la geografia DANE. '
    'Ej: 76001 (Cali en DANE) = 19001 (Cali en DIVIPOLE).';
CREATE INDEX idx_divipole_dane ON divipole_municipio(cod_dane_municipio);


CREATE TABLE zona_electoral (
    cod_zona         VARCHAR(15) PRIMARY KEY,
    cod_divipole_mun VARCHAR(10) NOT NULL REFERENCES divipole_municipio(cod_divipole_mun),
    nombre_zona      VARCHAR(100),
    id_fuente        INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE zona_electoral IS
    'Nivel propio de la Registraduria que agrupa puestos de votacion dentro de un municipio. '
    'No tiene equivalente en DANE ni en la Alcaldia. '
    'El codigo combina cod_divipole_mun + numero de zona. Ej: 19001-01.';
CREATE INDEX idx_zona_municipio ON zona_electoral(cod_divipole_mun);


CREATE TABLE eleccion (
    id_eleccion    SERIAL PRIMARY KEY,
    anio           INTEGER NOT NULL,
    fecha_eleccion DATE,
    tipo_eleccion  VARCHAR(50) NOT NULL
        CHECK (tipo_eleccion IN (
            'alcalde', 'gobernador', 'concejo', 'asamblea',
            'presidente', 'senado', 'camara', 'jal'
        )),
    corporacion    VARCHAR(150),
    territorio     VARCHAR(100),
    id_fuente      INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE eleccion IS
    'Catalogo de eventos electorales. Separa tipo_eleccion para evitar '
    'que resultados de alcaldes y concejo del mismo ano se mezclen.';


CREATE TABLE partido (
    id_partido     SERIAL PRIMARY KEY,
    nombre_partido VARCHAR(200) NOT NULL,
    sigla          VARCHAR(30),
    activo         BOOLEAN DEFAULT TRUE
);
COMMENT ON TABLE partido IS
    'Partidos y movimientos politicos normalizados. '
    'Evita variantes como Partido Liberal, PARTIDO LIBERAL, P. Liberal.';


CREATE TABLE candidato (
    id_candidato     SERIAL PRIMARY KEY,
    nombre_candidato VARCHAR(200) NOT NULL,
    id_partido       INTEGER REFERENCES partido(id_partido),
    coalicion        VARCHAR(200),
    anio             INTEGER
);
COMMENT ON TABLE candidato IS
    'Un candidato puede participar en multiples elecciones. '
    'coalicion permite registrar alianzas sin perder la referencia al partido de aval.';


CREATE TABLE puesto_votacion (
    id_puesto             VARCHAR(20) PRIMARY KEY,
    cod_zona              VARCHAR(15) NOT NULL REFERENCES zona_electoral(cod_zona),
    nombre_puesto         VARCHAR(200),
    direccion             VARCHAR(200),
    latitud               NUMERIC(10,7),
    longitud              NUMERIC(10,7),
    cod_barrio_aproximado VARCHAR(30),
    geom                  geometry(Point, 4326)
);
COMMENT ON TABLE puesto_votacion IS
    'Establecimientos fisicos de votacion. Referencia zona_electoral (DIVIPOLE). '
    'cod_barrio_aproximado se calcula con geopandas.sjoin contra la capa de barrios: '
    'no es codigo oficial, es una asignacion espacial aproximada. '
    'El campo aproximado en el nombre documenta esa incertidumbre. '
    'Fuente: Registraduria DIVIPOLE (datos.gov.co/mv2e-prx5).';
CREATE INDEX idx_puesto_zona ON puesto_votacion(cod_zona);
CREATE INDEX idx_puesto_geom ON puesto_votacion USING GIST(geom);


CREATE TABLE mesa_votacion (
    id_mesa     SERIAL PRIMARY KEY,
    id_puesto   VARCHAR(20) NOT NULL REFERENCES puesto_votacion(id_puesto),
    numero_mesa INTEGER NOT NULL
);
COMMENT ON TABLE mesa_votacion IS
    'Nivel mas granular del sistema electoral. '
    'La Registraduria publica resultados por mesa. '
    'Permite analizar abstension por mesa y detectar anomalias estadisticas.';
CREATE INDEX idx_mesa_puesto ON mesa_votacion(id_puesto);


CREATE TABLE resultado_electoral (
    id_resultado  SERIAL PRIMARY KEY,
    id_eleccion   INTEGER NOT NULL REFERENCES eleccion(id_eleccion),
    id_puesto     VARCHAR(20) NOT NULL REFERENCES puesto_votacion(id_puesto),
    id_mesa       INTEGER REFERENCES mesa_votacion(id_mesa),
    id_candidato  INTEGER REFERENCES candidato(id_candidato),  -- NULLable: votos en blanco/nulos
    id_partido    INTEGER REFERENCES partido(id_partido),       -- NULLable: votos en blanco/nulos
    tipo_voto     VARCHAR(20) DEFAULT 'candidato'
                      CHECK (tipo_voto IN ('candidato', 'blanco', 'nulo', 'no_marcada')),
    votos         INTEGER NOT NULL CHECK (votos >= 0)
);
COMMENT ON TABLE resultado_electoral IS
    'Granularidad minima: por mesa. '
    'id_candidato e id_partido son NULLable para permitir votos en blanco, '
    'nulos y tarjetas no marcadas (tipo_voto los distingue). '
    'Permite agregar a cualquier nivel: mesa, puesto, barrio aproximado, '
    'zona, municipio, candidato, partido o periodo historico.';
CREATE INDEX idx_res_eleccion  ON resultado_electoral(id_eleccion);
CREATE INDEX idx_res_puesto    ON resultado_electoral(id_puesto);
CREATE INDEX idx_res_candidato ON resultado_electoral(id_candidato);
CREATE INDEX idx_res_tipo_voto ON resultado_electoral(tipo_voto);


-- ==============================================================================
-- BLOQUE 6: MODULO EMPRESARIAL Y CONTRATACION
-- ==============================================================================

CREATE TABLE entidad_publica (
    id_entidad    SERIAL PRIMARY KEY,
    nombre        VARCHAR(300) NOT NULL,
    nit           VARCHAR(20),
    nivel         VARCHAR(20)
        CHECK (nivel IN ('nacional', 'departamental', 'municipal')),
    cod_municipio VARCHAR(10) REFERENCES municipio(cod_municipio)
);
COMMENT ON TABLE entidad_publica IS
    'Entidades del Estado que contratan. Normaliza el nombre para evitar '
    'variantes como Alcaldia de Cali vs Alcaldia Municipal de Santiago de Cali. '
    'Fuente: SECOP II.';


CREATE TABLE contratista (
    id_contratista SERIAL PRIMARY KEY,
    tipo           VARCHAR(30)
        CHECK (tipo IN ('empresa', 'persona_natural', 'consorcio', 'union_temporal', 'otro')),
    nombre         VARCHAR(300) NOT NULL,
    nit            VARCHAR(20),
    nit_original   VARCHAR(30)
);
COMMENT ON TABLE contratista IS
    'Ejecutores de contratos. No todos son empresas: el 30% en SECOP II son '
    'personas naturales o consorcios. '
    'nit: limpio y normalizado (sin guion, sin puntos, zfill). '
    'nit_original: exactamente como vino de la fuente, para trazabilidad.';


CREATE TABLE contrato_publico (
    id_contrato      VARCHAR(50) PRIMARY KEY,
    id_entidad       INTEGER REFERENCES entidad_publica(id_entidad),
    id_contratista   INTEGER REFERENCES contratista(id_contratista),
    cod_municipio    VARCHAR(10) REFERENCES municipio(cod_municipio),
    objeto           TEXT,
    valor            NUMERIC(18,2),
    fecha_firma      DATE,
    fecha_inicio     DATE,
    fecha_fin        DATE,
    modalidad        VARCHAR(100),
    estado_contrato  VARCHAR(30)
        CHECK (estado_contrato IN ('activo','terminado','liquidado','suspendido','otro')),
    sector           VARCHAR(100),
    url_secop        TEXT,
    anio_dato        INTEGER,
    id_fuente        INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE contrato_publico IS
    'Contratos SECOP II. Tres fechas distintas: firma, inicio y fin de ejecucion. '
    'url_secop permite verificar cualquier contrato en la fuente original. '
    'anio_dato para distinguir series historicas. Fuente: datos.gov.co SECOP II.';
CREATE INDEX idx_contrato_entidad   ON contrato_publico(id_entidad);
CREATE INDEX idx_contrato_municipio ON contrato_publico(cod_municipio);
CREATE INDEX idx_contrato_anio      ON contrato_publico(anio_dato);


CREATE TABLE empresa (
    nit          VARCHAR(20) PRIMARY KEY,
    nit_original VARCHAR(30),
    cod_municipio VARCHAR(10) REFERENCES municipio(cod_municipio),
    razon_social  VARCHAR(200) NOT NULL,
    codigo_ciiu   VARCHAR(10),
    anio_dato     INTEGER,
    id_fuente     INTEGER REFERENCES fuente_dato(id_fuente),
    fecha_carga   DATE DEFAULT CURRENT_DATE
);
COMMENT ON TABLE empresa IS
    'Empresas registradas en RUES. '
    'nit: limpio y normalizado (sin guion de verificacion, sin puntos, zfill(9)). '
    'nit_original: tal como viene del RUES para trazabilidad y auditoria. '
    'codigo_ciiu permite agrupar por sector economico sin texto libre. '
    'Fuente: rues.org.co.';
CREATE INDEX idx_empresa_municipio ON empresa(cod_municipio);
CREATE INDEX idx_empresa_ciiu      ON empresa(codigo_ciiu);


-- ==============================================================================
-- BLOQUE 7: RAMAS TEMATICAS
-- Cada tabla conectada al nivel territorial correcto segun la fuente.
-- Todas tienen anio_dato para series historicas.
-- ==============================================================================

CREATE TABLE demografia_socioeconomica (
    id_demografia        SERIAL PRIMARY KEY,
    cod_barrio           VARCHAR(30) NOT NULL REFERENCES barrio(cod_barrio),
    poblacion_total      INTEGER,
    estrato_predominante INTEGER CHECK (estrato_predominante BETWEEN 1 AND 6),
    anio_dato            INTEGER,
    periodo              VARCHAR(20),
    id_fuente            INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE demografia_socioeconomica IS
    'Nivel barrio. anio_dato permite cargar proximos censos sin borrar el 2018. '
    'Fuente: DANE Censo 2018.';
CREATE INDEX idx_demo_barrio ON demografia_socioeconomica(cod_barrio);
CREATE INDEX idx_demo_anio   ON demografia_socioeconomica(anio_dato);


CREATE TABLE incidente_seguridad (
    id_incidente     SERIAL PRIMARY KEY,
    cod_barrio       VARCHAR(30) NOT NULL REFERENCES barrio(cod_barrio),
    tipo_delito      VARCHAR(100),
    fecha_ocurrencia DATE,
    anio_dato        INTEGER,
    periodo          VARCHAR(20),
    id_fuente        INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE incidente_seguridad IS
    'Nivel barrio. La Policia publica datos agregados por cuadrante o barrio '
    '(nunca por direccion exacta, Ley 1581). '
    'Fuente: SIEDCO Policia Nacional.';
CREATE INDEX idx_seguridad_barrio ON incidente_seguridad(cod_barrio);
CREATE INDEX idx_seguridad_fecha  ON incidente_seguridad(fecha_ocurrencia);


CREATE TABLE equipamiento_social (
    id_equipamiento SERIAL PRIMARY KEY,
    cod_barrio      VARCHAR(30) NOT NULL REFERENCES barrio(cod_barrio),
    tipo            VARCHAR(100),
    nombre          VARCHAR(200),
    anio_dato       INTEGER,
    id_fuente       INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE equipamiento_social IS
    'Nivel barrio. Colegios, hospitales, CAI, parques, bibliotecas. '
    'Fuente: Alcaldia de Cali / DANE.';
CREATE INDEX idx_equipamiento_barrio ON equipamiento_social(cod_barrio);


CREATE TABLE avaluo_inmobiliario (
    id_avaluo        SERIAL PRIMARY KEY,
    id_predio        INTEGER NOT NULL REFERENCES predio(id_predio),
    avaluo_comercial NUMERIC(18,2),
    fecha_dato       DATE,
    anio_dato        INTEGER,
    id_fuente        INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE avaluo_inmobiliario IS
    'Nivel predio. Unica tabla que llega al nivel mas profundo de la jerarquia. '
    'Requiere manzana y predio completos. Fase 5. Fuente: IGAC Catastro.';
CREATE INDEX idx_avaluo_predio ON avaluo_inmobiliario(id_predio);


CREATE TABLE movilidad_via (
    id_via        SERIAL PRIMARY KEY,
    cod_municipio VARCHAR(10) NOT NULL REFERENCES municipio(cod_municipio),
    tipo_via      VARCHAR(50),
    estado        VARCHAR(50),
    anio_dato     INTEGER,
    id_fuente     INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE movilidad_via IS
    'Nivel municipio. Vias principales sin asignacion oficial de barrio. '
    'Fuente: Alcaldia de Cali.';
CREATE INDEX idx_via_municipio ON movilidad_via(cod_municipio);


CREATE TABLE registro_ambiental (
    id_registro    SERIAL PRIMARY KEY,
    cod_municipio  VARCHAR(10) NOT NULL REFERENCES municipio(cod_municipio),
    tipo_medicion  VARCHAR(100),
    valor_medicion VARCHAR(100),
    fecha_dato     DATE,
    anio_dato      INTEGER,
    periodo        VARCHAR(20),
    id_fuente      INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE registro_ambiental IS
    'Nivel municipio. CVC publica mediciones a nivel municipal. '
    'Bajar a barrio sin datos que lo soporten seria inventar informacion. '
    'Fuente: CVC.';
CREATE INDEX idx_ambiental_municipio ON registro_ambiental(cod_municipio);


CREATE TABLE encuesta_opinion (
    id_encuesta       VARCHAR(50) PRIMARY KEY,
    cod_municipio     VARCHAR(10) NOT NULL REFERENCES municipio(cod_municipio),
    tema              VARCHAR(100),
    resultado_agregado TEXT,
    anio_dato         INTEGER,
    periodo           VARCHAR(20),
    id_fuente         INTEGER REFERENCES fuente_dato(id_fuente)
);
COMMENT ON TABLE encuesta_opinion IS
    'Nivel municipio. Las encuestas tienen representatividad estadistica municipal, '
    'no por barrio. Fuente: Como Vamos Cali.';
CREATE INDEX idx_encuesta_municipio ON encuesta_opinion(cod_municipio);


-- ==============================================================================
-- BLOQUE 8: DATOS INICIALES
-- Registrar en fuente_dato las fuentes ya usadas.
-- ==============================================================================

INSERT INTO fuente_dato
    (entidad, nombre_dataset, url, licencia,
     fecha_descarga, fecha_dato, frecuencia_actualizacion, confiabilidad, observaciones)
VALUES
    ('DANE',
     'DIVIPOLA - Departamentos y Municipios',
     'https://www.dane.gov.co/index.php/estadisticas-por-tema/demografia-y-poblacion/series-de-poblacion',
     'Datos Abiertos Colombia',
     '2025-07-01', '2025-01-01', 'anual', 'alta',
     'Fuente oficial DANE. 33 departamentos nacionales. 42 municipios Valle del Cauca (cod_dep=76). '
     'ETL aplica zfill(2) a departamentos y zfill(5) a municipios obligatoriamente.'),

    ('GADM',
     'Shapefile municipios Valle del Cauca',
     'https://gadm.org/download_country.html',
     'Academica - no comercial',
     '2025-07-22', '2024-01-01', 'eventual', 'media',
     'Geometrias aproximadas para visualizacion inicial. calidad_dato=media. '
     'Reemplazar con shapefile oficial IGAC o DANE para producto final. '
     'tipo=municipio, nivel=2, geom=MultiPolygon, EPSG:4326.');


-- ==============================================================================
-- BLOQUE 9: VERIFICACION FINAL
-- Ejecutar estas consultas para confirmar que todo quedo bien.
-- ==============================================================================

-- V1: Contar tablas creadas (debe ser 30)
SELECT COUNT(*) AS total_tablas
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_type = 'BASE TABLE'
  AND table_name NOT IN ('spatial_ref_sys');

-- V2: Ver todas las tablas con numero de columnas
SELECT
    table_name  AS tabla,
    COUNT(*)    AS columnas
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name NOT IN ('spatial_ref_sys')
GROUP BY table_name
ORDER BY table_name;

-- V3: Verificar fuentes registradas
SELECT id_fuente, entidad, nombre_dataset, confiabilidad, fecha_dato
FROM fuente_dato
ORDER BY id_fuente;

-- V4: Verificar que PostGIS sigue activo
SELECT PostGIS_Version() AS postgis_version;

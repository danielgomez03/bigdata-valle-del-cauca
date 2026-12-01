-- Memoria Maestra v21 -> v22, Tarea 2 (empresarial). Antes de asumir que la
-- unica via para la base empresarial era pagarle a la Camara de Comercio de
-- Cali (como quedo documentado en documentacion/Peticiones/), se verifico en
-- vivo si RUES/Confecamaras publica algo abierto: SI -- dataset Socrata
-- c82u-588k "Personas Naturales, Personas Juridicas y Entidades Sin Animo de
-- Lucro", datos.gov.co, publicado por Confecamaras, CC BY-SA 4.0,
-- actualizado 2026-08-05, 9.354.931 filas a nivel nacional (microdato real
-- por registro mercantil, no un tablero agregado).
--
-- LIMITACION REAL (documentada para que nadie asuma mas de lo que hay):
-- el dataset NO trae direccion ni municipio -- la unica geografia disponible
-- es camara_comercio (la Camara de Comercio que administra el registro), y
-- una camara puede cubrir varios municipios (verificado: CC Cali cubre Cali,
-- Jamundi, Yumbo, Dagua, La Cumbre y Vijes -- ver
-- documentacion/Peticiones/peticiones_de_informacion.txt). Por eso
-- camara_comercio se guarda como texto, NO como FK a municipio -- forzar esa
-- relacion inventaria una precision que el dato no tiene.
--
-- Alcance cargado: las 7 camaras de comercio que tienen jurisdiccion en el
-- Valle del Cauca (CALI, BUGA, TULUA, CARTAGO, PALMIRA, SEVILLA,
-- BUENAVENTURA -- nombres verificados exactos contra el dataset). 861.119
-- filas totales, incluye TODOS los estados de matricula (activa, cancelada,
-- etc. -- no se filtro, igual que contrato_publico conserva todos los
-- estados).
--
-- id_externo = codigo_camara + '-' + matricula (clave natural del registro
-- mercantil, verificada unica en el subconjunto cargado antes de escribir el
-- script de carga).
--
-- NO se reutiliza la tabla `empresa` ya existente en el esquema (PK=nit,
-- pensada para una fila por NIT/identificacion): se verifico antes de
-- cargar que el dato abierto real tiene duplicados de numero_identificacion
-- dentro de una misma camara (ej. CALI: 563.481 filas pero solo 519.985
-- numero_identificacion distintos -- una persona/empresa puede tener mas de
-- una matricula). Forzar esos datos en una tabla con PK=nit descartaria
-- registros reales via ON CONFLICT, el mismo tipo de perdida silenciosa de
-- datos que costo 61.674 casos con SIEDCO (Memoria v19). `empresa` queda
-- vacia -- poblarla exigiria una politica de deduplicacion (¿cual matricula
-- representa "la empresa"?) que es una decision de negocio, no tecnica, y
-- no se tomo en esta sesion.
CREATE TABLE empresa_rues (
    id_empresa                  SERIAL PRIMARY KEY,
    camara_comercio              VARCHAR(60) NOT NULL,
    codigo_camara                 VARCHAR(5),
    matricula                     VARCHAR(20) NOT NULL,
    razon_social                  VARCHAR(300),
    clase_identificacion          VARCHAR(60),
    numero_identificacion         VARCHAR(20),
    cod_ciiu_actividad_principal  VARCHAR(10),
    tipo_sociedad                 VARCHAR(80),
    organizacion_juridica         VARCHAR(200),
    categoria_matricula           VARCHAR(80),
    estado_matricula              VARCHAR(80),
    fecha_matricula                DATE,
    fecha_cancelacion              DATE,
    fecha_actualizacion_fuente     TIMESTAMP,
    id_fuente                     INTEGER REFERENCES fuente_dato(id_fuente),
    id_externo                    VARCHAR(30) NOT NULL,
    UNIQUE (id_fuente, id_externo)
);

CREATE INDEX idx_empresarues_camara ON empresa_rues(camara_comercio);
CREATE INDEX idx_empresarues_ciiu ON empresa_rues(cod_ciiu_actividad_principal);
CREATE INDEX idx_empresarues_estado ON empresa_rues(estado_matricula);

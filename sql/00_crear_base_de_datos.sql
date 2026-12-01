-- ==============================================================================
-- BIG DATA VALLE DEL CAUCA
-- Script 00 — Crear base de datos y activar PostGIS
-- IMPORTANTE: Ejecutar conectado a la base 'postgres' (no a bigdata_valle)
--             En DBeaver: conexión a localhost:5432/postgres
-- Autor: Daniel | Junio 2026
-- ==============================================================================

-- Paso 1: Crear la base de datos
CREATE DATABASE bigdata_valle
    WITH
    OWNER = postgres
    ENCODING = 'UTF8'
    LC_COLLATE = 'Spanish_Colombia.1252'
    LC_CTYPE = 'Spanish_Colombia.1252'
    TEMPLATE = template0
    CONNECTION LIMIT = -1;

COMMENT ON DATABASE bigdata_valle IS
    'Plataforma de inteligencia territorial — Cali y Valle del Cauca. '
    'Autor: Daniel Gómez Sermeño. Junio 2026.';

-- ==============================================================================
-- A partir de aqui: reconectarse a bigdata_valle antes de continuar
-- En DBeaver: cambiar la conexion a localhost:5432/bigdata_valle
-- ==============================================================================

-- Paso 2: Activar la extension PostGIS
CREATE EXTENSION IF NOT EXISTS postgis;

-- Paso 3: Verificar que PostGIS quedo activo
SELECT PostGIS_Version() AS postgis_version;
-- Resultado esperado: algo como "3.6 USE_GEOS=1 USE_PROJ=1 USE_STATS=1"

-- Paso 4: Verificar que las tablas de sistema de PostGIS existen
SELECT COUNT(*) AS total_sistemas_referencia
FROM spatial_ref_sys;
-- Resultado esperado: un numero grande (mas de 8000)

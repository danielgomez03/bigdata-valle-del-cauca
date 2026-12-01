# Instalación y puesta en marcha

Notas para montar el proyecto en otra máquina. Probado en Windows 11; los pasos son los mismos en Linux/macOS cambiando las rutas.

## Requisitos
- PostgreSQL **17.4** con PostGIS **3.6.2**.
- Python **3.14.6** (probado con 3.14; las dependencias están en `requirements.txt`).
- Espacio en disco: la base completa ocupa unos 7,2 GB y las fuentes descargadas (`datos_raw/`), unos 14,4 GB.

## 1. Crear la base y el modelo
El repositorio no incluye los datos ni el dump de la base (pesan varios GB). Para crear la estructura vacía, ejecutar los scripts de `sql/` en orden:
```bash
createdb -U postgres bigdata_valle
psql -U postgres -d bigdata_valle -c "CREATE EXTENSION postgis;"
for f in sql/*.sql; do psql -U postgres -d bigdata_valle -f "$f"; done
```
Después, cada `descargar_*.py` baja su fuente a `datos_raw/` y el `NN_cargar_*.py` correspondiente la carga.

## 2. Entorno Python
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```
`requirements.txt` trae solo lo que importan los scripts.

## 3. Credenciales de la base
Copiar `.env.example` como `.env` en la raíz del proyecto (la carpeta que contiene `scripts/`) y llenar `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`. Los scripts leen la conexión con `scripts/db_conn.py`; no hay contraseñas escritas en el código. **El `.env` nunca se sube al repositorio** (ya está en `.gitignore`).

## 4. Comprobar que todo funciona
```bash
python scripts/verificar_integridad_bd.py
```
Este script revisa la integridad de la base (llaves, conteos, coberturas). Debe correrse dos veces: antes y después de cualquier carga.

## 5. Estructura del proyecto
```
BigData_Valle/
├── scripts/            # descargar_*.py (bajan datos), NN_cargar_*.py (cargan a la BD), verificar_integridad_bd.py
├── sql/                # DDL de las tablas (30_*.sql … 36_*.sql y anteriores)
├── datos_raw/          # fuentes originales tal como se descargaron
├── exportaciones/      # plantilla de la ficha municipal
├── docs/               # resumen técnico de la base y cambios de la depuración
└── .env                # credenciales (no versionado)
```

## 6. Convenciones del proyecto
- `descargar_*.py` baja una fuente a `datos_raw/`; `NN_cargar_*.py` (numerados) la carga a PostgreSQL.
- Toda carga registra su fuente en la tabla `fuente_dato` y deja traza en `log_carga`.
- Conexión siempre con `db_conn.get_engine()`.
- Rutas, registro de fuentes y log de cargas están en `scripts/bigdata_common.py` (`ROOT`, `registrar_fuente`, `registrar_log_carga`); no se copian en cada script.

## 7. Advertencias conocidas
1. **Rutas:** ya no hay rutas absolutas. Todos los scripts toman la raíz del proyecto de `scripts/bigdata_common.py` (la carpeta que contiene `scripts/`). Si el proyecto está en otro lugar, basta con copiar la carpeta completa; si se quiere forzar otra raíz, definir la variable de entorno `BIGDATA_ROOT`.
2. **Archivos extraídos:** `datos_raw/registraduria/resultados_electorales/2026_congreso/MMV_9999.csv` (9,75 GB) es un archivo extraído de un zip anidado; si el zip original está disponible, no hace falta copiarlo.
3. **Datos personales:** este repositorio no incluye `datos_raw/`. Ninguna fuente con datos personales se publica aquí.
4. **Elecciones 2014 y 2015:** la tabla `resultado_electoral_municipio` tiene cargas hechas con un error de codificación; el script corregido (`63_cargar_electoral_municipio_2014_2015.py`) no se ha vuelto a ejecutar.
5. **Congreso 2026** trae filas con 0 votos (cerca del 90 %): filtrar `votos > 0` al comparar con otros años.

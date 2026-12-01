# Big Data Valle del Cauca

Base de datos geoespacial en **PostgreSQL/PostGIS** que integra 75 fuentes públicas sobre la malla territorial oficial de los 42 municipios del Valle del Cauca, con detalle hasta barrio, manzana censal y mesa de votación. Cada fila guarda de qué fuente salió, cuándo se descargó y con qué licencia.

*A PostgreSQL/PostGIS geospatial database that integrates 75 public sources (census, crime, public procurement, elections, cadastre, mobility, business registry) on the official territorial grid of Valle del Cauca, Colombia. 26M rows, 49 tables, 94 Python loaders, full data lineage per row.*

| | |
|---|---|
| Filas | **26.026.981** |
| Tablas | **49** |
| Fuentes documentadas | **75** (163 cargas registradas) |
| Municipios con malla territorial | **42 / 42** |
| Scripts | 37 SQL (modelo y migraciones) · 78 Python (descarga, carga y verificación) |

Proyecto propio: diseño del modelo de datos, cargas, verificación, documentación y productos derivados.

![Ficha municipal generada desde la base](img/ficha-municipal.jpg)

## Arquitectura

```mermaid
flowchart LR
  F[75 fuentes públicas<br/>DANE · Registraduría · SECOP · Policía<br/>IDESC · RUES · IGAC · MinSalud] -->|descargar_*.py| R[(datos_raw)]
  R -->|NN_cargar_*.py<br/>pandas · GeoPandas · SQLAlchemy| DB[(PostgreSQL 17 + PostGIS 3.6)]
  DB --> T[Malla territorial<br/>municipio → comuna → barrio → manzana]
  DB --> L[fuente_dato + log_carga<br/>trazabilidad por fila]
  DB --> V[verificar_integridad_bd.py]
  DB --> P[Productos: ficha municipal,<br/>informes y mapas]
```

### La columna vertebral territorial

Todo módulo cuelga de esta jerarquía. Hay tablas puente (`equivalencia_territorial`, `divipole_municipio`) porque DANE, la Registraduría y cada fuente local usan códigos distintos para el mismo municipio o barrio.

```
departamento (1)
  → municipio (42)
    → comuna (84) / corregimiento (435)
      → barrio (819) / vereda (36)
        → manzana (43.057) / sector censal (1.333)
```

### Módulos

| Módulo | Tablas principales | Filas aprox. |
|---|---|---:|
| Electoral | `resultado_electoral` (mesa a mesa 2018–2026), `candidato`, `partido`, `puesto_votacion`, `mesa_votacion` | 22,7 M |
| Seguridad | `incidente_seguridad` (12+ tipos de delito con geometría), `equipamiento_social` | 1,0 M |
| Empresarial | `empresa_rues` (7 cámaras de comercio) | 861 mil |
| Contratación pública | `contrato_publico` (SECOP I y II), `contratista`, `entidad_publica` | 667 mil |
| Catastro | `predio_catastral`, `uso_suelo_pot` | 388 mil |
| Demografía | `demografia_detalle`, `indicador_socioeconomico` (NBI, IPM) | 132 mil |
| Movilidad | `accidente_transito`, `movilidad_via`, `parque_automotor` | 148 mil |
| Territorial | `municipio`, `comuna`, `barrio`, `manzana`, `capa_geografica`, `equivalencia_territorial` | 110 mil |
| Conflicto, migración y ambiental | `victima_conflicto`, `migracion_venezolana`, `estacion_calidad_aire` | 8 mil |

El inventario completo, con cobertura por municipio y los huecos conocidos, está en [`docs/estructura_bigdata_valle.md`](docs/estructura_bigdata_valle.md).

## Decisiones de diseño

- **Trazabilidad obligatoria.** `fuente_dato` y `log_carga` se crean antes que cualquier tabla temática, y todas las filas apuntan a su fuente.
- **Cargas idempotentes.** Llaves `UNIQUE` sobre identificadores externos (`id_externo`) para que volver a correr un cargador no duplique filas.
- **Migraciones versionadas.** Cada cambio al modelo es un script SQL numerado y fechado en `sql/`, en vez de editar el modelo original.
- **Geometría validada.** Las capas se reproyectan y se validan al cargar; `verificar_integridad_bd.py` revisa llaves foráneas huérfanas, geometrías inválidas y conteos. La última verificación dio 0 huérfanos y 0 geometrías inválidas, y el respaldo se restauró en una base nueva con los mismos conteos en las 49 tablas.
- **Huecos documentados.** El resumen técnico dice explícitamente qué no se puede construir con el dato abierto (por ejemplo, avalúo catastral), para no prometer lo que el dato no sostiene.

## Productos generados desde la base

| | |
|---|---|
| ![Tasa de homicidios por barrio en Cali, 2012–2024](img/tasa-homicidios-barrio-cali.png) | ![Homicidios en Cali en 2021 con ubicación exacta](img/homicidios-cali-2021.png) |
| Tasa de homicidios por barrio, Cali 2012–2024 (IDESC + Censo DANE 2018) | Homicidios en Cali, 2021, con ubicación exacta (IDESC) |

La ficha municipal (`exportaciones/ficha_municipal_template.html`) es un HTML autocontenido con mapa del Valle, indicadores y ranking entre los 42 municipios; `scripts/47_exportar_ficha_municipal.py` la llena con datos de la base.

## Estructura del repositorio

```
├── sql/            # modelo de datos (01) y migraciones numeradas (02–36)
├── scripts/
│   ├── descargar_*.py         # bajan cada fuente a datos_raw/
│   ├── NN_cargar_*.py         # cargan cada fuente a PostgreSQL
│   ├── bigdata_common.py      # rutas, registro de fuentes y log de cargas
│   ├── db_conn.py             # conexión (lee .env)
│   └── verificar_integridad_bd.py
├── exportaciones/  # plantilla de la ficha municipal
├── docs/           # resumen técnico de la base y cambios de la depuración
├── img/
├── INSTALACION.md
└── requirements.txt
```

## Cómo correrlo

Ver [`INSTALACION.md`](INSTALACION.md). En resumen: PostgreSQL 17 con PostGIS, `pip install -r requirements.txt`, copiar `.env.example` a `.env` y ejecutar los scripts de `sql/` en orden.

**Datos:** el repositorio no incluye `datos_raw/` (unos 14 GB) ni el respaldo de la base. Todas las fuentes son públicas y cada `descargar_*.py` indica de dónde sale su dato.

---
Daniel Gómez Sermeño · [Portafolio](https://danielgomez03.github.io) · [LinkedIn](https://www.linkedin.com/in/danielgomezsermeno)

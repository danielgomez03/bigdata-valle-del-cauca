# Qué hay en la base de datos — Big Data Valle del Cauca

*Corte: 2026-10-01*

Resumen técnico de la base geoespacial del Valle del Cauca — estructura, contenido real, cobertura por municipio y huecos pendientes — para definir qué productos construir primero.

## Cifras clave

| | |
|---|---|
| **Filas totales en la base** | 26.026.981 |
| **Tablas** | 49 |
| **Fuentes de datos documentadas** | 75 |
| **Municipios con malla territorial** | 42 / 42 |

---

## 1. Qué es esta base

Es una base de datos PostgreSQL/PostGIS organizada alrededor de la división territorial oficial del Valle del Cauca. Cada módulo temático (seguridad, contratación, catastro, electoral, etc.) es una capa que se conecta a esa malla geográfica por el código de municipio — y en varios casos, hasta nivel de barrio, comuna o mesa de votación. Toda fila cargada tiene trazabilidad: de qué fuente salió, cuándo se descargó y con qué licencia (75 fuentes registradas, 163 cargas documentadas).

## 2. La columna vertebral territorial

Todo módulo cuelga de esta jerarquía. Entre más abajo llega un dato en esta cadena, más fino es el análisis que permite — por eso la cobertura real varía mucho de un módulo a otro.

```
departamento (1)
  → municipio (42)
    → comuna (84) / corregimiento (435)
      → barrio (819) / vereda (36)
        → manzana (43.057) / sector censal (1.333)
```

Además hay tablas "traductoras" (`equivalencia_territorial`, `divipole_municipio`) porque DANE, la Registraduría y cada fuente externa usan sistemas de códigos distintos para el mismo municipio o barrio.

## 3. Inventario por módulo temático

Cada bloque es un módulo. La cobertura indica cuántos de los 42 municipios tiene — útil para saber de entrada qué análisis se pueden hacer a nivel departamental hoy y cuáles solo en parte del territorio.

### Territorial — la malla base
*Cobertura: es la base del sistema, no aplica*

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `municipio` | 42 | Los 42 municipios del Valle, código DANE |
| `comuna` | 84 | Comunas urbanas de los municipios que las tienen definidas |
| `corregimiento` | 435 | Corregimientos rurales |
| `barrio` | 819 | Barrios con código oficial |
| `vereda` | 36 | Veredas rurales con código |
| `centro_poblado` | 564 | Cabeceras corregimentales y caseríos |
| `manzana` | 43.057 | Manzanas censales DANE, la unidad geográfica más fina |
| `sector_censal` | 1.333 | Sectores censales DANE |
| `seccion_censal` | 3.771 | Secciones censales DANE |
| `capa_geografica` | 45.067 | Capas adicionales: cuadrantes de policía, zonas urbanas, manzanas, comunas |
| `equivalencia_territorial` | 14.499 | Tabla puente entre codificaciones DANE / Registraduría / fuentes externas |
| `divipole_municipio` | 42 | Códigos de municipio de la Registraduría (distintos a los de DANE) |

### Demografía
*Cobertura: 42/42 municipios*

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `demografia_detalle` | 128.198 | 12+ temáticas del censo 2018: vivienda, migración, alfabetismo, agua, saneamiento, mortalidad |
| `demografia_socioeconomica` | 372 | Población y estrato predominante por barrio |
| `indicador_socioeconomico` | 3.234 | NBI, IPM (con 15 privaciones), cobertura en salud, estratificación autodeclarada |

### Seguridad
*Cobertura: 42/42 municipios* — el módulo más completo del proyecto

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `incidente_seguridad` | 997.839 | 12+ tipos de delito, con geometría, 2018 en adelante |
| `equipamiento_social` | 14.524 | Incluye CAI, estaciones de policía, cámaras de fotodetección (~130 registros de seguridad) y salud/educación/cultura |

### Movilidad

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `movilidad_via` | 6.936 | Vías y ciclorrutas con geometría |
| `accidente_transito` | 120.925 | Accidentes de tránsito por tipo, actores involucrados |
| `parque_automotor` | 19.929 | Vehículos registrados RUNT por tipo, servicio y año — **28/42 municipios** (los demás no tienen registro en la fuente) |

### Catastro e inmobiliario
*Cobertura: 24/42 municipios* — el hueco más importante del proyecto

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `predio_catastral` | 366.611 | Predios con área y destinación económica — **24/42 municipios, sin Cali, sin geometría, sin avalúo** |
| `avaluo_inmobiliario` | 0 | Vacía — no se encontró fuente pública con valor de predio |
| `uso_suelo_pot` | 21.179 | Zonificación del POT de Cali: uso del suelo, tratamientos, perímetro urbano — **solo Cali** |

### Electoral
*Cobertura: 42/42 municipios* — el módulo más grande en volumen

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `resultado_electoral` | 22.630.928 | Mesa a mesa: Presidencial, Senado, Cámara (2018, 2022, 2026) y Gobernador/Asamblea/Alcalde/Concejo/JAL (2019, 2023) |
| `resultado_electoral_municipio` | 26.320 | 2014 (Presidencial, Senado) y 2015 (Asamblea, Concejo) — **a nivel municipio, no mesa** (única fuente disponible para esos años) |
| `candidato` | 19.776 | Candidatos históricos, todas las elecciones cargadas |
| `partido` | 464 | Partidos y movimientos políticos |
| `puesto_votacion` / `mesa_votacion` | 1.227 / 13.575 | Puestos y mesas de votación con ubicación |

### Contratación pública
*Cobertura: 42/42 municipios*

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `contrato_publico` | 562.663 | Contratos 2015 en adelante, con valor, entidad, contratista, estado — SECOP I y II distinguidos |
| `contratista` | 103.741 | Personas y empresas contratistas, por NIT |
| `entidad_publica` | 308 | Entidades contratantes |

### Empresarial
*Registro mercantil crudo — recién incorporado, pendiente de depurar*

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `empresa_rues` | 861.119 | Registro mercantil de las 7 cámaras de comercio del Valle — **sin deduplicar, sin municipio exacto** (solo cámara de comercio) |
| `empresa` | 0 | Vacía a propósito: poblarla exige decidir qué matrícula representa "la empresa" cuando hay duplicados |

### Ambiental
*El módulo más delgado del proyecto*

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `estacion_calidad_aire` | 23 | Inventario de estaciones IDEAM/CVC — sin la serie de mediciones (sería +3,8 millones de filas) |
| `registro_ambiental` | 162 | Serie limitada de calidad de aire, solo estaciones de Cali |

### Conflicto y migración

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `victima_conflicto` | 7.598 | Registro Único de Víctimas, **42/42 municipios** |
| `defuncion_causa` | 143 | Mortalidad materna por causa, municipio y año |
| `migracion_venezolana` | 417 | Solo a nivel departamental (límite real de la fuente, no se puede bajar a municipio) |

### Opinión pública

| Tabla | Filas | Qué contiene |
|---|---:|---|
| `encuesta_opinion` | 0 | Vacía — no existe fuente pública de encuestas; requeriría datos propios o comprados |

---

## 4. Cómo se conectan los módulos entre sí

- **`cod_municipio`** es la llave que comparten prácticamente todas las tablas — es el punto de partida para cruzar cualquier par de módulos (ej. contratación × seguridad × pobreza, los 42 municipios a la vez).
- Seguridad, demografía y equipamiento social bajan hasta **`cod_barrio`** / **`cod_comuna`** — permite análisis intraurbanos en Cali y otras cabeceras con barrios cargados.
- Electoral baja hasta **`id_mesa`** / **`id_puesto`** (2018 en adelante) — permite detectar mesas atípicas, no solo totales por municipio.
- Catastro y empresarial son "planos": sin geometría de predio y sin municipio exacto respectivamente — se cruzan por municipio o cámara de comercio, no por punto en el mapa.

## 5. Lo que falta — para no prometer algo que el dato no sostiene

| Hueco | Detalle |
|---|---|
| **Sin avalúo catastral** | Ninguna fuente pública encontrada trae valor de predio. Cualquier artefacto que necesite "cuánto vale un predio" no se puede construir todavía con dato abierto. |
| **Catastro incompleto** | `predio_catastral` cubre 24 de 42 municipios y no incluye Cali — el municipio más grande del departamento queda fuera de esa tabla. |
| **Empresarial sin depurar** | `empresa_rues` trae duplicados (una empresa puede tener varias matrículas) y solo sabe en qué cámara de comercio está registrada, no en qué municipio exacto opera (una cámara cubre varios municipios). |
| **Ambiental muy delgado** | Solo hay inventario de estaciones de calidad de aire, no la serie de mediciones. No hay datos de cuencas, riesgo de inundación ni cobertura vegetal. |
| **2014-2015 electoral sin mesa** | Esos dos años solo llegan a nivel municipio — no se pueden hacer análisis de mesas atípicas ni mapas de precisión como con 2018 en adelante. |
| **Sin opinión pública** | No existe ninguna fuente abierta de encuestas. Cualquier producto de "percepción ciudadana" necesitaría datos propios. |

## 6. Material para pensar en artefactos

Ideas concretas que el dato actual ya soporta. No son una propuesta cerrada — son punto de partida para la conversación.

| Artefacto | Qué haría | Tablas que usa | Estado |
|---|---|---|---|
| **Ficha territorial** | Perfil navegable por municipio (y por comuna/barrio en Cali): demografía, seguridad, contratación y pobreza en una sola vista, con ranking entre los 42. | `municipio`, `demografia_detalle`, `incidente_seguridad`, `contrato_publico` | ✅ Dato listo — ya existe un primer prototipo (`ficha_municipal_valle.html`) |
| **Tablero de contratación** | Seguimiento de los 562.663 contratos: concentración de contratistas por municipio, valores atípicos, estado de ejecución. | `contrato_publico`, `contratista`, `entidad_publica` | ✅ Dato listo |
| **Mapa de seguridad** | Incidentes por tipo de delito, barrio y cuadrante de policía — para priorizar presencia policial o focalizar intervención social. | `incidente_seguridad`, `capa_geografica` | ✅ Dato listo |
| **Lectura electoral histórica** | Resultados mesa a mesa 2018-2026 cruzados con estrato y violencia por barrio — mapas de calor por candidato, mesas atípicas. | `resultado_electoral`, `demografia_socioeconomica`, `incidente_seguridad` | ✅ Dato listo — ya existe un primer prototipo (`informe_nivel3_valle.html`) |
| **Radar empresarial** | Densidad de empresas activas por cámara de comercio y sector económico (CIIU) — útil como contexto, no como universo exacto por municipio. | `empresa_rues` | ⚠️ Posible, con ajustes — requiere depurar duplicados antes de publicar cifras |
| **Puntos críticos de accidentalidad** | Cruce de accidentes de tránsito con vías y parque automotor para priorizar intervención vial. | `accidente_transito`, `movilidad_via`, `parque_automotor` | ⚠️ Posible, con ajustes — `parque_automotor` solo cubre 28/42 municipios |
| **Priorización social** | NBI, IPM y cobertura en salud por municipio, para focalizar programas sociales o inversión pública. | `indicador_socioeconomico` | ✅ Dato listo |

---

*Base PostgreSQL/PostGIS · 49 tablas · 75 fuentes documentadas en `fuente_dato` · generado a partir del estado real de la base, no de un plan.*

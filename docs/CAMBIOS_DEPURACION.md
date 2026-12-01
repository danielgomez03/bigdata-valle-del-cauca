# Depuración de scripts, fase 1 (22 de octubre de 2026)

Objetivo: dejar los scripts sin rutas de una sola máquina y sin código copiado, **sin cambiar lo que hacen**.

| | Antes | Después |
|---|---:|---:|
| Archivos `.py` en `scripts/` | 95 | 94 |
| Líneas de código | 16.140 | 15.180 |
| Rutas absolutas `C:\Users\...` | 89 | 1 (ver abajo) |
| Copias de `obtener_o_insertar_fuente` | 51 | 13 |

## Qué se hizo
1. **`bigdata_common.py` (nuevo).** Define `ROOT` (la carpeta del proyecto; se puede forzar con la variable `BIGDATA_ROOT`), `registrar_fuente()` y `registrar_log_carga()`.
2. **Rutas.** 88 rutas escritas a mano en 80 scripts ahora se arman con `ROOT`. Cada reemplazo se comprobó automáticamente: con la raíz original, la ruta nueva da exactamente el texto anterior.
3. **Funciones repetidas.** 38 scripts dejaron de llevar su propia copia de `obtener_o_insertar_fuente` y de `registrar_log`; ahora llaman a las funciones comunes (una línea). Quedan 13 scripts con su versión propia porque tienen diferencias reales (valores fijos, otras firmas) y no se tocaron.
4. **Análisis de JAL.** Se borraron `jal_cali_2023_informe_md.py` (versión técnica vieja del informe) y `jal_cali_2023_p5_run.py` (calculadora reemplazada), y `jal_cali_2023_p5_md.py` se redujo a `jal_cali_2023_p5_excel.py`, que conserva solo lo que se usa.

## Cómo se comprobó que nada cambió
- **Todos los scripts compilan** (`python -m compileall`).
- **Salidas de JAL idénticas:** el informe en Markdown y el simulador se regeneraron con el código nuevo y el resultado es byte a byte el mismo (mismo sha256).
- **Registro de fuentes:** en una copia de la base restaurada del dump, para 36 scripts se ejecutó la función original y la nueva con los mismos datos; en todos dieron el mismo `id_fuente` y la misma fila guardada. 2 scripts no se pudieron probar por depender de variables definidas en otro lugar.
- **`verificar_integridad_bd.py`** (con rutas nuevas) dio exactamente la misma salida que la versión original sobre la copia: 49 tablas, 0 huérfanos de llave foránea, 0 geometrías inválidas.
- La copia restaurada del dump tiene los mismos conteos en las 49 tablas que la base original.

## Lo que no se hizo (siguientes fases)
- **Una sola ruta que no se pudo arreglar:** `18_cargar_barrios_buenaventura_puntos.py` lee de una carpeta temporal de una sesión anterior. Es un cargador de una sola vez que ya se ejecutó.
- **Archivar los cargadores de una sola vez** (`02` a `18`, `28`, `35`): ya cumplieron su función y sus datos están en la base.
- **Agrupar por fuente** (Policía, SECOP, Electoral, Demografía DANE...) en módulos que descarguen, carguen y verifiquen.

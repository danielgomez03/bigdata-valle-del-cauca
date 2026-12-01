-- Memoria Maestra v20 -> v21, Tarea 3. Antes de mezclar SECOP I (El Cairo,
-- Riofrio, Ulloa -- los 3 municipios que nunca migraron a SECOP II, ver v20
-- para el diagnostico completo) con los 562.439 contratos de SECOP II ya
-- cargados, se distingue el origen explicitamente: cuantia_proceso/
-- cuantia_contrato de SECOP I y valor de SECOP II probablemente NO son
-- comparables 1:1 (distinta metodologia de reporte, distinta epoca) --
-- mismo tipo de error que costo 61.674 casos mal descartados con SIEDCO
-- (ver Memoria v19 leccion critica). Cualquier analisis agregado por VALOR
-- que cruce ambos sistemas debe filtrar o agrupar por sistema_origen primero.
ALTER TABLE contrato_publico
    ADD COLUMN sistema_origen VARCHAR(10) NOT NULL DEFAULT 'SECOP II'
    CHECK (sistema_origen IN ('SECOP I', 'SECOP II'));
-- El DEFAULT aplica retroactivamente a las 562.439 filas ya existentes
-- (todas eran de SECOP II) sin necesidad de un UPDATE aparte.

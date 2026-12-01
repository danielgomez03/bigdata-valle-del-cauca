-- Memoria Maestra v18 -> v19: cierre de "infraestructura de seguridad" del
-- documento fundacional (CAI, estaciones, cuadrantes y camaras).
--
-- Los cuadrantes de vigilancia de la Policia Metropolitana de Cali (capa
-- idesc:mc_cuadrantes_mecal, 287 poligonos) son zonas operativas, no parte de
-- la jerarquia territorial DANE, pero capa_geografica es la unica tabla con
-- geometria de poligonos y su FK a nivel_geografico_valido existe justamente
-- para extender los tipos admitidos de forma controlada. Se registran en el
-- mismo nivel que barrio (4): un cuadrante es comparable en tamano a un
-- barrio y cuelga de municipio, no de barrio.
INSERT INTO nivel_geografico_valido (tipo, nivel, geometria_esperada)
VALUES ('cuadrante_policia', 4, 'MultiPolygon')
ON CONFLICT DO NOTHING;

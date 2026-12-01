"""
Cruce espacial manzana -> barrio usando el centroide de la manzana (ST_Within del
centroide dentro del poligono de barrio). Solo aplica a manzanas de Santiago de Cali
(76001), que es el unico municipio con barrios cargados hoy. El resto de manzanas del
Valle queda con cod_barrio NULL correctamente (no hay barrios cargados para ellas).

Actualiza manzana.cod_barrio y registra el resultado en equivalencia_territorial.
"""
from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

print("=" * 60)
print("Cruce espacial manzana -> barrio (ST_Within centroide)")
print("=" * 60)

with engine.begin() as conn:
    resultado = conn.execute(text("""
        SELECT m.codigo AS cod_manzana, b.codigo AS cod_barrio
        FROM capa_geografica m
        JOIN capa_geografica b
          ON b.tipo = 'barrio'
         AND ST_Within(ST_Centroid(m.geom), b.geom)
        WHERE m.tipo = 'manzana'
    """)).fetchall()

print(f"\n[1/4] Manzanas con match espacial a un barrio: {len(resultado)}")

with engine.connect() as conn:
    total_manzanas = conn.execute(text("SELECT COUNT(*) FROM manzana")).scalar()
print(f"      Total manzanas en BD: {total_manzanas} (el resto son de otros municipios, sin barrio cargado aun)")

# -- Actualizar manzana.cod_barrio ---------------------------------------------
print("\n[2/4] Actualizando manzana.cod_barrio...")
actualizadas = 0
with engine.begin() as conn:
    for cod_manzana, cod_barrio in resultado:
        conn.execute(text(
            "UPDATE manzana SET cod_barrio = :cod_barrio WHERE cod_manzana = :cod_manzana"
        ), {"cod_barrio": cod_barrio, "cod_manzana": cod_manzana})
        actualizadas += 1
print(f"  -> {actualizadas} filas actualizadas")

# -- Poblar equivalencia_territorial --------------------------------------------
print("\n[3/4] Insertando en equivalencia_territorial...")
id_fuente_row = None
with engine.connect() as conn:
    id_fuente_row = conn.execute(text(
        "SELECT id_fuente FROM fuente_dato WHERE nombre_dataset = 'Barrios de Santiago de Cali'"
    )).fetchone()
id_fuente = id_fuente_row[0] if id_fuente_row else None

insertadas = 0
with engine.begin() as conn:
    for cod_manzana, cod_barrio in resultado:
        conn.execute(text("""
            INSERT INTO equivalencia_territorial
                (tipo_origen, codigo_origen, tipo_destino, codigo_destino, metodo_asignacion, id_fuente)
            VALUES ('manzana', :cod_manzana, 'barrio', :cod_barrio, 'centroide', :id_fuente)
            ON CONFLICT (tipo_origen, codigo_origen, tipo_destino, codigo_destino) DO NOTHING
        """), {"cod_manzana": cod_manzana, "cod_barrio": cod_barrio, "id_fuente": id_fuente})
        insertadas += 1
print(f"  -> {insertadas} filas insertadas en equivalencia_territorial")

# -- Validacion ------------------------------------------------------------------
print("\n[4/4] Validacion:")
with engine.connect() as conn:
    con_barrio = conn.execute(text("SELECT COUNT(*) FROM manzana WHERE cod_barrio IS NOT NULL")).scalar()
    sin_barrio_cali = conn.execute(text("""
        SELECT COUNT(*) FROM manzana m
        JOIN seccion_censal s ON s.cod_seccion = m.cod_seccion
        JOIN sector_censal se ON se.cod_sector = s.cod_sector
        WHERE se.cod_municipio = '76001' AND m.cod_barrio IS NULL
    """)).scalar()
    total_equiv = conn.execute(text("SELECT COUNT(*) FROM equivalencia_territorial")).scalar()
    print(f"  manzana.cod_barrio poblado: {con_barrio} / {total_manzanas}")
    print(f"  Manzanas de Cali SIN barrio asignado (posible hueco/borde): {sin_barrio_cali}")
    print(f"  Total equivalencia_territorial: {total_equiv}")

print("\nScript 11 finalizado.")

"""
Chequeo de integridad reutilizable para bigdata_valle. No es un script de carga (por
eso no tiene numero de fase), es una herramienta de QA para correr despues de cada
carga o periodicamente. Revisa:
  1. Huerfanos de FK en las 35 tablas del modelo (genera las consultas dinamicamente
     desde information_schema, no hay que mantener una lista a mano).
  2. Geometrias invalidas en cualquier tabla con columna tipo geometry (ST_IsValid).
  3. Conteo de filas de todas las tablas base (para detectar caidas o duplicados
     inesperados entre corridas).

Guarda un reporte con fecha en logs/ ademas de imprimirlo en consola.
"""
from bigdata_common import ROOT  # noqa: E402
import sys
from datetime import datetime
from pathlib import Path
from sqlalchemy import text
from db_conn import get_engine

# La consola de Windows usa cp1252 por defecto, que no puede imprimir el
# simbolo de advertencia (aparecio por primera vez con las 36 geometrias
# invalidas de uso_suelo_pot, 2026-09-03) -- forzar UTF-8 evita el crash sin
# tener que evitar caracteres especiales en los mensajes de log.
sys.stdout.reconfigure(encoding="utf-8")

engine = get_engine()

LOG_DIR = Path(str(ROOT / "logs"))
LOG_DIR.mkdir(exist_ok=True)
reporte = []

def log(linea=""):
    print(linea)
    reporte.append(linea)

log("=" * 70)
log(f"VERIFICACION DE INTEGRIDAD - bigdata_valle - {datetime.now().isoformat(timespec='seconds')}")
log("=" * 70)

with engine.connect() as conn:
    # 1) Huerfanos de FK, generado dinamicamente.
    #    OJO: se usa pg_constraint con conkey/confkey (no information_schema.
    #    constraint_column_usage) porque ese catalogo NO preserva el orden de
    #    columnas en FKs compuestas -- con una FK de 2+ columnas devuelve las
    #    combinaciones cruzadas sin garantizar la correspondencia posicional
    #    correcta. Se detecto este bug el 2026-07-01 al agregar la primera FK
    #    compuesta del proyecto (capa_geografica(tipo,nivel)).
    log("\n[1] Huerfanos de Foreign Key")
    fks_raw = conn.execute(text("""
        SELECT
            con.conname,
            cl.relname AS from_table,
            array_agg(att.attname ORDER BY u.ord)  AS from_columns,
            clf.relname AS to_table,
            array_agg(attf.attname ORDER BY u.ord) AS to_columns
        FROM pg_constraint con
        JOIN pg_class cl  ON cl.oid  = con.conrelid
        JOIN pg_class clf ON clf.oid = con.confrelid
        JOIN LATERAL unnest(con.conkey, con.confkey) WITH ORDINALITY AS u(attnum, confattnum, ord) ON true
        JOIN pg_attribute att  ON att.attrelid  = con.conrelid  AND att.attnum  = u.attnum
        JOIN pg_attribute attf ON attf.attrelid = con.confrelid AND attf.attnum = u.confattnum
        WHERE con.contype = 'f' AND con.connamespace = 'public'::regnamespace
        GROUP BY con.conname, cl.relname, clf.relname
        ORDER BY cl.relname
    """)).fetchall()

    total_huerfanos = 0
    for conname, from_table, from_cols, to_table, to_cols in fks_raw:
        if from_table == to_table and from_cols == to_cols:
            continue  # autorreferencia trivial, se salta
        from_tuple = ", ".join(f'"{c}"' for c in from_cols)
        to_tuple = ", ".join(f'"{c}"' for c in to_cols)
        condicion_no_nulo = " AND ".join(f'"{c}" IS NOT NULL' for c in from_cols)
        q = f"""
            SELECT COUNT(*) FROM "{from_table}"
            WHERE {condicion_no_nulo}
              AND ({from_tuple}) NOT IN (SELECT {to_tuple} FROM "{to_table}")
        """
        n = conn.execute(text(q)).scalar()
        if n > 0:
            total_huerfanos += n
            log(f"  ⚠ {from_table}({','.join(from_cols)}) -> {to_table}({','.join(to_cols)}): {n} huerfanos")
    if total_huerfanos == 0:
        log(f"  OK: 0 huerfanos en {len(fks_raw)} relaciones FK revisadas")
    else:
        log(f"  TOTAL huerfanos encontrados: {total_huerfanos}")

    # 2) Geometrias invalidas
    log("\n[2] Geometrias invalidas")
    geom_cols = conn.execute(text("""
        SELECT f_table_name, f_geometry_column FROM geometry_columns WHERE f_table_schema='public'
    """)).fetchall()
    total_invalidas = 0
    for tabla, col in geom_cols:
        n_total = conn.execute(text(f'SELECT COUNT(*) FROM "{tabla}" WHERE "{col}" IS NOT NULL')).scalar()
        n_inv = conn.execute(text(f'SELECT COUNT(*) FROM "{tabla}" WHERE "{col}" IS NOT NULL AND NOT ST_IsValid("{col}")')).scalar()
        estado = "OK" if n_inv == 0 else f"⚠ {n_inv} INVALIDAS"
        log(f"  {tabla}.{col}: {n_total} geometrias | {estado}")
        total_invalidas += n_inv

    # 3) Conteo de filas de todas las tablas
    log("\n[3] Conteo de filas por tabla")
    tablas = [r[0] for r in conn.execute(text(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY table_name"
    )).fetchall()]
    for t in tablas:
        n = conn.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar()
        log(f"  {t}: {n}")

log("\n" + "=" * 70)
log(f"RESUMEN: {total_huerfanos} huerfanos FK | {total_invalidas} geometrias invalidas | {len(tablas)} tablas revisadas")
log("=" * 70)

archivo_log = LOG_DIR / f"integridad_{datetime.now().strftime('%Y%m%d_%H%M')}.txt"
archivo_log.write_text("\n".join(reporte), encoding="utf-8")
print(f"\nReporte guardado en: {archivo_log}")

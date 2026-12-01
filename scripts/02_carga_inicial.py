"""
BIG DATA VALLE DEL CAUCA
Script 02 — Carga inicial: departamentos, municipios y shapefile de municipios
Autor: Daniel | Junio 2026

Orden de ejecucion:
    1. 00_crear_base_de_datos.sql  (en DBeaver)
    2. 01_modelo_definitivo_v2.sql (en DBeaver)
    3. Este script: python 02_carga_inicial.py

Que hace:
    - Carga 33 departamentos desde Departamentos.xlsx
    - Carga 42 municipios del Valle desde Municipios.xlsx
    - Carga 42 geometrias de municipios desde ValleDelCauca.shp
    - Registra cada carga en log_carga automaticamente
    - Muestra resumen final del estado de la BD
"""

from bigdata_common import ROOT  # noqa: E402
import os
import sys
from datetime import date, datetime

import pandas as pd
from sqlalchemy import text
from db_conn import get_engine

# ==============================================================================
# CONFIGURACION — editar solo esta seccion si algo cambia
# ==============================================================================
# Credenciales de BD: ver .env en la raiz del proyecto (no se hardcodean aqui)

RUTAS = {
    "departamentos": str(ROOT / "datos_procesados/Departamentos.xlsx"),
    "municipios":    str(ROOT / "datos_procesados/Municipios.xlsx"),
    "shapefile":     str(ROOT / "mapas/gadm_municipios/ValleDelCauca.shp"),
}

RESPONSABLE = "Daniel"

# IDs de fuente_dato (insertados por 01_modelo_definitivo_v2.sql)
ID_FUENTE_DIVIPOLA = 1
ID_FUENTE_GADM     = 2


# ==============================================================================
# HELPERS DE TRAZABILIDAD
# ==============================================================================

def registrar_log(conn, tabla, id_fuente, archivo, fecha_desc,
                  leidos, cargados, errores, modo, estado, obs=""):
    conn.execute(text("""
        INSERT INTO log_carga (
            tabla_destino, id_fuente, archivo_original, fecha_descarga,
            registros_leidos, registros_cargados, registros_error,
            modo_carga, responsable, estado, observaciones
        ) VALUES (
            :tabla, :fuente, :arch, :fdesc,
            :leidos, :cargados, :errores,
            :modo, :resp, :estado, :obs
        )
    """), dict(tabla=tabla, fuente=id_fuente, arch=archivo, fdesc=fecha_desc,
               leidos=leidos, cargados=cargados, errores=errores,
               modo=modo, resp=RESPONSABLE, estado=estado, obs=obs))
    print(f"   Log registrado: {tabla} | {cargados} filas | {estado}")


def contar(conn, tabla):
    try:
        return conn.execute(text(f"SELECT COUNT(*) FROM {tabla}")).scalar()
    except Exception:
        return "tabla no existe"


# ==============================================================================
# CARGA 1: DEPARTAMENTOS
# ==============================================================================

def cargar_departamentos(engine):
    print("\n─── DEPARTAMENTOS ────────────────────────────────────")
    ruta = RUTAS["departamentos"]

    if not os.path.exists(ruta):
        print(f"   AVISO: archivo no encontrado en {ruta}")
        print("   Verifica la ruta en la seccion CONFIGURACION.")
        return

    df = pd.read_excel(ruta)
    df.columns = df.columns.str.strip()
    df = df.rename(columns={"Código": "cod_departamento", "Nombre": "nombre"})
    df = df[["cod_departamento", "nombre"]].copy()
    df["cod_departamento"] = df["cod_departamento"].astype(str).str.strip().str.zfill(2)
    df = df.dropna(subset=["cod_departamento", "nombre"])
    df = df[df["cod_departamento"].str.match(r"^\d{2}$")]  # solo codigos validos

    print(f"   Leidos: {len(df)} departamentos")

    with engine.connect() as conn:
        ya_hay = conn.execute(text("SELECT COUNT(*) FROM departamento")).scalar()
        if ya_hay > 0:
            print(f"   La tabla ya tiene {ya_hay} registros. Saltando.")
            return

        try:
            df.to_sql("departamento", engine, if_exists="append", index=False)
            registrar_log(conn, "departamento", ID_FUENTE_DIVIPOLA,
                          os.path.basename(ruta), date(2025, 7, 1),
                          len(df), len(df), 0, "append", "exitoso",
                          f"Carga inicial. {len(df)} departamentos nacionales DANE.")
            conn.commit()
            print(f"   OK: {len(df)} departamentos cargados.")
        except Exception as e:
            registrar_log(conn, "departamento", ID_FUENTE_DIVIPOLA,
                          os.path.basename(ruta), date(2025, 7, 1),
                          len(df), 0, len(df), "append", "fallido", str(e))
            conn.commit()
            print(f"   ERROR: {e}")
            raise


# ==============================================================================
# CARGA 2: MUNICIPIOS
# ==============================================================================

def cargar_municipios(engine):
    print("\n─── MUNICIPIOS ───────────────────────────────────────")
    ruta = RUTAS["municipios"]

    if not os.path.exists(ruta):
        print(f"   AVISO: archivo no encontrado en {ruta}")
        return

    df = pd.read_excel(ruta)
    df.columns = df.columns.str.strip()
    df = df.rename(columns={"Código": "cod_municipio", "Nombre": "nombre"})
    df["cod_municipio"]    = df["cod_municipio"].astype(str).str.strip().str.zfill(5)
    df["cod_departamento"] = df["cod_municipio"].str[:2]
    df = df[["cod_municipio", "cod_departamento", "nombre"]].copy()
    df = df.dropna(subset=["cod_municipio", "nombre"])

    # Solo Valle del Cauca
    df_valle = df[df["cod_departamento"] == "76"].copy()
    print(f"   Total en archivo: {len(df)} | Valle del Cauca (76): {len(df_valle)}")

    with engine.connect() as conn:
        ya_hay = conn.execute(text("SELECT COUNT(*) FROM municipio")).scalar()
        if ya_hay > 0:
            print(f"   La tabla ya tiene {ya_hay} registros. Saltando.")
            return

        try:
            df_valle.to_sql("municipio", engine, if_exists="append", index=False)
            registrar_log(conn, "municipio", ID_FUENTE_DIVIPOLA,
                          os.path.basename(ruta), date(2025, 7, 1),
                          len(df), len(df_valle), 0, "append", "exitoso",
                          f"Solo municipios Valle del Cauca (cod_dep=76). "
                          f"Total archivo: {len(df)}, cargados: {len(df_valle)}.")
            conn.commit()
            print(f"   OK: {len(df_valle)} municipios del Valle cargados.")
        except Exception as e:
            registrar_log(conn, "municipio", ID_FUENTE_DIVIPOLA,
                          os.path.basename(ruta), date(2025, 7, 1),
                          len(df), 0, len(df_valle), "append", "fallido", str(e))
            conn.commit()
            print(f"   ERROR: {e}")
            raise


# ==============================================================================
# CARGA 3: SHAPEFILE DE MUNICIPIOS (capa_geografica)
# ==============================================================================

def cargar_shapefile(engine):
    print("\n─── SHAPEFILE MUNICIPIOS (capa_geografica) ───────────")
    ruta = RUTAS["shapefile"]

    try:
        import geopandas as gpd
        from shapely.geometry import MultiPolygon, Polygon
    except ImportError:
        print("   ERROR: geopandas no instalado.")
        print("   Ejecuta: pip install geopandas --break-system-packages")
        return

    if not os.path.exists(ruta):
        print(f"   AVISO: shapefile no encontrado en {ruta}")
        return

    with engine.connect() as conn:
        ya_hay = conn.execute(text(
            "SELECT COUNT(*) FROM capa_geografica WHERE tipo = 'municipio'"
        )).scalar()
        if ya_hay > 0:
            print(f"   Ya existen {ya_hay} municipios en capa_geografica. Saltando.")
            return

    # Leer shapefile
    gdf = gpd.read_file(ruta)
    print(f"   Columnas: {list(gdf.columns)}")
    print(f"   CRS original: {gdf.crs}")
    print(f"   Registros: {len(gdf)}")

    # Preparar
    mun = gdf[["NAME_2", "geometry"]].copy()
    mun = mun.rename(columns={"NAME_2": "nombre"})
    mun["tipo"]        = "municipio"
    mun["nivel"]       = 2
    mun["codigo"]      = None
    mun["padre_id"]    = None
    mun["id_fuente"]   = ID_FUENTE_GADM
    mun["fecha_dato"]  = date(2024, 1, 1)
    mun["fecha_carga"] = date.today()
    mun["vigente"]     = True
    mun["calidad_dato"] = "media"

    # Reproyectar a WGS84 si es necesario
    if mun.crs and mun.crs.to_epsg() != 4326:
        mun = mun.to_crs(epsg=4326)
        print("   Reproyectado a EPSG:4326")

    # Convertir Polygon a MultiPolygon para consistencia
    def a_multi(geom):
        return MultiPolygon([geom]) if isinstance(geom, Polygon) else geom
    mun["geometry"] = mun["geometry"].apply(a_multi)
    mun = mun.rename_geometry("geom")

    cargados = 0
    errores  = 0
    estado   = "fallido"
    obs      = ""

    try:
        mun.to_postgis("capa_geografica", engine, if_exists="append", index=False)
        cargados = len(mun)
        estado   = "exitoso"
        obs = (
            "Geometrias GADM. tipo=municipio, nivel=2, calidad_dato=media. "
            "EPSG:4326. Reemplazar con IGAC para producto final. "
            "codigo DANE pendiente de cruzar por nombre."
        )
        print(f"   OK: {cargados} municipios cargados en capa_geografica.")
    except Exception as e:
        errores = len(mun)
        obs = str(e)
        print(f"   ERROR en carga PostGIS: {e}")
        raise
    finally:
        with engine.connect() as conn:
            registrar_log(conn, "capa_geografica", ID_FUENTE_GADM,
                          "ValleDelCauca.shp", date(2025, 7, 22),
                          len(mun), cargados, errores, "append", estado, obs)
            conn.commit()


# ==============================================================================
# RESUMEN FINAL
# ==============================================================================

def resumen(engine):
    print("\n══════════════════════════════════════════════════════")
    print("  ESTADO ACTUAL — Big Data Valle del Cauca")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("══════════════════════════════════════════════════════")

    tablas = [
        ("fuente_dato",     "SELECT COUNT(*) FROM fuente_dato"),
        ("log_carga",       "SELECT COUNT(*) FROM log_carga"),
        ("departamento",    "SELECT COUNT(*) FROM departamento"),
        ("municipio",       "SELECT COUNT(*) FROM municipio"),
        ("capa_geografica", "SELECT COUNT(*) FROM capa_geografica WHERE tipo='municipio'"),
        ("comuna",          "SELECT COUNT(*) FROM comuna"),
        ("barrio",          "SELECT COUNT(*) FROM barrio"),
        ("manzana",         "SELECT COUNT(*) FROM manzana"),
        ("corregimiento",   "SELECT COUNT(*) FROM corregimiento"),
        ("vereda",          "SELECT COUNT(*) FROM vereda"),
    ]

    with engine.connect() as conn:
        for nombre, sql in tablas:
            try:
                n = conn.execute(text(sql)).scalar()
                icono = "OK" if n > 0 else "--"
                print(f"   {icono}  {nombre:<30} {n:>6} registros")
            except Exception:
                print(f"   !!  {nombre:<30} error al consultar")

    print("\n  Ultimas cargas registradas:")
    with engine.connect() as conn:
        try:
            rows = conn.execute(text("""
                SELECT tabla_destino, registros_cargados, estado,
                       fecha_carga::date AS fecha
                FROM log_carga
                ORDER BY id_carga DESC LIMIT 5
            """)).fetchall()
            for r in rows:
                print(f"   -> {r[0]:<28} {r[1]:>5} filas  [{r[2]}]  {r[3]}")
        except Exception as e:
            print(f"   No se pudo leer log_carga: {e}")

    print("══════════════════════════════════════════════════════\n")


# ==============================================================================
# MAIN
# ==============================================================================

def main():
    print("=" * 60)
    print("  BIG DATA VALLE DEL CAUCA — Carga inicial")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # Verificar conexion
    try:
        engine = get_engine()
        with engine.connect() as conn:
            version = conn.execute(text("SELECT PostGIS_Version()")).scalar()
        print(f"OK  Conexion exitosa | PostGIS {version.split()[0]}")
    except Exception as e:
        print(f"ERROR de conexion: {e}")
        print("Verifica que PostgreSQL este corriendo y que la BD bigdata_valle exista.")
        sys.exit(1)

    # Ejecutar cargas en orden
    cargar_departamentos(engine)
    cargar_municipios(engine)
    cargar_shapefile(engine)

    # Resumen
    resumen(engine)


if __name__ == "__main__":
    main()

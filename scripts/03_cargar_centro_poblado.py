"""
03_cargar_centro_poblado.py
───────────────────────────────────────────────────────────────────────────────
Fase 1c — Carga centros poblados DIVIPOLA Valle del Cauca
Tablas destino : centro_poblado  (564 registros)
                 capa_geografica (564 puntos, nivel=4, tipo='centro_poblado')
Fuente         : Divipola_-_Valle.xlsx  (encabezado en fila 2)
───────────────────────────────────────────────────────────────────────────────
"""

from bigdata_common import ROOT, registrar_fuente  # noqa: E402
import pandas as pd
from sqlalchemy import text
from urllib.parse import quote_plus
from datetime import date
from db_conn import get_engine

# ══════════════════════════════════════════════════════════════════════════════
# CONFIGURACIÓN
# ══════════════════════════════════════════════════════════════════════════════

ARCHIVO = (
    str(ROOT / "datos_procesados/Divipola - Valle.xlsx")
)

FUENTE = {
    "entidad":        "DANE",
    "nombre_dataset": "DIVIPOLA - Centros Poblados Valle del Cauca",
    "url":            (
        "https://www.dane.gov.co/index.php/estadisticas-por-tema"
        "/demografia-y-poblacion/series-de-poblacion"
    ),
    "confiabilidad":  "alta",
    "fecha_descarga": date.today(),
    "fecha_dato":     None,   # DIVIPOLA no tiene fecha de referencia única
}

engine = get_engine()


# ══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def obtener_o_insertar_fuente(conn):
    return registrar_fuente(conn, FUENTE)


def registrar_log(conn, id_fuente: int, tabla: str, leidos: int,
                  cargados: int, errores: int, estado: str, detalle: str = None):
    conn.execute(text("""
        INSERT INTO log_carga
            (id_fuente, tabla_destino, archivo_original,
             registros_leidos, registros_cargados, registros_error,
             estado)
        VALUES
            (:id_fuente, :tabla_destino, :archivo_original,
             :registros_leidos, :registros_cargados, :registros_error,
             :estado)
    """), {
        "id_fuente":          id_fuente,
        "tabla_destino":      tabla,
        "archivo_original":   ARCHIVO,
        "registros_leidos":   leidos,
        "registros_cargados": cargados,
        "registros_error":    errores,
        "estado":             estado,
    })


# ══════════════════════════════════════════════════════════════════════════════
# LECTURA Y LIMPIEZA
# ══════════════════════════════════════════════════════════════════════════════

print("=" * 60)
print("FASE 1c — Carga de centro_poblado")
print("=" * 60)

print(f"\n[1/4] Leyendo {ARCHIVO} ...")
df = pd.read_excel(ARCHIVO, header=1)   # encabezado en fila 2 → índice 1
print(f"      Columnas detectadas: {list(df.columns)}")
print(f"      Filas brutas:        {len(df)}")

# Renombrar por posición (robusto ante variaciones de nombre en el Excel)
df = df.iloc[:, :9].copy()
df.columns = [
    "cod_departamento", "nom_departamento",
    "cod_municipio",    "nom_municipio",
    "cod_cp",           "nom_cp",
    "tipo",             "longitud", "latitud",
]

# Eliminar filas completamente vacías
df = df.dropna(how="all")
df = df.dropna(subset=["cod_cp"])

# ── Normalización de códigos ─────────────────────────────────────────────────
df["cod_departamento"] = (
    df["cod_departamento"].astype(str).str.strip()
    .str.split(".").str[0]      # quita decimales que Excel agrega a números
    .str.zfill(2)
)
df["cod_municipio"] = (
    df["cod_municipio"].astype(str).str.strip()
    .str.split(".").str[0]
    .str.zfill(5)
)
df["cod_cp"] = (
    df["cod_cp"].astype(str).str.strip()
    .str.split(".").str[0]      # 76001000.0 → "76001000"
    .str.zfill(8)
)

# ── Normalización de textos ──────────────────────────────────────────────────
df["nom_cp"] = df["nom_cp"].astype(str).str.strip()
df["tipo"]   = df["tipo"].astype(str).str.strip().str.upper()   # 'CM' o 'CP'

# ── Normalización de coordenadas ─────────────────────────────────────────────
# Excel en locale colombiano guarda decimales con coma ("-76,521330").
# Si vienen como texto hacemos replace antes de to_numeric; si ya son float
# el replace no tiene efecto porque astype(str) los convierte con punto.
def normalizar_coord(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(
        serie.astype(str).str.strip().str.replace(",", ".", regex=False),
        errors="coerce",
    )

df["longitud"] = normalizar_coord(df["longitud"])
df["latitud"]  = normalizar_coord(df["latitud"])

registros_leidos = len(df)
sin_coords = df[["longitud", "latitud"]].isna().any(axis=1).sum()

print(f"\n[2/4] Datos después de limpieza:")
print(f"      Registros válidos: {registros_leidos}")
print(f"      Por tipo:          {df['tipo'].value_counts().to_dict()}")
print(f"      Municipios únicos: {df['cod_municipio'].nunique()}")
print(f"      Sin coordenadas:   {sin_coords}")

# Diagnóstico: mostrar filas sin coordenadas para revisión manual
if sin_coords > 0:
    print("\n  ⚠ Registros sin coordenadas (se cargan en centro_poblado pero NO en capa_geografica):")
    print(df[df[["longitud", "latitud"]].isna().any(axis=1)][
        ["cod_cp", "nom_cp", "cod_municipio", "tipo"]
    ].to_string(index=False))


# ══════════════════════════════════════════════════════════════════════════════
# INSERCIÓN
# ══════════════════════════════════════════════════════════════════════════════

print("\n[3/4] Insertando en base de datos ...")

cargados_cp   = 0
errores_cp    = 0
detalle_err_cp = []

cargados_geo  = 0
errores_geo   = 0
detalle_err_geo = []

with engine.begin() as conn:

    # ── fuente_dato ──────────────────────────────────────────────────────────
    id_fuente = obtener_o_insertar_fuente(conn)

    # ── centro_poblado ───────────────────────────────────────────────────────
    print("\n  Tabla: centro_poblado")
    for _, row in df.iterrows():
        try:
            conn.execute(text("""
                INSERT INTO centro_poblado
                    (cod_cp, cod_municipio, nombre, tipo, id_fuente)
                VALUES
                    (:cod_cp, :cod_municipio, :nombre, :tipo, :id_fuente)
                ON CONFLICT (cod_cp) DO NOTHING
            """), {
                "cod_cp":        row["cod_cp"],
                "cod_municipio": row["cod_municipio"],
                "nombre":        row["nom_cp"],
                "tipo":          row["tipo"],
                "id_fuente":     id_fuente,
            })
            cargados_cp += 1
        except Exception as e:
            errores_cp += 1
            detalle_err_cp.append(f"{row['cod_cp']}: {e}")

    estado_cp = (
        "exitoso" if errores_cp == 0
        else ("parcial" if cargados_cp > 0 else "fallido")
    )
    registrar_log(
        conn, id_fuente, "centro_poblado",
        registros_leidos, cargados_cp, errores_cp, estado_cp,
        detalle="; ".join(detalle_err_cp[:5]) if detalle_err_cp else None,
    )
    print(f"  → {cargados_cp} cargados | {errores_cp} errores | estado: {estado_cp}")

    # ── capa_geografica (solo filas con coordenadas) ─────────────────────────
    print("\n  Tabla: capa_geografica (tipo='centro_poblado', nivel=4)")
    df_geo = df.dropna(subset=["longitud", "latitud"]).copy()

    for _, row in df_geo.iterrows():
        # WKT con SRID para PostGIS
        geom_ewkt = f"SRID=4326;POINT({row['longitud']} {row['latitud']})"
        try:
            conn.execute(text("""
                INSERT INTO capa_geografica
                    (tipo, nivel, codigo, nombre, geom,
                     vigente, calidad_dato, id_fuente)
                VALUES
                    ('centro_poblado', 4, :codigo, :nombre,
                     ST_GeomFromEWKT(:geom),
                     true, 'alta', :id_fuente)
                ON CONFLICT (tipo, codigo) WHERE vigente DO NOTHING
            """), {
                "codigo":   row["cod_cp"],
                "nombre":   row["nom_cp"],
                "geom":     geom_ewkt,
                "id_fuente": id_fuente,
            })
            cargados_geo += 1
        except Exception as e:
            errores_geo += 1
            detalle_err_geo.append(f"{row['cod_cp']}: {e}")

    estado_geo = (
        "exitoso" if errores_geo == 0
        else ("parcial" if cargados_geo > 0 else "fallido")
    )
    registrar_log(
        conn, id_fuente, "capa_geografica",
        len(df_geo), cargados_geo, errores_geo, estado_geo,
        detalle="; ".join(detalle_err_geo[:5]) if detalle_err_geo else None,
    )
    print(f"  → {cargados_geo} cargados | {errores_geo} errores | estado: {estado_geo}")


# ══════════════════════════════════════════════════════════════════════════════
# VALIDACIÓN FINAL
# ══════════════════════════════════════════════════════════════════════════════

print("\n[4/4] Validación:")
with engine.connect() as conn:

    total_cp = conn.execute(
        text("SELECT COUNT(*) FROM centro_poblado")
    ).scalar()
    print(f"  centro_poblado total       : {total_cp}  (esperado: 564)")

    por_tipo = conn.execute(text("""
        SELECT tipo, COUNT(*) AS n
        FROM centro_poblado
        GROUP BY tipo
        ORDER BY tipo
    """)).fetchall()
    for tipo, n in por_tipo:
        esperado = {"CM": 42, "CP": 522}.get(tipo, "?")
        print(f"    {tipo}: {n}  (esperado: {esperado})")

    total_geo = conn.execute(text("""
        SELECT COUNT(*) FROM capa_geografica
        WHERE tipo = 'centro_poblado'
    """)).scalar()
    print(f"  capa_geografica CP Points  : {total_geo}  (esperado: ~{registros_leidos - sin_coords})")

    logs = conn.execute(text("""
        SELECT tabla_destino, registros_cargados, registros_error, estado
        FROM log_carga
        ORDER BY id_carga DESC
        LIMIT 2
    """)).fetchall()
    print("\n  Últimas entradas en log_carga:")
    for l in logs:
        print(f"    [{l[3]}] {l[0]} → {l[1]} cargados, {l[2]} errores")

# ── Mostrar errores detallados si los hubo ───────────────────────────────────
if detalle_err_cp:
    print(f"\n⚠ Primeros errores en centro_poblado:")
    for e in detalle_err_cp[:10]:
        print(f"  {e}")

if detalle_err_geo:
    print(f"\n⚠ Primeros errores en capa_geografica:")
    for e in detalle_err_geo[:10]:
        print(f"  {e}")

print("\n✅ Script 03 finalizado.")

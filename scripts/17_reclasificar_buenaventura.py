"""
Reclasifica la division territorial de Buenaventura. Ver version anterior de
este script para el contexto completo del hallazgo (Acuerdo 015/1989 + Acuerdo
07/2014). Esta version corrige un bug real de la primera corrida: los codigos
nuevos de corregimiento (76109001-019) COLISIONABAN con los codigos viejos de
las filas mal clasificadas (tambien 76109001-050) -- ON CONFLICT DO NOTHING
dejo silenciosamente los datos viejos bajo los codigos que se creian nuevos.

Orden correcto esta vez:
  1. Borrar TODAS las 50 filas viejas de corregimiento (libera los codigos).
  2. Insertar los 19 corregimientos reales, limpios, en los codigos ahora libres.
  3. Reinsertar las veredas con el codigo de corregimiento correcto (cruce
     mejorado: ahora tambien usa las pistas entre parentesis del propio
     nombre, ej. "San Isidro (Cajambre)" -> Corregimiento 11).
  4. Las que de verdad no cruzan quedan fuera de la BD por ahora (no se
     inventa el dato), reportadas en el log y en version_dato.
"""
from bigdata_common import registrar_fuente  # noqa: E402
import re
import unicodedata
from sqlalchemy import text
from datetime import date
from db_conn import get_engine

engine = get_engine()
COD_MUNICIPIO = "76109"

FUENTE = {
    "entidad":        "Concejo Municipal / Distrital de Buenaventura",
    "nombre_dataset": "Acuerdo 015 de 1989 (comunas/corregimientos/veredas) + Acuerdo 07 de 2014 (localidades)",
    "url":            "https://www.buenaventura.gov.co/images/multimedia/acuerdo_no_015_de_agosto_28_de_1989_-_division_de_comunas_y_corregimientos.pdf",
    "confiabilidad":  "alta",
    "fecha_descarga": date.today(),
    "fecha_dato":     None,
}


def normaliza(s):
    s = str(s).upper().strip()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", s)).strip()


def obtener_o_insertar_fuente():
    with engine.begin() as conn:
        return registrar_fuente(conn, FUENTE)


CORREGIMIENTOS = {
    1: ("Bajo Calima", ["VILLA ESTELMA", "LA BREA", "EL CRUCERO", "KM 11", "KM 12", "EL QUINEO KM 14", "BAJO CALIMA KM 18", "BAJO CALIMA"]),
    2: (None, ["LAS BRISAS KM 12", "SAN ISIDRO", "LA ESPERANZA", "TROJITAS", "CEIBITO", "GUADUAL", "LA PAZ KM 27", "SAN JOAQUIN KM 9 AL 15", "GUAYACAN"]),
    3: ("Punta Magdalena", ["JUANCHACO", "MALAGA Y CIRCUNVECINOS", "LADRILLEROS", "LA BARRA", "LA PLATA", "CABEZON", "BOCAS DEL SAN JUAN"]),
    4: (None, ["LA BOCANA", "PIANGUITA", "PIEDRA PIEDRA", "SANTA DELICIA"]),
    5: (None, ["PUNTA SOLDADO", "PUNTENO", "LA CONTRA", "EL BAJITO", "BELLAVISTA", "AMANES", "COCALITO", "SANTA BARBARA", "CUEVITA MACHETAJERO", "LA POPA"]),
    6: (None, ["CABECERA", "BOCAS DEL CALIMA", "DUPAR", "MALAGUITA", "CUELLAR", "PUERTO PIZARRO", "CHACHAJO"]),
    7: (None, ["ALTO POTEDO", "PITIRRI", "GUADUALITO", "LIMONCITO", "LA MESETA", "MONDOMITO", "COLONIA JACI", "BAJO POTEDO", "CALLE LARGA", "CAMPO HERMOSO"]),
    8: ("Carretera Simón Bolívar", ["ZACARIAS", "BOGOTA", "ZABALETAS", "SABALETAS", "LIMONES", "GUAIMIA", "SAN MARCOS", "LLANO BAJO", "BARTOLO", "SAN PEDRO", "TATABRO", "AGUACLARA", "LADRILLEROS ANCHICAYA"]),
    9: ("Río Anchicayá", ["EL LLANO", "SANTA BARBARA", "SAN ANTONIO", "SAN JOSE", "AMAZONAS", "EL BARCITO", "TAPARAL"]),
    10: ("Río Raposo", ["EL TIGRE", "AUCA", "CALLE HONDA", "SAN FRANCISCO JAVIER", "LETICIA", "CARACOLI"]),
    11: ("Río Cajambre", ["PITAL", "PUNTA BONITA", "TIMBA", "FRAY JUAN", "LA SIERPE", "MAYORQUIN", "BOCAS DE MAYOQUIN", "CALLE LARGA RIO MAYOQUIN", "SAN ISIDRO CAJAMBRE", "LA VUELTA CAJAMBRE"]),
    12: (None, ["SILVA", "LA FRAGUA", "EL CHORRO", "BOCA DE BRAZO", "GUAPICITO", "SAN ISIDRO", "BARCO", "ARAGON"]),
    13: ("Río Yurumanguí", ["VENERAL", "PRIMAVERA", "LA ISLA", "RASTROJO LARGO", "ISLA DEL VENADO", "EL ENCANTO", "EL AGUILA", "SAN ANTONIO YURUMANGUI", "SAN JERONIMO", "EL AGUACATE", "SAN MIGUEL", "PAPAYO", "EL FIRME", "EL BARRANCO", "SAN ANTONITO YURUMANGUI", "LA CONTRA YURUMANGUI"]),
    14: (None, ["JUNTAS", "SANTA RITA", "SAN ANTONIO ALTO", "EL MORRO", "SAN JOSE"]),
    15: ("Puerto Merizalde", ["CHAMUSCADO", "SANTA CRUZ", "SAN JOAQUIN", "JOAQUINCITO", "SAN MIGUEL", "ALAMBIQUE", "EL CACAO", "SAN JOSE", "CONCHERTITO", "SAN FERNANDO", "LA VUELTA", "SAN PEDRO", "AZUCENA", "EL TRIUNFO", "SAN MARTIN", "PASTICO", "PUERTO MERIZALDE"]),
    16: ("San Francisco", ["SAGRADA FAMILIA", "SANTA MARIA", "EL CARMEN", "CALLE LARGA", "SAN ANTONIO", "BETANIA", "MARUCHA", "EL PASTO", "CORRIENTES", "BARTOLA", "DOS QUEBRADAS", "VIJACUAL"]),
    17: ("La Concepción", ["LA BOCA", "JUAN NUNEZ", "JUAN SANTOS", "SAN BARTOLO", "SAN LORENZO", "SAN PABLO", "CASCAJITO", "PUERTO NAYA", "GUADUALITO", "SOLANO", "CALIFORNIA", "SALADITO", "EL VENADO", "MINA", "NICOLAS RAMOS", "CONCEPCION"]),
    18: (None, ["CORDOBA", "BENDICIONES", "SANTA HELENA", "LA ESPERANZA", "BODEGAS KM 34", "CITRONELA", "PALITO", "LA SIERPE", "ZARAGOZA", "TRIANA", "SAN CIPRIANO", "EL SALTO", "CAMINO VIEJO KM 40"]),
    19: (None, ["CISNEROS", "PUEBLO NUEVO", "EL CEDRO", "SOMBRERILLO", "BALSITOS", "EL OSO", "LIMONES", "PLANADAS", "LA SIRIA", "LA NUEVA GUINEA", "PLAYA LARGA", "LA DELFINA", "EL NARANJO"]),
}

# Alias directos para casos con parentesis en el nombre original que ya
# indican el corregimiento pero con grafia distinta a la lista de veredas
ALIAS_DIRECTOS = {
    "SAN ANTONITO YURUMANGUI": 13,
    "SAN ISIDRO CAJAMBRE": 11,
    "LA VUELTA CAJAMBRE": 11,
    "LA CONTRA YURUMANGUI": 13,
    "BOCAS DE MAYOQUIN": 11,
    "CALLE LARGA RIO MAYOQUIN": 11,
}

_vistas = {}
for num, (_, veredas) in CORREGIMIENTOS.items():
    for v in veredas:
        n = normaliza(v)
        _vistas.setdefault(n, set()).add(num)
INDICE_VEREDAS = {n: next(iter(nums)) for n, nums in _vistas.items() if len(nums) == 1}
for alias, num in ALIAS_DIRECTOS.items():
    INDICE_VEREDAS[normaliza(alias)] = num

print("=" * 60)
print("Reclasificación división territorial de Buenaventura (v2, corregida)")
print("=" * 60)
id_fuente = obtener_o_insertar_fuente()

# ============================================================
# 0) Deshacer lo que quedo mal de la corrida anterior
# ============================================================
print("\n[0/6] Deshaciendo veredas mal referenciadas de la corrida anterior...")
with engine.begin() as conn:
    r = conn.execute(text("""
        DELETE FROM vereda WHERE cod_vereda IN (
            SELECT cod_vereda FROM vereda v
            JOIN corregimiento c ON c.cod_corregimiento = v.cod_corregimiento
            WHERE c.cod_municipio = :m
        )
    """), {"m": COD_MUNICIPIO})
    print(f"  -> {r.rowcount} veredas deshechas")

# ============================================================
# 1) Borrar TODAS las 50 filas viejas (libera los codigos 001-050)
# ============================================================
print("\n[1/6] Borrando las 50 filas viejas de corregimiento (para liberar codigos)...")
with engine.connect() as conn:
    viejas = conn.execute(text(
        "SELECT cod_corregimiento, nombre FROM corregimiento WHERE cod_municipio=:m AND id_fuente=9"
    ), {"m": COD_MUNICIPIO}).fetchall()
with engine.begin() as conn:
    conn.execute(text("DELETE FROM corregimiento WHERE cod_municipio=:m AND id_fuente=9"), {"m": COD_MUNICIPIO})
print(f"  -> {len(viejas)} filas borradas, códigos 76109001-050 libres")

# ============================================================
# 2) Insertar los 19 corregimientos reales (codigos ahora libres)
# ============================================================
print("\n[2/6] Insertando 19 corregimientos reales...")
cod_correg_nuevo = {}
for num, (nombre_extra, _) in CORREGIMIENTOS.items():
    cod = COD_MUNICIPIO + str(num).zfill(3)
    cod_correg_nuevo[num] = cod
    nombre = f"Corregimiento {num}" + (f" ({nombre_extra})" if nombre_extra else "")
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO corregimiento (cod_corregimiento, cod_municipio, nombre, id_fuente)
            VALUES (:cod, :mun, :nombre, :id_fuente)
        """), {"cod": cod, "mun": COD_MUNICIPIO, "nombre": nombre, "id_fuente": id_fuente})
print(f"  -> {len(cod_correg_nuevo)} corregimientos insertados limpios")

# ============================================================
# 3) Reinsertar veredas con el cruce mejorado
# ============================================================
print("\n[3/6] Insertando veredas con cruce mejorado...")
movidas = 0
sin_cruce = []
for cod_vieja, nombre in viejas:
    n = normaliza(nombre)
    num_correg = INDICE_VEREDAS.get(n)
    if num_correg is None:
        sin_cruce.append(nombre)
        continue
    cod_padre = cod_correg_nuevo[num_correg]
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO vereda (cod_vereda, cod_corregimiento, nombre, id_fuente)
            VALUES (:cod, :padre, :nombre, :id_fuente)
            ON CONFLICT (cod_vereda) DO NOTHING
        """), {"cod": cod_vieja, "padre": cod_padre, "nombre": nombre, "id_fuente": id_fuente})
    movidas += 1

print(f"  -> {movidas} veredas cargadas con cruce confirmado")
print(f"  -> {len(sin_cruce)} SIN cruce confiable (no se cargan, se documentan): {sin_cruce}")

# ============================================================
# 4) Verificar comunas (ya deberian estar de la corrida anterior)
# ============================================================
print("\n[4/6] Verificando comunas...")
with engine.connect() as conn:
    n_comunas_reales = conn.execute(text(
        "SELECT COUNT(*) FROM comuna WHERE cod_municipio=:m AND tipo='comuna'"
    ), {"m": COD_MUNICIPIO}).scalar()
print(f"  comunas tipo='comuna' ya cargadas: {n_comunas_reales} (esperado 12)")

# ============================================================
# 5) Registrar en version_dato
# ============================================================
print("\n[5/6] Registrando en version_dato...")
with engine.begin() as conn:
    conn.execute(text("""
        INSERT INTO version_dato (tabla_afectada, descripcion, version_anterior, version_nueva, responsable, id_fuente)
        VALUES ('corregimiento, vereda', :desc, 'buenaventura_mal_clasificado', 'buenaventura_reclasificado_v2', 'Daniel', :id_fuente)
    """), {
        "desc": f"Correccion de un bug de colision de codigos en el primer intento (los codigos nuevos de corregimiento coincidian con los viejos y ON CONFLICT dejo datos viejos). Se borraron las 50 filas viejas, se insertaron 19 corregimientos reales limpios, y se recargaron {movidas} veredas con el cruce correcto. {len(sin_cruce)} veredas quedaron sin cargar por falta de cruce confiable: {sin_cruce}",
        "id_fuente": id_fuente,
    })

# ============================================================
# 6) Validacion final
# ============================================================
print("\n[6/6] Validación final:")
with engine.connect() as conn:
    n_com = conn.execute(text("SELECT COUNT(*) FROM comuna WHERE cod_municipio=:m"), {"m": COD_MUNICIPIO}).scalar()
    n_correg = conn.execute(text("SELECT COUNT(*) FROM corregimiento WHERE cod_municipio=:m"), {"m": COD_MUNICIPIO}).scalar()
    n_ver = conn.execute(text(
        "SELECT COUNT(*) FROM vereda v JOIN corregimiento c ON c.cod_corregimiento=v.cod_corregimiento WHERE c.cod_municipio=:m"
    ), {"m": COD_MUNICIPIO}).scalar()
    huerf = conn.execute(text("""
        SELECT COUNT(*) FROM vereda v WHERE NOT EXISTS (SELECT 1 FROM corregimiento c WHERE c.cod_corregimiento=v.cod_corregimiento)
    """)).scalar()
    print(f"  comuna (Buenaventura, total): {n_com}  (esperado 14 = 2 localidades + 12 comunas)")
    print(f"  corregimiento (Buenaventura): {n_correg}  (esperado 19)")
    print(f"  vereda (Buenaventura): {n_ver}  (esperado {movidas})")
    print(f"  vereda huerfanas (sin corregimiento valido): {huerf}")

print("\nScript 17 (v2) finalizado.")

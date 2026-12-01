"""
Ficha Municipal (primer producto demo, Memoria Maestra v19) — pieza 1 de 2:
exportacion. Consulta la BD y genera exportaciones/ficha_municipal_datos.json
con el resumen integrado de los 42 municipios: demografia (piramide 2018,
vivienda, alfabetismo, migracion), socioeconomica (NBI, IPM+privaciones,
estrato), seguridad (series anuales por grupo de delito + tasa por 100k),
contratacion (por anio + top sectores) y electoral (top candidatos por
eleccion). La pieza 2 (exportaciones/ficha_municipal_valle.html) embebe este
JSON — al recargar la BD, correr este script y regenerar el HTML actualiza
el producto completo.

Decisiones:
  - Grupos de delito: se normaliza tipo_delito quitando el sufijo
    "(Policía Nacional)" y los sufijos demograficos "- SEXO/GRUPO", y los
    subtipos de Homicidio/Comparendo se agrupan bajo su prefijo — la ficha
    compara categorias, el detalle fino queda en la BD.
  - Tasa por 100k: con poblacion censada 2018 (unica disponible 42/42) —
    documentado en la ficha como "tasa sobre poblacion censo 2018".
  - Electoral: se exporta un set curado de elecciones (alcalde 19/23,
    gobernador 23, presidente 2a vuelta 18/22/26, senado/camara 22) con top
    6 de candidatos + votos especiales; el filtro por municipio es el
    prefijo divipole del id_puesto.
  - "valle": agregados departamentales para que la ficha compare cada
    municipio contra el Valle (promedios ponderados por poblacion).
"""
from bigdata_common import ROOT  # noqa: E402
import json
import re
from datetime import date
from decimal import Decimal

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

SALIDA = str(ROOT / "exportaciones/ficha_municipal_datos.json")

ELECCIONES_FICHA = [
    ("Alcaldía 2023", 2023, "alcalde", None),
    ("Alcaldía 2019", 2019, "alcalde", None),
    ("Gobernación 2023", 2023, "gobernador", None),
    ("Presidencia 2026 (2ª vuelta)", 2026, "presidente", 2),
    ("Presidencia 2022 (2ª vuelta)", 2022, "presidente", 2),
    ("Presidencia 2018 (2ª vuelta)", 2018, "presidente", 2),
    ("Senado 2022", 2022, "senado", None),
    ("Cámara 2022", 2022, "camara", None),
]


def f(v):
    """Decimal/None -> float/None para JSON."""
    if v is None:
        return None
    if isinstance(v, Decimal):
        return float(v)
    return v


def grupo_delito(tipo):
    t = tipo.replace(" (Policía Nacional)", "")
    base = t.split(" - ")[0].strip()
    return base


def main():
    conn = engine.connect()

    municipios = {r[0]: {"nombre": r[1].title()} for r in conn.execute(text(
        "SELECT cod_municipio, nombre FROM municipio WHERE cod_departamento='76'"
    ))}
    divipole = {r[0]: r[1] for r in conn.execute(text(
        "SELECT cod_dane_municipio, cod_divipole_mun FROM divipole_municipio"
    ))}

    # ---- poblacion 2018 ----
    for r in conn.execute(text("""
        SELECT cod_municipio, poblacion_total FROM demografia_socioeconomica
        WHERE cod_municipio IS NOT NULL AND periodo='censo' AND anio_dato=2018
    """)):
        if r[0] in municipios:
            municipios[r[0]]["poblacion_2018"] = f(r[1])

    # ---- piramide 2018 ----
    print("piramide...")
    for m in municipios.values():
        m["piramide"] = {}
    for r in conn.execute(text("""
        SELECT cod_municipio, sexo, variable, valor FROM demografia_detalle
        WHERE cod_municipio IS NOT NULL AND anio_dato=2018
          AND categoria='Grupo de edad quinquenal (% del total censado)'
          AND sexo IN ('hombres','mujeres')
    """)):
        if r[0] in municipios:
            municipios[r[0]]["piramide"].setdefault(r[1], {})[r[2]] = f(r[3])

    # ---- otras categorias demograficas simples ----
    print("demografia tematica...")
    CATS = {
        "Vivienda (% por tipo)": "vivienda_tipo",
        "Migración - Lugar de nacimiento (%)": "migracion",
        "Servicio sanitario de la vivienda (%)": "sanitario",
        "Fuente de agua para consumo (%)": "agua",
        "Jefatura de hogar (%)": "jefatura",
    }
    for cat, clave in CATS.items():
        for m in municipios.values():
            m[clave] = {}
        for r in conn.execute(text("""
            SELECT cod_municipio, variable, valor FROM demografia_detalle
            WHERE cod_municipio IS NOT NULL AND categoria=:c AND sexo='total' AND anio_dato=2018
        """), {"c": cat}):
            if r[0] in municipios:
                municipios[r[0]][clave][r[1]] = f(r[2])

    for r in conn.execute(text("""
        SELECT cod_municipio, valor FROM demografia_detalle
        WHERE cod_municipio IS NOT NULL AND categoria='Alfabetismo (%)'
          AND sexo='total' AND variable='Saben leer y escribir' AND anio_dato=2018
    """)):
        if r[0] in municipios:
            municipios[r[0]]["alfabetismo"] = f(r[1])

    # ---- socioeconomica ----
    print("socioeconomica...")
    for r in conn.execute(text("""
        SELECT cod_municipio, valor FROM indicador_socioeconomico
        WHERE categoria='NBI' AND zona='total' AND variable='Prop de Personas en NBI (%)'
    """)):
        if r[0] in municipios:
            municipios[r[0]]["nbi"] = f(r[1])

    for m in municipios.values():
        m["ipm"] = {}
    for r in conn.execute(text("""
        SELECT cod_municipio, zona, valor FROM indicador_socioeconomico
        WHERE categoria='IPM'
    """)):
        if r[0] in municipios:
            municipios[r[0]]["ipm"][r[1]] = f(r[2])

    for m in municipios.values():
        m["privaciones"] = []
    for r in conn.execute(text("""
        SELECT cod_municipio, variable, valor FROM indicador_socioeconomico
        WHERE categoria='IPM - Privaciones' ORDER BY valor DESC
    """)):
        if r[0] in municipios and len(municipios[r[0]]["privaciones"]) < 8:
            nombre = re.sub(r" \(% de hogares.*\)$", "", r[1])
            municipios[r[0]]["privaciones"].append([nombre, f(r[2])])

    for m in municipios.values():
        m["estrato"] = {}
    for r in conn.execute(text("""
        SELECT cod_municipio, variable, valor FROM indicador_socioeconomico
        WHERE categoria='Estratificación de viviendas (autodeclarada CNPV)'
    """)):
        if r[0] in municipios:
            municipios[r[0]]["estrato"][r[1]] = f(r[2])

    # ---- seguridad: series anuales por grupo ----
    print("seguridad...")
    seg = {}
    for r in conn.execute(text("""
        SELECT COALESCE(i.cod_municipio, b.cod_municipio) AS cod_mun,
               i.tipo_delito, i.anio_dato, SUM(i.cantidad)
        FROM incidente_seguridad i
        LEFT JOIN barrio b ON b.cod_barrio = i.cod_barrio
        WHERE i.anio_dato BETWEEN 2010 AND 2025
        GROUP BY 1, 2, 3
    """)):
        cod, tipo, anio, n = r[0], grupo_delito(r[1]), r[2], f(r[3])
        if cod not in municipios:
            continue
        seg.setdefault(cod, {}).setdefault(tipo, {})[anio] = seg.get(cod, {}).get(tipo, {}).get(anio, 0) + n

    ANIOS_SEG = list(range(2010, 2026))
    for cod, m in municipios.items():
        grupos = seg.get(cod, {})
        top = sorted(grupos.items(), key=lambda kv: -sum(kv[1].values()))[:8]
        m["seguridad"] = {
            "anios": ANIOS_SEG,
            "series": {g: [vals.get(a) for a in ANIOS_SEG] for g, vals in top},
        }

    # ---- contratacion ----
    print("contratacion...")
    for m in municipios.values():
        m["contratos"] = {"anios": [], "cantidad": [], "valor": []}
        m["contratos_sectores"] = []
    for r in conn.execute(text("""
        SELECT cod_municipio, anio_dato, COUNT(*), SUM(valor)
        FROM contrato_publico WHERE anio_dato BETWEEN 2016 AND 2026 AND (valor IS NULL OR valor < 1e11)
        GROUP BY 1, 2 ORDER BY 2
    """)):
        if r[0] in municipios:
            c = municipios[r[0]]["contratos"]
            c["anios"].append(r[1]); c["cantidad"].append(f(r[2])); c["valor"].append(f(r[3]))
    for r in conn.execute(text("""
        SELECT cod_municipio, sector, COUNT(*), SUM(valor),
               ROW_NUMBER() OVER (PARTITION BY cod_municipio ORDER BY SUM(valor) DESC) AS rk
        FROM contrato_publico
        WHERE sector IS NOT NULL AND sector <> 'No aplica/No pertenece' AND (valor IS NULL OR valor < 1e11)
        GROUP BY 1, 2
    """)):
        if r[0] in municipios and r[4] <= 5:
            municipios[r[0]]["contratos_sectores"].append([r[1], f(r[2]), f(r[3])])

    # ---- electoral ----
    print("electoral...")
    for m in municipios.values():
        m["elecciones"] = []
    for etiqueta, anio, tipo, ronda in ELECCIONES_FICHA:
        rows = conn.execute(text("""
            WITH e AS (
                SELECT id_eleccion FROM eleccion
                WHERE anio=:anio AND tipo_eleccion=:tipo AND ronda IS NOT DISTINCT FROM :ronda
            )
            SELECT split_part(re.id_puesto, '-', 1) AS divi_mun,
                   re.tipo_voto,
                   COALESCE(ca.nombre_candidato, pa.nombre_partido) AS quien,
                   pa.nombre_partido,
                   SUM(re.votos) AS votos
            FROM resultado_electoral re
            JOIN e USING (id_eleccion)
            LEFT JOIN candidato ca ON ca.id_candidato = re.id_candidato
            LEFT JOIN partido pa ON pa.id_partido = re.id_partido
            GROUP BY 1, 2, 3, 4
        """), {"anio": anio, "tipo": tipo, "ronda": ronda}).fetchall()
        if not rows:
            continue
        por_mun = {}
        for divi, tipo_voto, quien, partido, votos in rows:
            por_mun.setdefault(divi, []).append((tipo_voto, quien, partido, f(votos)))
        divi_a_dane = {v: k for k, v in divipole.items()}
        for divi, lst in por_mun.items():
            cod = divi_a_dane.get(divi)
            if cod not in municipios:
                continue
            total = sum(v for _, _, _, v in lst)
            candidatos = sorted([x for x in lst if x[0] == "candidato" and x[1]],
                                key=lambda x: -x[3])[:6]
            especiales = {}
            for tv, _, _, v in lst:
                if tv != "candidato":
                    especiales[tv] = especiales.get(tv, 0) + v
            municipios[cod]["elecciones"].append({
                "nombre": etiqueta,
                "total_votos": total,
                "resultados": [[quien.title(), (partido or "").title(), v,
                                round(100 * v / total, 2) if total else None]
                               for _, quien, partido, v in candidatos],
                "especiales": especiales,
            })

    # ---- indices demograficos derivados de la piramide ----
    # envejecimiento = pob 65+/pob <15 x100; dependencia = (<15 + 65+)/(15-64) x100;
    # masculinidad = %hombres/%mujeres x100. Calculados sobre los % de la
    # piramide (base comun = total censado, se cancela en las razones).
    print("indices derivados...")

    def edad_ini(grupo):
        try:
            return int(grupo.split("-")[0].replace("+", ""))
        except ValueError:
            return None

    for m in municipios.values():
        h, mu = m["piramide"].get("hombres", {}), m["piramide"].get("mujeres", {})
        tot = {g: (h.get(g, 0) or 0) + (mu.get(g, 0) or 0) for g in set(h) | set(mu)}
        menores = sum(v for g, v in tot.items() if (edad_ini(g) or 99) < 15)
        mayores = sum(v for g, v in tot.items() if (edad_ini(g) or 0) >= 65)
        medios = sum(v for g, v in tot.items() if edad_ini(g) is not None and 15 <= edad_ini(g) < 65)
        sh, sm = sum(h.values()), sum(mu.values())
        m["indices"] = {
            "envejecimiento": round(100 * mayores / menores, 1) if menores else None,
            "dependencia": round(100 * (menores + mayores) / medios, 1) if medios else None,
            "masculinidad": round(100 * sh / sm, 1) if sm else None,
        }

    # ---- tasas de seguridad por 100k (anio de referencia 2024, ultimo completo) ----
    ANIO_TASA = 2024
    DELITOS_TASA = ["Hurto a personas", "Violencia intrafamiliar", "Lesiones personales"]
    for m in municipios.values():
        pob = m.get("poblacion_2018")
        m["tasas_2024"] = {}
        if not pob:
            continue
        series = m["seguridad"]["series"]
        i = ANIOS_SEG.index(ANIO_TASA)
        for d in DELITOS_TASA:
            v = (series.get(d) or [None] * len(ANIOS_SEG))[i]
            m["tasas_2024"][d] = round(v / pob * 100000, 1) if v else None

    # ---- rankings entre los 42 (1 = valor mas alto) ----
    print("rankings...")
    INDICADORES_RANK = {
        "poblacion_2018": lambda m: m.get("poblacion_2018"),
        "nbi": lambda m: m.get("nbi"),
        "ipm": lambda m: (m.get("ipm") or {}).get("total"),
        "alfabetismo": lambda m: m.get("alfabetismo"),
        "envejecimiento": lambda m: m["indices"].get("envejecimiento"),
        "tasa_hurto": lambda m: m["tasas_2024"].get("Hurto a personas"),
        "tasa_vif": lambda m: m["tasas_2024"].get("Violencia intrafamiliar"),
        "tasa_lesiones": lambda m: m["tasas_2024"].get("Lesiones personales"),
    }
    for clave, getter in INDICADORES_RANK.items():
        vals = sorted(((getter(m), cod) for cod, m in municipios.items()
                       if getter(m) is not None), reverse=True)
        for pos, (_, cod) in enumerate(vals, start=1):
            municipios[cod].setdefault("rank", {})[clave] = [pos, len(vals)]

    # ---- geometrias municipales simplificadas para el choropleth ----
    print("geometrias...")
    geo = {}
    for r in conn.execute(text("""
        SELECT codigo, ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.004), 4) AS gj
        FROM capa_geografica
        WHERE tipo = 'municipio' AND vigente = true AND codigo LIKE '76%'
    """)):
        if r[0] in municipios:
            geo[r[0]] = json.loads(r[1])

    # ---- agregados del Valle para comparacion ----
    print("agregados valle...")
    pobl = {c: m.get("poblacion_2018") or 0 for c, m in municipios.items()}
    pob_total = sum(pobl.values())

    def prom_ponderado(clave, sub=None):
        num = den = 0.0
        for c, m in municipios.items():
            v = m.get(clave)
            if sub and isinstance(v, dict):
                v = v.get(sub)
            if v is None or not pobl[c]:
                continue
            num += v * pobl[c]
            den += pobl[c]
        return round(num / den, 2) if den else None

    seg_valle = {}
    for cod, m in municipios.items():
        for g, serie in m["seguridad"]["series"].items():
            acc = seg_valle.setdefault(g, [0.0] * len(ANIOS_SEG))
            for i, v in enumerate(serie):
                if v:
                    acc[i] += v

    valle = {
        "poblacion_2018": pob_total,
        "nbi": prom_ponderado("nbi"),
        "ipm": prom_ponderado("ipm", "total"),
        "alfabetismo": prom_ponderado("alfabetismo"),
        "seguridad": {"anios": ANIOS_SEG, "series": seg_valle},
    }

    conn.close()

    salida = {
        "generado": str(date.today()),
        "nota_fuentes": "DANE CNPV 2018, Policía Nacional SIEDCO, SECOP, Registraduría Nacional, Alcaldía de Cali/IDESC — datos públicos integrados en la BD Big Data Valle.",
        "anio_tasa": ANIO_TASA,
        "valle": valle,
        "municipios": municipios,
        "geo": geo,
    }
    with open(SALIDA, "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False)
    import os
    print(f"OK -> {SALIDA} ({os.path.getsize(SALIDA)//1024} KB)")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""
Informe Nivel 3 — Inteligencia Territorial avanzada (producto 2 del proyecto).
Exporta exportaciones/informe_nivel3_datos.json con tres analisis que solo son
posibles porque la BD integra fuentes que nadie mas cruza:

A. BARRIO x VOTO x ESTRATO x VIOLENCIA (Cali):
   - votos por barrio: resultado_electoral -> puesto_votacion.cod_barrio_aproximado
     (163/219 puestos de Cali tienen barrio por cruce espacial, script 23 --
     cobertura ~74%, documentada en el informe).
   - estrato predominante por barrio: agregado de la capa oficial de
     estratificacion predio a predio de IDESC (698k predios), descargada sin
     geometria por descargar_estrato_barrio_idesc.py (cod_barrio='76001'+estidbar).
   - violencia: homicidios con barrio (17.5k, 2012-2025) sobre poblacion censal
     del barrio -> tasa media anual por 100k.
   Elecciones analizadas: Presidencial 2026-2v, Presidencial 2022-2v, Alcaldia 2023.

B. MESAS ATIPICAS (todo el Valle, elecciones presidenciales de 2 candidatos):
   por mesa: total de votos y participacion del candidato ganador departamental;
   z-score de esa participacion DENTRO de su municipio (media/desv de las mesas
   del mismo municipio). Señales exportadas:
     - |z| >= 3 con >= 50 votos (mesa estadisticamente atipica en su contexto),
     - total > 400 votos (una mesa tiene maximo ~400 sufragantes habilitados),
     - share >= 98% con >= 100 votos.
   ATENCION AL ENCUADRE (tambien va en el informe): atipico NO significa fraude;
   es una señal de auditoria. Mesas de carceles, hospitales o zonas muy
   homogeneas pueden ser atipicas legitimamente.

CALIDAD DE DATOS SECOP (descubierto al validar el HHI): existen 63 contratos
con valores imposibles (p.ej. 'prestacion de servicios de apoyo' de una
persona natural por 6,5 BILLONES) — errores de digitacion de la fuente que
envenenan cualquier agregado por valor. Regla aplicada en C (y replicada en
el script 47 de la ficha municipal): se excluyen contratos con
valor >= 1e11 (100 mil millones), umbral holgado para lo legitimo municipal
(el contrato real mas grande observado bajo el umbral es ~98 mil millones).

C. CONCENTRACION DE CONTRATACION (42 municipios, SECOP 2016-2026):
   por municipio: HHI (indice Herfindahl-Hirschman x10.000 sobre la participacion
   de cada contratista en el VALOR total), top contratista y su participacion,
   numero de contratistas, y % del valor adjudicado por contratacion directa
   (modalidades que empiezan por 'Contratacion directa'/'Contratacion Directa').
   Interpretacion estandar (guias DOJ/SIC): HHI>2500 = mercado altamente
   concentrado. Contratos sin valor o sin contratista se excluyen y se reporta
   cuantos fueron.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import math
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import text
from db_conn import get_engine

engine = get_engine()

SALIDA = str(ROOT / "exportaciones/informe_nivel3_datos.json")
ESTRATO_JSON = str(ROOT / "datos_raw/idesc_seguridad/estrato_por_barrio_cali.json")

ELECCIONES_AB = [
    ("pres_2026_2v", "Presidencial 2026 (2ª vuelta)", 2026, "presidente", 2),
    ("pres_2022_2v", "Presidencial 2022 (2ª vuelta)", 2022, "presidente", 2),
    ("alc_2023", "Alcaldía de Cali 2023", 2023, "alcalde", None),
]


def f(v):
    if isinstance(v, Decimal):
        return float(v)
    return v


def id_eleccion(conn, anio, tipo, ronda):
    return conn.execute(text("""
        SELECT id_eleccion FROM eleccion
        WHERE anio=:a AND tipo_eleccion=:t AND ronda IS NOT DISTINCT FROM :r
    """), {"a": anio, "t": tipo, "r": ronda}).scalar()


# ================= A. barrio x voto x estrato =================
def analisis_barrios(conn):
    print("A. barrios de Cali...")
    with open(ESTRATO_JSON, encoding="utf-8") as fh:
        estr = json.load(fh)

    barrios = {}
    for r in conn.execute(text("""
        SELECT b.cod_barrio, b.nombre, c.nombre_o_numero AS comuna, d.poblacion_total
        FROM barrio b
        LEFT JOIN comuna c ON c.cod_comuna = b.cod_comuna
        LEFT JOIN demografia_socioeconomica d
               ON d.cod_barrio = b.cod_barrio AND d.periodo = 'censo'
        WHERE b.cod_municipio = '76001'
    """)):
        cod = r[0]
        e = estr.get(cod[5:])  # '76001'+estidbar
        barrios[cod] = {
            "nombre": r[1], "comuna": r[2], "poblacion": f(r[3]),
            "estrato": int(e["predominante"]) if e and e["predominante"].isdigit() else None,
            "votos": {},
        }

    # homicidios 2012-2025 -> tasa media anual x100k
    for r in conn.execute(text("""
        SELECT cod_barrio, SUM(cantidad), COUNT(DISTINCT anio_dato)
        FROM incidente_seguridad
        WHERE cod_barrio IS NOT NULL AND tipo_delito LIKE 'Homicidio%'
          AND anio_dato BETWEEN 2012 AND 2025
        GROUP BY 1
    """)):
        b = barrios.get(r[0])
        if b and b["poblacion"]:
            anios = 2025 - 2012 + 1
            b["tasa_homicidio"] = round(f(r[1]) / anios / b["poblacion"] * 100000, 1)

    # votos por barrio y eleccion
    for clave, etiqueta, anio, tipo, ronda in ELECCIONES_AB:
        ide = id_eleccion(conn, anio, tipo, ronda)
        if ide is None:
            continue
        rows = conn.execute(text("""
            SELECT pv.cod_barrio_aproximado,
                   COALESCE(ca.nombre_candidato, re.tipo_voto) AS quien,
                   SUM(re.votos)
            FROM resultado_electoral re
            JOIN puesto_votacion pv ON pv.id_puesto = re.id_puesto
            LEFT JOIN candidato ca ON ca.id_candidato = re.id_candidato
            WHERE re.id_eleccion = :ide
              AND pv.id_puesto LIKE '001-%'
              AND pv.cod_barrio_aproximado IS NOT NULL
            GROUP BY 1, 2
        """), {"ide": ide}).fetchall()
        por_barrio = defaultdict(dict)
        tot_cand = defaultdict(int)
        for cod, quien, votos in rows:
            por_barrio[cod][quien] = f(votos)
            if quien not in ("blanco", "nulo", "no_marcada"):
                tot_cand[quien] += f(votos)
        top2 = [q for q, _ in sorted(tot_cand.items(), key=lambda kv: -kv[1])[:2]]
        for cod, votos in por_barrio.items():
            b = barrios.get(cod)
            if b is None:
                continue
            total = sum(v for q, v in votos.items())
            v1 = votos.get(top2[0], 0)
            v2 = votos.get(top2[1], 0) if len(top2) > 1 else 0
            b["votos"][clave] = {
                "total": total,
                "pct1": round(100 * v1 / total, 1) if total else None,
                "pct2": round(100 * v2 / total, 1) if total else None,
            }
        # metadatos de la eleccion
        yield_meta = {"clave": clave, "etiqueta": etiqueta,
                      "cand1": top2[0].title() if top2 else None,
                      "cand2": top2[1].title() if len(top2) > 1 else None}
        ELECCIONES_META.append(yield_meta)

    # agregado: % voto por grupo de estrato (ponderado por votos del barrio)
    resumen_estrato = {}
    GRUPOS = {"1-2": (1, 2), "3-4": (3, 4), "5-6": (5, 6)}
    for clave, *_ in [(e[0],) for e in ELECCIONES_AB]:
        por_grupo = {}
        for g, (lo, hi) in GRUPOS.items():
            v1 = tot = 0.0
            nb = 0
            for b in barrios.values():
                if b.get("estrato") and lo <= b["estrato"] <= hi and clave in b["votos"]:
                    vv = b["votos"][clave]
                    if vv["pct1"] is None:
                        continue
                    v1 += vv["pct1"] * vv["total"]
                    tot += vv["total"]
                    nb += 1
            por_grupo[g] = {"pct1": round(v1 / tot, 1) if tot else None,
                            "votos": tot, "barrios": nb}
        resumen_estrato[clave] = por_grupo

    # solo barrios utiles (con algun voto o estrato)
    barrios_out = {c: b for c, b in barrios.items() if b["votos"] or b.get("estrato")}
    print(f"   barrios exportados: {len(barrios_out)} | con estrato: {sum(1 for b in barrios_out.values() if b.get('estrato'))} | con votos: {sum(1 for b in barrios_out.values() if b['votos'])}")
    return barrios_out, resumen_estrato


# ================= B. mesas atipicas =================
def analisis_mesas(conn):
    print("B. mesas atipicas...")
    out = {}
    for clave, etiqueta, anio, tipo, ronda in ELECCIONES_AB:
        if tipo != "presidente":
            continue  # solo carreras de 2 candidatos en todo el Valle
        ide = id_eleccion(conn, anio, tipo, ronda)
        rows = conn.execute(text("""
            WITH ganador AS (
                SELECT id_candidato FROM resultado_electoral
                WHERE id_eleccion=:ide AND tipo_voto='candidato'
                GROUP BY id_candidato ORDER BY SUM(votos) DESC LIMIT 1
            )
            SELECT re.id_puesto, re.id_mesa, mv.numero_mesa, pv.nombre_puesto,
                   SUM(re.votos) AS total,
                   SUM(re.votos) FILTER (WHERE re.id_candidato = (SELECT id_candidato FROM ganador)) AS v_gan
            FROM resultado_electoral re
            JOIN mesa_votacion mv ON mv.id_mesa = re.id_mesa
            JOIN puesto_votacion pv ON pv.id_puesto = re.id_puesto
            WHERE re.id_eleccion = :ide
            GROUP BY 1, 2, 3, 4
        """), {"ide": ide}).fetchall()
        nombre_gan = conn.execute(text("""
            SELECT ca.nombre_candidato FROM resultado_electoral re
            JOIN candidato ca ON ca.id_candidato = re.id_candidato
            WHERE re.id_eleccion=:ide AND re.tipo_voto='candidato'
            GROUP BY 1 ORDER BY SUM(re.votos) DESC LIMIT 1
        """), {"ide": ide}).scalar()

        # nombre de municipio por prefijo divipole
        divi = {r[0]: r[1].title() for r in conn.execute(text("""
            SELECT dm.cod_divipole_mun, m.nombre
            FROM divipole_municipio dm JOIN municipio m ON m.cod_municipio = dm.cod_dane_municipio
        """))}

        mesas = []
        for id_puesto, id_mesa, numero, npuesto, total, v_gan in rows:
            if not total:
                continue
            mesas.append({
                "muni": divi.get(id_puesto.split("-")[0], "?"),
                "puesto": (npuesto or id_puesto)[:60], "mesa": numero,
                "total": f(total), "share": f(v_gan or 0) / f(total),
            })

        # z-score dentro del municipio
        por_muni = defaultdict(list)
        for m in mesas:
            por_muni[m["muni"]].append(m["share"])
        stats = {}
        for muni, shares in por_muni.items():
            n = len(shares)
            mu = sum(shares) / n
            sd = math.sqrt(sum((s - mu) ** 2 for s in shares) / n) if n > 1 else 0
            stats[muni] = (mu, sd)
        flags = []
        n_z = n_tot = n_98 = 0
        for m in mesas:
            mu, sd = stats[m["muni"]]
            z = (m["share"] - mu) / sd if sd > 1e-9 else 0
            m["z"] = round(z, 2)
            razones = []
            if abs(z) >= 3 and m["total"] >= 50:
                razones.append("z≥3"); n_z += 1
            if m["total"] > 400:
                razones.append(">400 votos"); n_tot += 1
            if m["share"] >= 0.98 and m["total"] >= 100:
                razones.append("≥98% un candidato"); n_98 += 1
            if razones:
                flags.append({**m, "share": round(100 * m["share"], 1), "razones": razones})
        flags.sort(key=lambda x: -abs(x["z"]))
        out[clave] = {
            "etiqueta": etiqueta, "ganador": (nombre_gan or "").title(),
            "mesas_analizadas": len(mesas),
            "señales": {"z3": n_z, "mas_400": n_tot, "98pct": n_98},
            "top": flags[:25],
        }
        print(f"   {etiqueta}: {len(mesas)} mesas | z3={n_z} >400={n_tot} 98%={n_98}")
    return out


# ================= C. concentracion de contratacion =================
def analisis_hhi(conn):
    print("C. HHI contratacion...")
    rows = conn.execute(text("""
        SELECT cp.cod_municipio, m.nombre, ct.nombre AS contratista,
               SUM(cp.valor) AS valor, COUNT(*) AS n
        FROM contrato_publico cp
        JOIN municipio m ON m.cod_municipio = cp.cod_municipio
        LEFT JOIN contratista ct ON ct.id_contratista = cp.id_contratista
        WHERE cp.valor IS NOT NULL AND cp.valor > 0 AND cp.valor < 1e11 AND cp.id_contratista IS NOT NULL
        GROUP BY 1, 2, 3
    """)).fetchall()
    directa = {r[0]: (f(r[1]), f(r[2])) for r in conn.execute(text("""
        SELECT cod_municipio,
               SUM(valor) FILTER (WHERE modalidad ILIKE 'contrataci%directa%'),
               SUM(valor)
        FROM contrato_publico WHERE valor IS NOT NULL AND valor > 0 AND valor < 1e11
        GROUP BY 1
    """))}
    excluidos = conn.execute(text("""
        SELECT COUNT(*) FROM contrato_publico
        WHERE valor IS NULL OR valor <= 0 OR valor >= 1e11 OR id_contratista IS NULL
    """)).scalar()

    por_muni = defaultdict(list)
    nombres = {}
    for cod, nombre, contratista, valor, n in rows:
        por_muni[cod].append((contratista or "(sin nombre)", f(valor), f(n)))
        nombres[cod] = nombre.title()

    out = {}
    for cod, lst in por_muni.items():
        total = sum(v for _, v, _ in lst)
        if total <= 0:
            continue
        shares = [(c, v / total, v, n) for c, v, n in lst]
        hhi = round(sum((s * 100) ** 2 for _, s, _, _ in shares))
        top = sorted(shares, key=lambda x: -x[1])[:5]
        d = directa.get(cod, (0, 0))
        out[cod] = {
            "nombre": nombres[cod],
            "hhi": hhi,
            "n_contratistas": len(lst),
            "valor_total": total,
            "pct_directa": round(100 * (d[0] or 0) / d[1], 1) if d[1] else None,
            "top": [{"nombre": c.title()[:70], "pct": round(100 * s, 1),
                     "valor": v, "contratos": n} for c, s, v, n in top],
        }
    print(f"   municipios con HHI: {len(out)} | contratos excluidos (sin valor/contratista): {excluidos}")
    return out, excluidos


ELECCIONES_META = []

def main():
    conn = engine.connect()
    barrios, resumen_estrato = analisis_barrios(conn)
    mesas = analisis_mesas(conn)
    hhi, excluidos = analisis_hhi(conn)
    conn.close()

    salida = {
        "generado": str(date.today()),
        "elecciones": ELECCIONES_META,
        "barrios": barrios,
        "resumen_estrato": resumen_estrato,
        "mesas": mesas,
        "hhi": hhi,
        "hhi_excluidos": excluidos,
    }
    with open(SALIDA, "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False)
    import os
    print(f"OK -> {SALIDA} ({os.path.getsize(SALIDA)//1024} KB)")


if __name__ == "__main__":
    main()

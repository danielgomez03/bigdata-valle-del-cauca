"""
Descarga puntual (no ETL) de "Cifras de Victimas Municipal" de la Unidad
para las Victimas (Socrata ykxr-xynr en datos.gov.co), filtrado a Valle del
Cauca y al corte MAS RECIENTE unicamente.

Hallazgo importante antes de descargar: el dataset es un ACUMULADO
HISTORICO con snapshots MENSUALES (55 cortes distintos, ene-2022 a
jul-2026) -- cada fila de un corte representa el total acumulado hasta esa
fecha, no eventos nuevos de ese mes. Descargar todos los cortes duplicaria
~55x la informacion real. Se descarga SOLO el corte mas reciente.

El campo fecha_corte viene en AL MENOS 3 formatos distintos mezclados en la
misma columna ("2022/01/31", "31/07/2026", "30/09/24") -- para encontrar el
mas reciente de verdad hay que parsear cada formato y comparar fechas
reales, NO un MAX() de texto (el string "31/12/2025" ordena alfabeticamente
por encima de "2022/01/31" por el primer caracter, dando un falso "mas
reciente" -- se detecto este error en la sesion antes de descargar).

No se usa en el pipeline de carga (scripts/52_...); solo deja el JSON crudo
en datos_raw/ruv_victimas/.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime

BASE = "https://www.datos.gov.co/resource/ykxr-xynr.json"
OUT_CORTES = str(ROOT / "datos_raw/ruv_victimas/cortes.json")
OUT = str(ROOT / "datos_raw/ruv_victimas/ruv_valle_ultimo_corte.json")
LIMIT = 50_000


def pedir(params):
    url = BASE + "?" + urllib.parse.urlencode(params)
    for intento in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"    reintento {intento + 1}/5: {e}")
            time.sleep(5)
    raise RuntimeError("fallo de descarga")


def parse_fecha(f):
    for fmt in ("%Y/%m/%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(f, fmt)
        except ValueError:
            continue
    return None


def main():
    import os
    os.makedirs(os.path.dirname(OUT), exist_ok=True)

    cortes = pedir({"$select": "fecha_corte", "$group": "fecha_corte", "$limit": 200})
    with open(OUT_CORTES, "w", encoding="utf-8") as f:
        json.dump(cortes, f, ensure_ascii=False)

    parsed = [(c["fecha_corte"], parse_fecha(c["fecha_corte"])) for c in cortes]
    sin_parsear = [f for f, p in parsed if p is None]
    if sin_parsear:
        print(f"  ADVERTENCIA cortes sin parsear (ignorados): {sin_parsear}")
    corte_mas_reciente = max((p for _, p in parsed if p is not None))
    corte_str = next(f for f, p in parsed if p == corte_mas_reciente)
    print(f"Corte mas reciente detectado: {corte_str} ({corte_mas_reciente.date()})")

    offset = 0
    todas = []
    while True:
        data = pedir({
            "$where": f"upper(estado_depto)='VALLE DEL CAUCA' AND fecha_corte='{corte_str}'",
            "$limit": LIMIT, "$offset": offset, "$order": ":id",
        })
        if not data:
            break
        todas.extend(data)
        print(f"  offset={offset} -> {len(data)} (acumulado {len(todas)})")
        if len(data) < LIMIT:
            break
        offset += LIMIT

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(todas, f, ensure_ascii=False)
    print(f"Total: {len(todas)} -> {OUT}")


if __name__ == "__main__":
    main()

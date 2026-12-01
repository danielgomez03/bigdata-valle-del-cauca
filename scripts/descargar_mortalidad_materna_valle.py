"""
Descarga puntual de defunciones del Valle del Cauca (Socrata 89ga-8srr),
filtrado a grupo='EMBARAZO PARTO Y PUERPERIO' (mortalidad materna, capitulo
O00-O99 de la CIE-10 -- el campo "grupo" de la fuente ya viene clasificado
por capitulo, no hizo falta construir una tabla de referencia CIE-10
aparte). 167 filas totales, evento por evento (sin campo cantidad).

No se usa en el pipeline de carga (scripts/54_...); solo deja el JSON crudo
en datos_raw/gobernacion_valle_salud/.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import urllib.parse
import urllib.request

BASE = "https://www.datos.gov.co/resource/89ga-8srr.json"
OUT = str(ROOT / "datos_raw/gobernacion_valle_salud/mortalidad_materna.json")


def main():
    import os
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    params = {"$where": "grupo='EMBARAZO PARTO Y PUERPERIO'", "$limit": 5000}
    url = BASE + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print(f"Total: {len(data)} -> {OUT}")


if __name__ == "__main__":
    main()

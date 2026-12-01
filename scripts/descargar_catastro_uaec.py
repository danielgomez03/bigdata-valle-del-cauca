"""
Descarga puntual (no ETL) del catastro alfanumerico de la UAEC del Valle del
Cauca (Socrata jwc8-hfx2 en datos.gov.co), filtrado a codigo_departamento='76'
(excluye Malambo/Atlantico, que el dataset trae mezclado -- el gestor UAEC
del Valle tambien administra ese municipio por fuera del departamento).

Verificado antes de descargar (Memoria Maestra v20/v21):
  - 366.611 filas para el Valle, en los 24 municipios del gestor UAEC.
  - npn es unico (366.611 valores distintos = filas) -- sirve como id_externo
    directo, sin necesidad de hash.
  - a_o = "2024" en el 100% de las filas (snapshot, no serie temporal).
  - 0 nulos en area_terreno_digitada / area_construida_digitada.
  - Licencia CC BY-SA 4.0 (atribucion obligatoria, ver script de carga).

No se usa en el pipeline de carga (scripts/56_...); solo deja el JSON crudo
en datos_raw/uaec_catastro/.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import time
import urllib.parse
import urllib.request

BASE = "https://www.datos.gov.co/resource/jwc8-hfx2.json"
OUT = str(ROOT / "datos_raw/uaec_catastro/predios_valle_2024.json")
LIMIT = 50_000


def pedir(offset):
    params = {
        "$where": "codigo_departamento='76'",
        "$limit": LIMIT, "$offset": offset, "$order": "npn",
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    for intento in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"    reintento {intento + 1}/5 offset={offset}: {e}")
            time.sleep(8)
    raise RuntimeError(f"fallo de descarga offset={offset}")


def main():
    import os
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    offset = 0
    todas = []
    while True:
        data = pedir(offset)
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
